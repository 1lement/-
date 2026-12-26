"""One deployment snapshot per process, one delivery cursor per guild."""
import ast
import asyncio
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parent
STATE=Path("data/bunker-releases.json")
KEY="обновления"
LABELS={"new":"Новое","changed":"Изменения","fixed":"Исправления"}
AREAS={
    "mod":"Модерация и наказания","support":"Поддержка и обращения",
    "support_motion":"Оформление поддержки","greeting":"Приветствия",
    "steam_login":"Вход через Steam","portal":"Подключение Steam и веб-панель",
    "settings":"Настройки сервера","access":"Права участников",
    "community":"Вступление в клан и справочник","onboarding":"Набор и уведомления",
    "guests":"Гостевой доступ","vault":"Сейф кодов","music":"Музыка",
    "events":"Сборы и явка","tournament":"Турниры","assistant":"Помощник CORE",
    "raid":"Рейды","art":"Карточки игроков","cards":"Карточки игроков",
    "engine":"Игровая статистика и награды","layout":"Каналы и роли",
    "install":"Установка сервера","health":"Диагностика","journal":"Журнал событий",
    "manual":"Руководства и ответы на вопросы","account":"Личный кабинет",
    "dashboard":"Панель управления","bunker_config":"Настройки сервера",
    "bunker_accounts":"Вход и личный кабинет","bunker_releases":"Уведомления об обновлениях",
    "style":"Оформление сайта","viewer":"3D-бункер","model":"3D-бункер",
    "mail":"Личные уведомления","verify":"Проверка участников","themes":"Оформление карточек",
    "operations":"Управление кланом","runtime":"Команды и панели Discord",
    "bunker_web":"Веб-панель","manifest":"Доступность команд","live":"Активность клана"
}
FEATURES={
 "runtime":{"roster":"Состав клана","roomrights":"Права в приватных комнатах","roomview":"Управление комнатами",
            "voice_entry":"Вход в голосовые комнаты","levelcard":"Карточка уровня","send_event":"Объявления о сборах",
            "eventcard":"Карточки сборов","announce_level":"Уведомления о повышении уровня","activeids":"Учёт голосовой активности",
            "boardbuttons":"Кнопки панелей Discord","publish":"Обновление панелей в каналах"},
 "operations":{"positions":"Позиции отряда","select":"Выбор позиции на сборе","steam":"Проверка часов в Rust",
               "application":"Подача заявки в клан","stats":"Статистика клана","radio_off":"Завершение радиодисциплины",
               "comms":"Радиодисциплина","inactive":"Отчёт о неактивных игроках"},
 "mod":{"filter_message":"Фильтр спама и сообщений","history":"История наказаний","rank":"Права модераторов"},
 "support":{"new_case":"Создание обращения","appoint":"Назначение исполнителей","permissions":"Доступ к обращениям",
            "history":"История обращений","analytics":"Статистика поддержки","tick":"Напоминания по обращениям"},
 "onboarding":{"notifications":"Настройка личных уведомлений","profile":"Условия набора в клан"},
 "vault":{"allowed":"Доступ к кодам","roles":"Роли сейфа","legacy":"Перенос кодов"},
 "events":{"reserve":"Резерв участников","summary":"Итоги сборов","credited":"Учёт явки"},
 "settings":{"verify_target":"Проверка привязок ролей и каналов","repair":"Восстановление привязок"},
 "layout":{"rights":"Права на каналы","channel_permissions":"Доступ к каналам","setup":"Установка структуры сервера"}
}
_history=None


def snapshot(root):
    files={}
    commands=set()
    features={}
    command_bodies={}
    for folder in ("","core","cogs","assets","bunker_ui"):
        for path in sorted((root/folder).glob("*")):
            if path.is_symlink() or not path.is_file() or path.name.startswith((".", "test_")):
                continue
            if path.name not in ("requirements.txt","manifest.json","bothost.json") and path.suffix not in (
                    ".py",".js",".css",".html",".glb",".gif",".webp",".svg",".ttf",".png"):
                continue
            raw=path.read_bytes()
            if path.suffix==".py":
                tree=ast.parse(raw)
                raw=ast.dump(tree).encode()
                for fn in tree.body:
                    if isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)) and fn.name in FEATURES.get(path.stem,{}):
                        features.setdefault(path.relative_to(root).as_posix(),{})[fn.name]=hashlib.sha256(ast.dump(fn).encode()).hexdigest()
                if folder=="cogs":
                    for fn in ast.walk(tree):
                        if isinstance(fn,ast.AsyncFunctionDef):
                            for dec in fn.decorator_list:
                                if isinstance(dec,ast.Call) and getattr(dec.func,"attr","")=="command":
                                    for arg in dec.keywords:
                                        if arg.arg=="name" and isinstance(arg.value,ast.Constant) and re.fullmatch(r"[a-z0-9_-]{1,32}",str(arg.value.value)):
                                            command_bodies[arg.value.value]=hashlib.sha256(ast.dump(fn).encode()).hexdigest()
                    for node in ast.walk(tree):
                        if isinstance(node,ast.Call) and getattr(node.func,"attr","")=="command":
                            for kw in node.keywords:
                                if kw.arg=="name" and isinstance(kw.value,ast.Constant):
                                    commands.add(str(kw.value.value))
            elif path.name=="manifest.json":
                manifest=json.loads(raw)
                raw=json.dumps(manifest,sort_keys=True).encode()
                for key,v in manifest.get("commands",{}).items():
                    if manifest.get("modules",{}).get(v.get("module"),{}).get("enabled",True):
                        commands.add(key)
            elif path.suffix in (".js",".css",".html"):
                raw=raw.replace(b"\r\n",b"\n").strip()
            files[path.relative_to(root).as_posix()]=hashlib.sha256(raw).hexdigest()
    return dict(files=files,features=features,bodies=command_bodies,commands=sorted(k for k in commands if re.fullmatch(r"[\w-]{1,32}",k)))


def notes(root):
    try:
        obj=json.loads((root/"release.json").read_text(encoding="utf-8-sig"))
        if not isinstance(obj,dict) or not isinstance(obj.get("title"),str) or not 1<=len(obj["title"])<=100:
            return {}
        out={"title":obj["title"]}
        for k in LABELS:
            rows=obj.get(k,[])
            if not isinstance(rows,list) or len(rows)>5 or not all(isinstance(t,str) and 0<len(t)<=160 for t in rows):
                return {}
            out[k]=rows
        return out if any(out[k] for k in LABELS) else {}
    except (OSError,ValueError):
        return {}


def detect(root,state):
    old=json.loads(state.read_text("utf8")) if state.exists() else {}
    current=snapshot(root)
    note=notes(root)
    previous=old.get("snapshot",{})
    history=old.get("history",[])
    custom=bool(note and note!=old.get("last_note"))
    if previous.get("files")==current["files"] and not custom:
        return history
    seq=(history[0]["seq"] if history else 0)+1
    if custom:
        entry=note.copy()
    else:
        before=previous.get("files",{})
        after=current["files"]
        touched=[p for p in set(before)|set(after) if before.get(p)!=after.get(p)]
        areas=set()
        for p in touched:
            stem=Path(p).stem
            a=previous.get("features",{}).get(p,{})
            b=current["features"].get(p,{})
            labels={FEATURES[stem][k] for k in a.keys() & b.keys() if a[k]!=b[k]}
            if labels:
                areas.update(labels)
            else:
                areas.add(AREAS.get(stem,"Веб-панель" if p.startswith("bunker_ui/") else
                          "Оформление карточек" if p.startswith("assets/") else "Работа бота"))
        areas=sorted(areas)
        entry=dict(title="Обновление BUNKER",new=[],changed=[],fixed=[])
        if previous:
            for a,b,key,label in [(current,previous,"new","Добавлены команды"),(previous,current,"changed","Убраны команды")]:
                delta=sorted(set(a["commands"])-set(b["commands"]))
                if delta:
                    entry[key].append(label+" · "+" ".join("/"+n for n in delta[:8]))
            a,b=previous.get("bodies",{}),current["bodies"]
            changed=sorted(k for k in a.keys() & b.keys() if a[k]!=b[k])
            if changed:
                entry["changed"].append("Изменены команды · "+" ".join("/"+k for k in changed[:8]))
            entry["changed"].extend(areas[:12])
        else:
            entry["new"].append("Список обновлений теперь доступен на сайте и в Штабе.")
    entry.update(seq=seq,date=datetime.now(timezone(timedelta(hours=3))).isoformat(timespec="seconds"))
    history=[entry,*history[:49]]
    state.parent.mkdir(parents=True,exist_ok=True)
    tmp=state.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(snapshot=current,history=history,last_note=note or old.get("last_note")),
                              ensure_ascii=False),encoding="utf8")
    os.replace(tmp,state)
    return history


def history():
    global _history
    if _history is None:
        _history=detect(ROOT,STATE)
    return _history


def enabled(b, g):
    s = b.s
    return (s.get("guild") == g.id and s.get("ready")
            and "updates" in s.get("installation_sections", ())
            and "updates" not in s.get("installation_disabled", ())
            and not s.get("disabled8", {}).get("updates")
            and "updates" not in getattr(getattr(b, "access8", None), "blocked", ()))


def notice(item, marker, current):
    import discord as d
    embed = d.Embed(title=item["title"], colour=0xff773f,
                    description="Новая версия уже запущена. Участникам ничего устанавливать не нужно."
                    if current else "Предыдущий выпуск • действия доступны в последнем сообщении.")
    for k, label in LABELS.items():
        if item[k]:
            embed.add_field(name=label, value="\n".join("• "+line for line in item[k])[:1024], inline=False)
    embed.set_footer(text=marker)
    view = d.ui.View(timeout=180)
    if current:
        embed.add_field(name="Что делать владельцу или техадминистратору",
                        value="Проверьте Штаб. Если остались старые кнопки, обновите панели ниже. "
                              "Для подключения новых разделов откройте /setup → Модули. "
                              "Если команда недоступна, проверьте права через /diag.", inline=False)
        view.add_item(d.ui.Button(label="Обновить панели", style=d.ButtonStyle.primary,
                                  custom_id=f"b7:release:{item['seq']}:preview"))
    return embed, view if current else None


async def interact(b, i, key):
    import discord as d
    import bunker_setup
    import bunker_roles
    from aiohttp import web
    g, s = i.guild, b.s
    rows = history()
    seq, _, action = key.removeprefix("b7:release:").partition(":")
    async def reply(text, view=None):
        return await i.followup.send(text, ephemeral=True, **({"view":view} if view else {}))
    await i.response.defer(ephemeral=True, thinking=True)
    if not g or not enabled(b, g):
        return await reply("Уведомления отключены. Проверьте разделы в /setup.")
    c = g.get_channel(s["channels"].get(KEY, 0))
    if (not c or c.type != d.ChannelType.text or c.id != i.channel_id
            or not c.category_id or c.category_id != s["cats"].get("ШТАБ")
            or any(k != KEY and v == c.id for k, v in s["channels"].items())
            or not b.journal.private(c) or not bunker_roles.admin(b, g, i.user.id)):
        return await reply("Только владелец или техадминистратор в закрытом канале обновлений.")
    if not rows or seq != str(rows[0]["seq"]) or s.get("release_cursor") != rows[0]["seq"]:
        return await reply("Это старое уведомление. Откройте последний выпуск.")
    version = f"{seq}:{rows[0]['date']}"
    if s.get("panels_release") == version:
        return await reply("Панели для этого выпуска уже обновлены. Проверьте Штаб и /diag.")
    if s.get("pending04") or b.bunker.maintenance(s):
        return await reply("Сначала завершите обслуживание или незавершённую операцию в /setup.")
    try:
        if action == "preview":
            result = await bunker_setup.handle(b, g, i.user.id,
                dict(op="preview", kind="panels", rev=s.get("rev8", 0)), release=True)
            view = d.ui.View(timeout=300)
            view.add_item(d.ui.Button(label="Подтвердить обновление", style=d.ButtonStyle.success,
                custom_id=f"b7:release:{seq}:apply:{result['token']}"))
            return await reply("Будет создана резервная копия. Бот обновит постоянные панели "
                "в подключённых каналах, восстановит недостающие сообщения и отключит панели "
                "неактивных разделов. Роли, каналы и выбор модулей сохранятся. "
                "Подтверждение действует 5 минут. Для отмены закройте это окно.", view)
        if not action.startswith("apply:"):
            return await reply("Откройте уведомление заново.")
        await bunker_setup.handle(b, g, i.user.id, dict(op="apply", token=action[6:]), release=True)
        s["panels_release"] = version
        b.db.save()
    except web.HTTPForbidden:
        return await reply("Нет доступа к управлению сервером. Проверьте роль и лицензию.")
    except web.HTTPException as exc:
        return await reply(exc.text[:1500] + " Откройте последнее уведомление или /setup.")
    except Exception:
        logging.exception("Обновление панелей на сервере %s", g.id)
        return await reply("Результат не подтверждён. Проверьте Штаб, /diag и отчёт в /setup.")
    return await reply("Обновление завершено. Проверьте меню в Штабе. Если панель отсутствует, "
                       "проверьте привязку канала в /setup и права бота через /diag.")


async def deliver(b,g,rows):
    import discord as d
    s=b.s
    if not rows or not s.get("ready") or s.get("guild")!=g.id or b.busy or s.get("rebuild") or s.get("quarantine"):
        return
    last=s.get("release_cursor")
    if last is not None and last>rows[0]["seq"]:
        last=None
    if last==rows[0]["seq"]:
        return
    cat=g.get_channel(s["cats"].get("ШТАБ",0))
    if not cat or cat.type!=d.ChannelType.category:
        return
    if not enabled(b,g): return
    cid=s["channels"].get(KEY)
    channel=g.get_channel(cid) if cid else None
    if cid and channel is None:
        return
    if not channel: return
    if (channel.category_id!=cat.id or channel.type!=d.ChannelType.text or
        not b.journal.private(channel) or any(k!=KEY and v==channel.id for k,v in s["channels"].items())):
        logging.warning("Проверьте закрытый канал обновлений Штаба на сервере %s",g.id)
        return
    perms=channel.permissions_for(g.me)
    if not (perms.view_channel and perms.send_messages and perms.read_message_history and perms.embed_links):
        return
    # Recover after the process stopped between Discord accepting the post and db.save().
    sent=set()
    async for msg in channel.history(limit=50):
        if msg.author.id==g.me.id:
            sent.update(e.footer.text for e in msg.embeds)
    # Avoid flooding the channel when a long-disabled module is enabled again.
    batch=rows[:1] if last is None or rows[0]["seq"]-last>3 else [r for r in rows if r["seq"]>last]
    for item in reversed(batch):
        marker=f"BUNKER • Выпуск {item['seq']} • {item['date'][:10]}"
        if marker not in sent:
            embed, view = notice(item, marker, item["seq"] == rows[0]["seq"])
            if (not enabled(b,g) or s["channels"].get(KEY)!=cid or b.busy
                    or s.get("rebuild") or not b.journal.private(channel)):
                return
            await channel.send(embed=embed,allowed_mentions=d.AllowedMentions.none(),
                               **({"view":view} if view else {}))
        prior=s.get("release_cursor")
        s["release_cursor"]=item["seq"]
        try:
            b.db.save()
        except Exception:
            s["release_cursor"]=prior
            raise


async def publish(b,g):
    if b.bunker.setup_lock.locked():
        return
    async with b.bunker.setup_lock:
        try:
            await deliver(b,g,history())
        except Exception:
            logging.exception("Не удалось доставить обновление в Штаб %s",g.id)
