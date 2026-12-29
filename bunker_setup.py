"""Guild-local installation. Discord mutations are checkpointed by ID."""
import logging, secrets, time
import math
import discord as d
from aiohttp import web
import bunker_installation as policy
import bunker_roles as roles
import bunker_access as licenses

HQ, CONTROL = "ШТАБ", "управление"
MARK = "BUNKER • Начало работы"
RESET = dict(progress=["web_xp"], voice=["web_rooms"], tickets=["support_times","support_templates","support_raid"],
             moderation=["modrights","blockedwords","filter","ladder"], welcome=["web_greetings"], events=["web_rates","web_squad"])


def url():
    import portal
    try:
        return portal.origin(portal.domain_name())
    except ValueError:
        return "https://bunker-rust.bothost.tech"


async def bootstrap(b,g):
    s=b.s
    if not s.get("onboarding04"):
        if any(s.get(k) for k in ("guild","ready","channels","cats","roles","safe_install")):
            return
        s.update(guild=g.id, wizard04=True, safe_install=True, web_first=True, ready=False,
                 onboarding04=True, installation_sections=[], installation_disabled=sorted(policy.disabled_modules(set())))
        b.db.save()
    if g.unavailable or b.busy or s.get("ready"):
        return
    b.busy=True
    try:
        layout=b.console8.layout
        cat=None
        for group,key in (("cats",HQ),("channels",CONTROL)):
            cid=s[group].get(key)
            c=g.get_channel(cid) if cid else None
            if cid and (not c or s.get("owned04",{}).get(str(cid))!=[group,key]):
                return
            if not c:
                ow=layout.channel_permissions(g,s,HQ,CONTROL if cat else None,False)
                if cat:
                    c=await g.create_text_channel(layout.channel_name(key),category=cat,overwrites=ow)
                else:
                    c=await g.create_category(HQ,overwrites=ow)
                s[group][key]=c.id
                s.setdefault("owned04",{})[str(c.id)]=[group,key]
                layout.track_access(s,c,HQ,CONTROL if cat else None,False,ow,g)
                b.db.save()
            if group=="cats":
                cat=c
        if c.category_id!=cat.id or not b.journal.private(c):
            return
        if not s.get("intro04"):
            msg=None
            async for m in c.history(limit=50):
                if m.author.id==g.me.id and m.content.startswith(MARK):
                    msg=m
                    break
            if not msg:
                root=url()
                msg=await c.send(f"""{MARK}
1. Поднимите роль бота выше управляемых ролей. Проверьте управление каналами и ролями, отправку сообщений, вложения и историю.
2. Войдите через Discord и выберите этот сервер • {root}/servers
3. Откройте {root}/panel → Роли. Привяжите техадминистратора, основную роль для выдачи и дополнительные роли для распознавания. Проверьте полномочия.
4. Укажите существующие категории и каналы. В «Модулях» выберите шаблон, проверьте список создаваемых объектов и подтвердите. Инструкцию заменит панель штаба.
Basic бесплатно • https://discord.com/oauth2/authorize?client_id=1583829982092726294
Pro • CORE, музыка, турниры и автоматизации. Поддержка и активация • https://discord.gg/JG4DFsv2eX
Тарифы • {root}/#plans • Справка • {root}/docs""",allowed_mentions=d.AllowedMentions.none())
            s["intro04"]=[c.id,msg.id]
            b.db.save()
    except d.HTTPException:
        logging.warning("Не удалось подготовить Штаб %s",g.id,exc_info=True)
    finally:
        b.busy=False


async def finish(b,g):
    s=b.s
    if not s.get("intro04") or not s.get("ready"):
        return
    cid,mid=s["intro04"]
    c=g.get_channel(cid)
    p=s["panels"].get(CONTROL,{})
    if not c or s["channels"].get(CONTROL)!=cid or not p.get("id") or p.get("sig")=="inactive":
        return
    panel=await c.fetch_message(p["id"])
    if not b._board_kind(panel,c,CONTROL):
        return
    try:
        msg=await c.fetch_message(mid)
        if msg.author.id==g.me.id and msg.content.startswith(MARK):
            await msg.delete()
    except d.NotFound:
        pass
    s.pop("intro04",None)
    s.pop("onboarding04",None)
    b.db.save()


def describe(b,g):
    s=b.s
    blocked=set(getattr(b.access8,"blocked",()))|set(licenses.plan(g.id)["disabled"])
    selected=s.get("installation_sections")
    if selected is None:
        selected=[k for k in policy.SECTIONS if k!="updates" and s.get("ready") and not s.get("disabled8",{}).get(k)]
    def lookup(group,uid):
        if not uid:
            return None
        method = "get_role" if group=="roles" else "get_channel"
        return getattr(g,method,lambda _:None)(uid)
    return dict(labels={k:v[0] for k,v in policy.SECTIONS.items()},selected=sorted(set(selected)|{"hq"}),
                statuses={k:policy.section_status(s,k,blocked,lookup) for k in policy.SECTIONS},
                unapplied=list(s.get("module_pending",())),
                fresh=bool(s.get("fresh_started")),
                available=policy.available(blocked), reset=list(RESET), pending=s.get("pending04"),
                operation=policy.latest_operation(s), operations=policy.operation_history(s),
                tech=bool(roles.ids(s,roles.TECH)),report=s.get("report04",""),
                wait=max(0,math.ceil(s.get("cool04",0)-time.time())))


def stage_modules(b,g,patch):
    """Preflight legacy switches. Journal intended changes in the same store write."""
    if "disabled8" not in patch:
        return
    s=b.s
    changed=[k for k in b.access8.modules if
             patch["disabled8"].get(k,False)!=s.get("disabled8",{}).get(k,False)]
    if not changed:
        return
    if "cups" in changed and patch["disabled8"].get("cups"):
        require_closed_cup(s)
    require(s.get("ready"),"Сначала завершите установку.")
    require(not s.get("module_pending"),"Сначала завершите восстановление в разделе «Модули».")
    require(not getattr(g,"unavailable",False),"Discord временно недоступен.")
    validate_modules(b,g,{**s, **patch},changed)
    patch["module_pending"]=changed


def validate_modules(b,g,desired,changed):
    for key in changed:
        require(key in b.access8.modules,"Проверьте версию сборки.")
        if desired["disabled8"].get(key) or key not in policy.SECTION_MODULE:
            continue
        require(key not in b.access8.blocked and key not in licenses.plan(g.id)["disabled"],
                "Модуль недоступен по тарифу.")
        require(policy.active(desired,key),"Подключите раздел через мастер установки.")
        if desired.get("web_first"):
            require(policy.configured(desired,lambda group,uid:b.health8.get(g,group,uid),key),
                    "Сначала привяжите роли и каналы • "+b.access8.modules[key])
        missing=policy.missing_creation_permissions(g.me.guild_permissions,{key})
        require(not missing,"Не хватает прав Discord • "+", ".join(missing))


async def apply_modules(b,g,uid,operation_id=None):
    """Only enable a section after Discord confirms its structure."""
    s=b.s
    was_busy=b.busy
    b.busy=True
    owned_operation=operation_id is None
    try:
        if owned_operation:
            operation=policy.begin_operation(
                b,"module",uid,{"selected":list(s.get("module_pending",()))}
            )
            operation_id=operation["id"]
        for key in list(s["module_pending"]):
            if operation_id:
                policy.update_operation(b,operation_id,step="module:"+key)
            if s["disabled8"][key]:
                for name in policy.CHANNELS.get(key,()):
                    if name in b._panel_keys and not b.panel_enabled(name):
                        await b.deactivate_panel(g,name)
                        ensure_inactive(s,name)
            elif key in policy.SECTION_MODULE:
                # On legacy servers never replace the whole installation with one section.
                await b.setup(g,b.db,selected={key})
            previous=s["module_pending"]
            s["module_pending"]=previous[1:]
            if not s["module_pending"]:
                del s["module_pending"]
            try:
                b.db.save()
            except Exception:
                s["module_pending"]=previous
                raise
        if owned_operation:
            policy.update_operation(b,operation_id,status="complete",step="complete")
    except Exception as exc:
        logging.exception("Модули Discord %s",g.id)
        try:
            policy.update_operation(b,operation_id,status="failed",step="error",error=exc)
        except Exception:
            logging.exception("Не удалось записать журнал модулей %s",g.id)
        message="Настройки сохранены частично. Обновите страницу и повторите предпросмотр в разделе «Модули»."
        b.health8.log(b,g,uid,"Ошибка применения модулей",message)
        raise web.HTTPConflict(text=message) from exc
    finally:
        b.busy=was_busy


def ensure_inactive(s,name):
    panel=s.get("panels",{}).get(name,{})
    if panel.get("sig")!="inactive" and panel.get("inactive_retry"):
        raise ValueError("Не удалось отключить панель • "+name)


def require(ok,msg):
    if not ok:
        raise web.HTTPBadRequest(text=msg)


def removable(s,g,target):
    protected={getattr(getattr(g,k,None),"id",None) for k in ("system_channel","rules_channel","public_updates_channel","afk_channel")}
    result=[]
    for group,names in (("channels",policy.CHANNELS[target]),("cats",policy.SECTIONS[target][1])):
        for key in sorted(names):
            if any(key in (policy.CHANNELS[k] if group=="channels" else policy.SECTIONS[k][1]) for k in policy.SECTIONS if k!=target):
                continue
            cid=s[group].get(key)
            if not cid or cid in protected or cid in policy.external_ids(s,group) or list(s[group].values()).count(cid)!=1:
                continue
            if s.get("owned04",{}).get(str(cid))!=[group,key]:
                continue
            c=g.get_channel(cid)
            if not c or (group=="channels" and c.type==d.ChannelType.voice and c.members):
                continue
            if group=="cats" and any(child.id not in [r[2] for r in result] for child in c.channels):
                continue
            result.append([group,key,cid])
    return result


def require_closed_cup(s):
    cup=s.get("cup") or {}
    if cup.get("phase") in ("open","preparing","live"):
        require(False, f"Идёт турнир «{cup['name']}» • игроков {len(cup['players'])}. "
                "Сначала завершите его или подтвердите отмену в разделе «Турниры». "
                "При отмене бот удалит временные комнаты и роль. Титулы сохранятся.")


def preview(b,g,kind,target,values):
    s=b.s
    meta=describe(b,g)
    require(isinstance(kind,str) and isinstance(target,(str,type(None))) and kind in ("install","fresh","remove","settings","module","stats","panels","resume"),"Неизвестная операция")
    out=dict(kind=kind,target=target,rev=s.get("rev8",0),lines=[],selected=meta["selected"])
    lines=out["lines"]
    require(kind in ("install","fresh") or s.get("ready"),"Сначала завершите установку")
    require(not s.get("fresh_started") or kind=="fresh","Продолжите прерванную пересборку через «Пересобрать с нуля».")
    if (s.get("pending04") or {}).get("kind") in ("install","fresh"):
        require(kind in ("install","fresh"),"Сначала завершите установку.")
    if kind=="resume":
        pending=s.get("module_pending",())
        require(pending,"Нет незавершённых переключений.")
        validate_modules(b,g,s,pending)
        for key in pending:
            if s["disabled8"].get(key):
                lines.append("Завершить отключение панелей • "+b.access8.modules[key])
            else:
                lines.append("Завершить включение • "+b.access8.modules[key])
                for name in sorted(policy.CHANNELS.get(key,())):
                    if not g.get_channel(s["channels"].get(name,0)):
                        lines.append("Создать недостающий канал • "+name)
                for name in (("ГОСТЕВАЯ ЗОНА",) if key=="guests" else policy.SECTIONS.get(key,("",()))[1]):
                    if not g.get_channel(s["cats"].get(name,0)):
                        lines.append("Создать недостающую категорию • "+name)
    elif kind=="remove":
        require(target in policy.SECTIONS and target not in meta["selected"] and s.get("wizard04"),"Сначала отключите раздел")
        out["remove"]=removable(s,g,target)
        require(out["remove"],"Нет собственных объектов для удаления")
        lines.extend(f"Удалить {key} · {cid}" for _,key,cid in out["remove"])
    elif kind=="module":
        require(target in RESET,"Выберите раздел")
        lines.append("Сброс параметров • "+policy.SECTIONS[target][0]+" • "+", ".join(RESET[target]))
    elif kind not in ("install","fresh"):
        lines.append(dict(settings="Сбросить режим журнала и настройки защиты от спама",stats="Начать новый период сезонной статистики сборов",panels="Обновить постоянные панели")[kind])
    else:
        require(isinstance(values,list) and all(isinstance(k,str) and k in meta["available"] for k in values),"Проверьте разделы и тариф")
        chosen=set(values)|{"hq"}
        if "cups" not in chosen:
            require_closed_cup(s)
        if "events" not in chosen and "events" in meta["selected"]:
            count=sum(not e.get("closed") for e in s.get("events",{}).values())
            if count:
                lines.append(f"Внимание! Открытых сборов — {count}. После отключения остановятся учёт явки и повторные тревоги. Сначала завершите сборы в Discord.")
        if "events" in chosen:
            lines.append("Для учёта явки нужны голосовые каналы «База» и «Рейд». Мастер проверит их вместе с каналом «сборы».")
        out["tariff"]=meta["available"]
        out["selected"]=sorted(chosen)
        missing=policy.missing_creation_permissions(g.me.guild_permissions,chosen)
        require(not missing,"Не хватает прав Discord • "+", ".join(missing))
        required={name for k in chosen for name in policy.REQUIRED[k].get("roles",())}
        for name in sorted(required):
            role=g.get_role(s["roles"].get(name,0))
            require(role and role.id!=g.id and not role.managed and role<g.me.top_role,"Привяжите роль ниже роли бота • "+name)
            require(name!="Гость" or not role.permissions.value,"Уберите общесерверные права у гостя")
            lines.append(f"{name} · {role.id}")
        cats={cat for k in chosen for cat in policy.SECTIONS[k][1]}
        if "guests" in chosen:
            cats.add("ГОСТЕВАЯ ЗОНА")
        channels=set().union(*(policy.CHANNELS[k] for k in chosen))
        out["detach"]=[]
        if kind=="fresh":
            require(not s.get("radio") and not s.get("lock74"),"Завершите активное обслуживание")
            if s.get("fresh_started"):
                lines.append("Продолжить прерванную пересборку без дубликатов")
            else:
                lines.append("Создать новую структуру. Все старые привязки категорий и каналов будут сняты. Старые каналы, переписка, роли и данные сохранятся.")
                out["detach"]=[[group,key,cid] for group in ("channels","cats") for key,cid in sorted(s[group].items())]
                s=dict(s,cats={},channels={})
        for group,names in (("cats",cats),("channels",channels)):
            for key in sorted(names):
                cid=s[group].get(key)
                if cid and not g.get_channel(cid):
                    out["detach"].append([group,key,cid])
                    lines.append(f"Снять устаревшую привязку • {key} · {cid}")
                    cid=None
                if not cid:
                    if key=="справочник" and "COMMUNITY" not in g.features:
                        lines.append("Пропустить форум без режима сообщества")
                        continue
                    lines.append("Создать • "+key)
                    continue
                c=g.get_channel(cid)
                expected="category" if group=="cats" else "forum" if key=="справочник" else "voice" if key[0].isupper() else "text"
                require(c and c.type.name==expected and list(s[group].values()).count(cid)==1,"Проверьте привязку • "+key)
                if key in (CONTROL,"обновления"):
                    require(c.category_id==s["cats"].get(HQ) and b.journal.private(c),"Требуется закрытый канал в Штабе • "+key)
                if expected=="text":
                    p=c.permissions_for(g.me)
                    require(p.view_channel and p.send_messages and p.read_message_history and p.attach_files,"Нет доступа к каналу • "+key)
                lines.append(f"Использовать • {key} · {cid}")
        lines.extend("Отключить • "+policy.SECTIONS[k][0] for k in sorted(set(meta["selected"])-chosen))
        lines.append("Включены • "+", ".join(policy.SECTIONS[k][0] for k in sorted(chosen)))
    return out


async def verify_panel(b, channel, key):
    record=b.s["panels"].get(key,{})
    if "controls" not in record:
        return 0  # Old records do not yet have a component manifest.
    msg=await channel.fetch_message(record["id"])
    actual=policy.components(item for row in msg.components for item in row.children)
    if msg.author.id!=channel.guild.me.id or actual!=record["controls"]:
        raise ValueError(f"В канале «{key}» не совпадают кнопки или списки. Повторите публикацию.")
    return len(actual)


def structure_ok(b,g,chosen):
    return all(policy.configured(b.s,lambda group,uid:b.health8.get(g,group,uid),key)
               for key in chosen)


async def apply(b,g,plan):
    s=b.s
    kind=plan["kind"]
    operation_id=plan.get("operation_id")
    if kind=="resume":
        await apply_modules(b,g,plan["actor"],operation_id)
        return
    progress=s.get("pending04",{})
    installing=kind in ("install","fresh")
    resumed=installing and progress.get("structure") and not plan.get("detach") and structure_ok(b,g,plan["selected"])
    if installing and not resumed:
        if operation_id:
            policy.update_operation(b,operation_id,step="prepare_discord")
        chosen=set(plan["selected"])
        if kind=="fresh":
            if not s.get("fresh_started"):
                for key in b._panel_keys:
                    if key in s["panels"]:
                        await b.deactivate_panel(g,key)
                        ensure_inactive(s,key)
                require(roles.admin(b,g,plan["actor"]) and licenses.allowed(g.id),"Доступ изменился")
                s["panels"].pop("week76",None)
            s["fresh_started"]=True
            s.pop("intro04",None)
            s.pop("onboarding04",None)
        for group,key,cid in plan["detach"]:
            s[group].pop(key,None)
            for registry in ("owned04","managed_access"):
                s.get(registry,{}).pop(str(cid),None)
            if group=="channels":
                s["panels"].pop(key,None)
        b.db.save()
        if operation_id:
            policy.update_operation(b,operation_id,step="create_structure")
        await b.setup(g,b.db,selected=chosen)
        require(roles.admin(b,g,plan["actor"]) and licenses.allowed(g.id) and chosen<=set(describe(b,g)["available"]),"Проверьте доступ и тариф")
        s.update(wizard04=True,safe_install=True,web_first=True,ready=True,wipe_independent=True,
                 installation_sections=sorted(chosen),installation_disabled=sorted(policy.disabled_modules(chosen)))
        for key in chosen:
            s.setdefault("disabled8",{}).pop(key,None)
        if chosen.intersection({"clan","progress"}):
            s["disabled8"].pop("tickets",None)
        s.pop("module_pending",None)
        if operation_id:
            policy.update_operation(b,operation_id,step="verify_structure")
        require(structure_ok(b,g,chosen),"Не все обязательные роли и каналы доступны. Проверьте привязки и повторите установку.")
        progress.update(structure=True,verified={})
        b.db.save()
    elif kind=="remove":
        if operation_id:
            policy.update_operation(b,operation_id,step="remove_structure")
        for group,key,cid in plan["remove"]:
            require([group,key,cid] in removable(s,g,plan["target"]),"Изменилась структура")
            await g.get_channel(cid).delete(reason="BUNKER • удаление отключённого раздела")
            s[group].pop(key,None)
            for registry in ("owned04","managed_access"):
                s.get(registry,{}).pop(str(cid),None)
            b.db.save()
        return
    elif kind=="stats":
        s["season9"]=int(time.time())
    elif kind in ("settings","module"):
        for key in (["logmode","web_guard"] if kind=="settings" else RESET[plan["target"]]):
            s.pop(key,None)
    if kind in ("install","fresh","panels"):
        if operation_id:
            policy.update_operation(b,operation_id,step="publish_panels")
        verified=progress.setdefault("verified",{})
        skip=set()
        count=0
        for key in b._panel_keys:
            if not b.panel_enabled(key):
                await b.deactivate_panel(g,key)
                ensure_inactive(s,key)
            elif key in s["panels"]:
                ch=b.chan(g,key)
                saved=s["panels"][key]
                if (resumed and ch and key in verified and "controls" in saved
                        and verified[key]==[ch.id,saved.get("id"),saved.get("sig")]):
                    try:
                        count+=await verify_panel(b,ch,key)
                        skip.add(key)
                        continue
                    except (d.NotFound,ValueError):
                        verified.pop(key,None)
                saved.pop("sig",None)
                s["panels"][key].pop("inactive_retry",None)
        for key,card,buttons in b.panels(g):
            ch=b.chan(g,key)
            if b.panel_enabled(key) and ch and key not in skip:
                policy.update_operation(b,operation_id,step="publish_panels:"+key)
                await b.publish(ch,key,card,buttons)
                count+=await verify_panel(b,ch,key)
                saved=s["panels"].get(key,{})
                if "controls" in saved:
                    verified[key]=[ch.id,saved["id"],saved.get("sig")]
                    b.db.save()
        s["panel_check10"]=dict(count=count,skipped=len(skip),time=int(time.time()))
        await finish(b,g)


async def handle(b,g,uid,data,*,release=False):
    s=b.s
    if not roles.admin(b,g,uid) or s.get("guild") not in (0,g.id) or not licenses.allowed(g.id):
        raise web.HTTPForbidden()
    if b.busy or b.lock.locked() or b.bunker.setup_lock.locked() or g.unavailable or s.get("rebuild") or s.get("quarantine"):
        raise web.HTTPConflict(text="Дождитесь окончания обслуживания")
    async with b.bunker.setup_lock:
        plans = b.__dict__.setdefault("release_plans" if release else "plans04", {})
        if data.get("op")=="preview":
            require(data.get("rev")==s.get("rev8",0),"Обновите страницу")
            plan=preview(b,g,data.get("kind"),data.get("target"),data.get("selected"))
            token=secrets.token_urlsafe(24)
            plans[uid]=(token,time.monotonic()+300,g.id,plan)
            return dict(lines=plan["lines"],token=token)
        entry=plans.get(uid)
        require(data.get("op")=="apply" and entry and entry[0]==data.get("token") and entry[1]>time.monotonic() and entry[2]==g.id,"Повторите предпросмотр")
        plans.pop(uid)
        plan=entry[3]
        require(preview(b,g,plan["kind"],plan["target"],plan["selected"])==plan,"Изменения на сервере. Повторите предпросмотр")
        if plan["kind"] in ("install","fresh"):
            wait=math.ceil(s.get("cool04",0)-time.time())
            require(wait<=0,f"Установку можно повторить через {wait} с.")
        b.busy=True
        operation_id=None
        try:
            operation=policy.begin_operation(b,plan["kind"],uid,plan)
            operation_id=operation["id"]
            plan=dict(plan,operation_id=operation_id)
            b.install74.backup(b,g)
            old=s.get("pending04") or {}
            same=(old.get("kind")==plan["kind"] and old.get("selected")==plan["selected"]
                  and old.get("rev")==s.get("rev8",0))
            s["pending04"]=dict(kind=plan["kind"],target=plan["target"],selected=plan["selected"],
                                 operation_id=operation_id,rev=s.get("rev8",0)+1,
                                 structure=bool(same and old.get("structure")),
                                 verified=old.get("verified",{}) if same else {})
            s["rev8"]=s.get("rev8",0)+1
            b.db.save()
            await apply(b,g,dict(plan,actor=uid))
            checkpoint={k:s[k] for k in ("pending04","fresh_started","cool04") if k in s}
            if plan["kind"] in ("install","fresh"):
                s.pop("fresh_started",None)
                s["cool04"]=time.time()+120
            s.pop("pending04",None)
            s["report04"]="Готово • "+" · ".join(plan["lines"])
            if plan["kind"] in ("install","fresh","panels"):
                check=s.get("panel_check10",{})
                s["report04"]+=f" • Проверено кнопок и списков: {check.get('count',0)}. Сохранено панелей без повторной публикации: {check.get('skipped',0)}."
            policy.update_operation(b,operation_id,status="complete",step="complete")
            return dict(report=s["report04"])
        except Exception as exc:
            logging.exception("Установка %s",g.id)
            if operation_id:
                try:
                    policy.update_operation(b,operation_id,status="failed",step="error",error=exc)
                except Exception:
                    logging.exception("Не удалось записать журнал операции %s",g.id)
            detail=str(exc) if isinstance(exc,ValueError) else exc.text if isinstance(exc,web.HTTPBadRequest) else ""
            s["report04"]="Операция прервана. Проверьте права и повторите предпросмотр. Сохранённые ID будут использованы повторно."
            if detail:
                s["report04"]+=" "+detail[:200]
            try:
                b.db.save()
            except Exception:
                s.pop("cool04",None)
                if 'checkpoint' in locals():
                    s.update(checkpoint)
                logging.exception("Не удалось записать отчёт установки %s",g.id)
                s["report04"]="Запись базы не подтверждена. Проверьте базу и существующие объекты Discord перед повтором."
            raise web.HTTPConflict(text=s["report04"]) from exc
        finally:
            b.busy=False
            b.health8.log(b,g,uid,"Мастер • "+plan["kind"],s.get("report04",""))
