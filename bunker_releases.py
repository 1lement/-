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
    layout=b.console8.layout
    cid=s["channels"].get(KEY)
    channel=g.get_channel(cid) if cid else None
    if cid and channel is None:
        return
    if not channel:
        matches=[c for c in cat.text_channels if c.name.split("・")[-1]==KEY]
        if len(matches)>1:
            return
        if matches:
            channel=matches[0]
        else:
            channel=await b.dispatch.send(g.create_text_channel,layout.channel_name(KEY),category=cat,
                overwrites=layout.channel_permissions(g,s,"ШТАБ",KEY,False),
                reason="BUNKER • уведомления о новых выпусках")
    if (channel.category_id!=cat.id or channel.type!=d.ChannelType.text or
        not b.journal.private(channel) or any(k!=KEY and v==channel.id for k,v in s["channels"].items())):
        logging.warning("Проверьте закрытый канал обновлений Штаба на сервере %s",g.id)
        return
    if not cid:
        s["channels"][KEY]=channel.id
        s["rev8"]=s.get("rev8",0)+1
        b.db.save()
    perms=channel.permissions_for(g.me)
    if not (perms.send_messages and perms.read_message_history and perms.embed_links):
        return
    # Recover after the process stopped between Discord accepting the post and db.save().
    sent=set()
    async for msg in channel.history(limit=50):
        if msg.author.id==g.me.id:
            sent.update(e.footer.text for e in msg.embeds)
    batch=rows[:1] if last is None else [r for r in rows if r["seq"]>last]
    for item in reversed(batch):
        marker=f"BUNKER • Выпуск {item['seq']} • {item['date'][:10]}"
        if marker not in sent:
            embed=d.Embed(title=item["title"],colour=0xff773f)
            for k,label in LABELS.items():
                if item[k]:
                    embed.add_field(name=label,value="\n".join("• "+line for line in item[k]),inline=False)
            embed.set_footer(text=marker)
            if b.busy or s.get("rebuild") or not b.journal.private(channel):
                return
            await channel.send(embed=embed,allowed_mentions=d.AllowedMentions.none())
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
