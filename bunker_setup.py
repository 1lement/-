"""Guild-local installation. Discord mutations are checkpointed by ID."""
import logging, secrets, time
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
    return dict(labels={k:v[0] for k,v in policy.SECTIONS.items()},selected=sorted(set(selected)|{"hq"}),
                available=policy.available(blocked), reset=list(RESET), pending=s.get("pending04"),
                tech=bool(roles.ids(s,roles.TECH)),report=s.get("report04",""),
                wait=max(0,int(s.get("cool04",0)-time.time())))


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


def preview(b,g,kind,target,values):
    s=b.s
    meta=describe(b,g)
    require(isinstance(kind,str) and isinstance(target,(str,type(None))) and kind in ("install","remove","settings","module","stats","panels"),"Неизвестная операция")
    out=dict(kind=kind,target=target,rev=s.get("rev8",0),lines=[],selected=meta["selected"])
    lines=out["lines"]
    require(kind=="install" or s.get("ready"),"Сначала завершите установку")
    if kind=="remove":
        require(target in policy.SECTIONS and target not in meta["selected"] and s.get("wizard04"),"Сначала отключите раздел")
        out["remove"]=removable(s,g,target)
        require(out["remove"],"Нет собственных объектов для удаления")
        lines.extend(f"Удалить {key} · {cid}" for _,key,cid in out["remove"])
    elif kind=="module":
        require(target in RESET,"Выберите раздел")
        lines.append("Сброс параметров • "+policy.SECTIONS[target][0]+" • "+", ".join(RESET[target]))
    elif kind!="install":
        lines.append(dict(settings="Сбросить режим журнала и настройки защиты от спама",stats="Начать новый период сезонной статистики сборов",panels="Обновить постоянные панели")[kind])
    else:
        require(isinstance(values,list) and all(isinstance(k,str) and k in meta["available"] for k in values),"Проверьте разделы и тариф")
        chosen=set(values)|{"hq"}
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
        for group,names in (("cats",cats),("channels",channels)):
            for key in sorted(names):
                cid=s[group].get(key)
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


async def apply(b,g,plan):
    s=b.s
    kind=plan["kind"]
    if kind=="install":
        chosen=set(plan["selected"])
        await b.setup(g,b.db,selected=chosen)
        require(roles.admin(b,g,plan["actor"]) and licenses.allowed(g.id) and chosen<=set(describe(b,g)["available"]),"Проверьте доступ и тариф")
        s.update(wizard04=True,safe_install=True,web_first=True,ready=True,
                 installation_sections=sorted(chosen),installation_disabled=sorted(policy.disabled_modules(chosen)))
        for key in chosen:
            s.setdefault("disabled8",{}).pop(key,None)
        b.db.save()
    elif kind=="remove":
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
    if kind in ("install","panels"):
        for key in b._panel_keys:
            if not b.panel_enabled(key):
                await b.deactivate_panel(g,key)
            elif key in s["panels"]:
                s["panels"][key].pop("sig",None)
        for key,card,buttons in b.panels(g):
            if b.panel_enabled(key) and b.chan(g,key):
                await b.publish(b.chan(g,key),key,card,buttons)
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
        if plan["kind"]=="install":
            require(time.time()>=s.get("cool04",0),"Между установками должно пройти 120 секунд")
        b.busy=True
        try:
            b.install74.backup(b,g)
            s["pending04"]=dict(kind=plan["kind"],target=plan["target"],selected=plan["selected"])
            s["rev8"]=s.get("rev8",0)+1
            b.db.save()
            await apply(b,g,dict(plan,actor=uid))
            if plan["kind"]=="install":
                s["cool04"]=time.time()+120
            s.pop("pending04",None)
            s["report04"]="Готово • "+" · ".join(plan["lines"])
            return dict(report=s["report04"])
        except Exception as exc:
            logging.exception("Установка %s",g.id)
            s["report04"]="Операция прервана. Проверьте права и повторите предпросмотр. Сохранённые ID будут использованы повторно."
            raise web.HTTPConflict(text=s["report04"]) from exc
        finally:
            b.busy=False
            b.health8.log(b,g,uid,"Мастер • "+plan["kind"],s.get("report04",""))
            b.db.save()
