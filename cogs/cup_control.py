"""One tournament state machine per guild, shared by Discord and the website."""
import asyncio
import logging
import re
import secrets
import time
from datetime import datetime
import discord as d
from aiohttp import web
from bunker_roles import matches as has_role
from ..core.engine import MSK
from . import cup_rooms as rooms, cup_rules as rules, cup_teams as teams
from .cup_delivery import deliver

lock = asyncio.Lock()
ACTIVE = ("open","preparing","live")
PHASES = {"preparing":"Подготовка комнат","open":"Регистрация","live":"Идёт","done":"Завершён","short":"Недостаточно игроков","cancelled":"Отменён"}


def manager(s,g,m,c):
    return bool(m and not m.bot and m.guild.id==g.id and (
        g.owner_id==m.id or getattr(getattr(m,"guild_permissions",None),"administrator",False)
        or has_role(s,m,rooms.MANAGERS) or (c and c["phase"] in ACTIVE and str(m.id) in [c.get("host"),*c.get("judges",[])])))


def require(ok, text="Состояние турнира изменилось. Откройте свежую карточку."):
    if not ok:
        raise ValueError(text)


def preflight(b,g):
    require(b.s.get("ready") and b.running04("cups"),"Подключите «Турниры» в разделе «Модули». Нужен Pro.")
    ch, problem=b.arena.destination(g,b.s)
    require(not problem,problem)
    rooms.preflight(g)
    return ch


def changed(b,c,actor,op):
    c["revision"]=c.get("revision",0)+1
    c["stamp"]=None
    c["retry"]=0
    c["actions"]=[*c.get("actions",[])[-99:],dict(at=int(time.time()),actor=str(actor),action=op)]
    b.db.save()


def options(c, value, g):
    mode=value.get("mode",c.get("mode","personal"))
    minutes=value.get("cleanup",c.get("cleanup",5))
    host=str(value.get("host",c["host"]))
    require(mode in ("personal","pair") and type(minutes) is int and 0<=minutes<=30,
            "Выберите режим комнат и задержку от 0 до 30 минут.")
    require(host.isascii() and host.isdecimal() and len(host)<=20,"Проверьте ID ведущего.")
    m=g.get_member(int(host))
    require(m and not m.bot,"Ведущий должен находиться на сервере.")
    require(mode==c.get("mode") or c["phase"]=="open","Режим комнат выбирается до старта.")
    judges=value.get("judges",c.get("judges",[]))
    require(isinstance(judges,list) and len(judges)<=8, "Можно указать до 8 судей.")
    for uid in judges:
        require(isinstance(uid,str) and re.fullmatch(r"[1-9][0-9]{0,19}",uid)
                and (judge:=g.get_member(int(uid))) and not judge.bot, "Проверьте список судей.")
    judges=list(dict.fromkeys(uid for uid in judges if uid!=host))
    team=value.get("teamSize",c.get("teamSize",1))
    series=value.get("bestOf",c.get("bestOf",1))
    reserve=value.get("reserve",c.get("reserve",0))
    checkin=value.get("checkin",c.get("checkin",False))
    bronze=value.get("bronzeEnabled",c.get("bronzeEnabled",False))
    captains=value.get("captainTeams",c.get("captainTeams",False))
    require(type(bronze) is bool and type(captains) is bool
            and (not bronze or c["size"]>=4) and (not captains or type(team) is int and team>1),
            "Бронза доступна от четырёх мест, капитаны — только в командах.")
    require(captains==c.get("captainTeams",False) or not c["players"],
            "Режим формирования команд фиксируется после первой регистрации.")
    require(type(team) is int and team in (1,2,3,5) and type(series) is int and series in (1,3,5),
            "Проверьте формат команд и серии.")
    require(type(reserve) is int and 0<=reserve<=10 and type(checkin) is bool,
            "Резерв должен быть от 0 до 10 игроков.")
    require(team==c.get("teamSize",1) or not c["players"],"Формат зафиксирован после первой записи.")
    require(len(c["players"])<=team*c["size"]+reserve,"В резерве уже есть игроки.")
    rewards=value.get("rewards",c.get("rewards",{}))
    require(isinstance(rewards,dict) and set(rewards)<={"bp","xp","scrap"}
            and all(type(n) is int and 0<=n<=1000 for n in rewards.values()),"Размер каждого приза от 0 до 1000.")
    rewards={k:rewards.get(k,0) for k in ("bp","xp","scrap")}
    if c["phase"]!="open":
        require((series,team,checkin,reserve)==(c.get("bestOf",1),c.get("teamSize",1),c.get("checkin",False),c.get("reserve",0))
                and all(v==c.get("rewards",{}).get(k,0) for k,v in rewards.items()),"Правила фиксируются при старте.")
        require(bronze==c.get("bronzeEnabled",False) and captains==c.get("captainTeams",False),
                "Правила фиксируются при старте.")
    if c.get("host")!=host or judges!=c.get("judges",[]):
        c.pop("brief",None)
        c.pop("report_id",None)
    c.update(mode="personal" if team>1 else mode,cleanup=minutes,host=host,judges=judges,
             teamSize=team,bestOf=series,checkin=checkin,reserve=reserve,rewards=rewards,
             bronzeEnabled=bronze,captainTeams=captains)


def create(b,g,actor,fields,settings=None):
    old=b.s.get("cup")
    require(not old or old["phase"] not in ACTIVE,"Завершите или отмените текущий турнир.")
    require(not old or not (old.get("resources") or old.get("temp_role")),"Дождитесь очистки прошлого турнира.")
    preflight(b,g)
    fields=list(fields)
    if settings is None and (match:=re.fullmatch(r"(\d{1,2})\s*[xх×ХX]\s*([1235])",fields[2].strip())):
        fields[2]=match[1]
        settings={"teamSize":int(match[2])}
    c=b.arena.create(b.db.uid(),fields,int(time.time()))
    default_mode = "pair" if settings is None else settings.get("mode", "personal")
    room_policy = "match" if settings is None or settings.get("matchRooms") else "legacy"
    c.update(host=str(actor),mode=default_mode,room_policy=room_policy,cleanup=5,ready=[],managed=True)
    options(c,settings or {},g)
    if old:
        b.s.setdefault("cups",[]).append(old)
    b.s["cup"]=c
    changed(b,c,actor,"Создан турнир")
    return c


def terminal(b,c,now):
    if c["phase"] in ACTIVE or "cleanup_at" in c:
        return
    c["finished"]=now
    c["cleanup_at"]=now+(60*c.get("cleanup",5) if c["phase"]=="done" else 0)
    c["paused"]=False
    if c["phase"]=="done":
        rules.grant(b.db,c)
        c["step"]="Финал подтверждён"
    if not c.get("resources") and not c.get("temp_role"):
        c["cleaned"]=True


def standings(c):
    if not c["rounds"]:
        return "Сетка появится после закрытия регистрации."
    lines=[]
    labels=rules.names(c)
    for a,row in enumerate(c["rounds"][:-1]):
        for j in range(len(row)//2):
            pair=row[2*j:2*j+2]
            winner=c["rounds"][a+1][j]
            names=" / ".join(labels.get(u,"—")[:22] for u in pair)
            lines.append(f"{a+1}.{j+1}  {names}"+rules.scoreline(c,a,j,pair)+(" → "+labels[winner][:22] if winner else ""))
    if pair:=rules.bronze_pair(c):
        winner=c.get("bronzeWinner")
        lines.append("🥉 Бронза · "+" / ".join(labels[u][:22] for u in pair)
                     +rules.scoreline(c,*rules.bronze_slot(c),pair)+(" → "+labels[winner][:22] if winner else ""))
    return "\n".join(lines)


def operate(b,g,c,actor,name,args,can_manage):
    """Synchronous validation and state change. External work is picked up by tick."""
    require(c and len(args)>=2 and args[0]==c["id"])
    key, op, *rest=args
    u=str(actor)
    now=int(time.time())
    def button(action,title):
        return "cup."+key+"."+action+"|"+title[:80]
    def check_version():
        require(rest and rest[-1]==str(c.get("revision",0)))
    if op=="rules":
        return rules.format_name(c)+" · "+c["info"],[]
    if op=="grid":
        return "Актуальная GIF-сетка опубликована в канале «турниры». Пары и счёт обновляются в этом сообщении.",[]
    if op=="ready":
        require(c["phase"]=="open" and u in c["players"] and 0<c["start"]-now<=600,
                "Подтвердить готовность могут зарегистрированные игроки за 10 минут до старта.")
        if u not in c.setdefault("ready",[]):
            c["ready"].append(u)
            changed(b,c,u,"Готов")
        return "Готовность подтверждена.",[]
    if op in ("team","teamcreate","teaminvite","teamaccept","teamdecline","teamleave","teamwithdraw"):
        require(c.get("captainTeams") and c["phase"]=="open" and now<c["start"]
                and u in c["players"] and u in b.db.online,
                "Команды доступны зарегистрированным игрокам до старта.")
        if op=="team":
            captain=teams.group_of(c,u)
            incoming=c.get("invites",{}).get(u)
            opts=[]
            if incoming:
                opts.extend([button("teamaccept."+incoming,"Принять приглашение"),
                             button("teamdecline."+incoming,"Отклонить приглашение")])
            if not captain:
                opts.append(button("teamcreate","Создать команду"))
                return ("Приглашение от "+c["players"].get(incoming,"игрока") if incoming
                        else "Создайте команду или дождитесь приглашения."),opts
            roster=c["draftTeams"][captain]
            opts.append(button("teamleave","Распустить команду" if captain==u else "Покинуть команду"))
            if captain==u:
                pending=c.get("invites",{})
                for target,sender in pending.items():
                    if sender==u:
                        opts.append(button("teamwithdraw."+target,"Отозвать: "+c["players"].get(target,target)))
                if len(roster)+sum(v==u for v in pending.values())<c["teamSize"]:
                    available=[x for x in c.get("order",c["players"]) if x in b.db.online
                               and x not in pending and not teams.group_of(c,x)]
                    page=int(rest[0]) if rest and rest[0].isdigit() else 0
                    page=max(0,min(page,max(0,(len(available)-1)//15)))
                    for target in available[page*15:(page+1)*15]:
                        opts.append(button("teaminvite."+target,"Пригласить: "+c["players"][target]))
                    if page: opts.append(button("team."+str(page-1),"← Назад"))
                    if (page+1)*15<len(available): opts.append(button("team."+str(page+1),"Далее →"))
            return "Команда · "+", ".join(c["players"][x] for x in roster),opts
        if op=="teamcreate":
            teams.create(c,u)
        elif op=="teamleave":
            teams.leave(c,u)
        else:
            require(len(rest)==1 and re.fullmatch(r"[1-9][0-9]{0,19}",rest[0]),"Некорректный игрок.")
            if op=="teaminvite":
                require(rest[0] in b.db.online,"Игрок больше не в клане.")
                teams.invite(c,u,rest[0])
            elif op=="teamwithdraw":
                teams.withdraw(c,u,rest[0])
            else:
                teams.respond(c,u,rest[0],op=="teamaccept")
        changed(b,c,u,op)
        return "Изменения команды сохранены. Игроки могут открыть «Моя команда» для ответа.",[button("team","Моя команда")]
    if op in ("join","leave","mine","list"):
        if op in ("join","leave"):
            require(u in b.db.online,"Требуется роль участника клана.")
        msg,buttons=b.arena.action(c,args,u,name,False,now)
        if op in ("join","leave"):
            if op=="leave" and u in c.get("ready",[]):
                c["ready"].remove(u)
            if op=="leave":
                teams.leave(c,u)
            changed(b,c,u,op)
        if op=="mine" and c["phase"]=="live" and u in rooms.active_players(c):
            cid=rooms.link(c,u)
            msg+="\n"+(f"Ваш голосовой канал <#{cid}>" if cid else "Комната готовится.")
        return msg,buttons
    require(can_manage,"Управлять может ведущий, судья, Лидер, CEO Лидер или администратор.")
    judge_only=u in c.get("judges",[]) and u!=c.get("host") and not manager(b.s,g,g.get_member(int(u)),None)
    if op in ("cancel","abort","repair","mode","series","retry_post"):
        require(not judge_only,
                "Судья может управлять матчами. Настройки и отмена доступны ведущему и руководству.")
    version=str(c.get("revision",0))
    if op=="manage":
        opts=[button("grid","Сетка"),button("links","Комнаты")]
        if not judge_only and not any(x.get("creating10") for x in (b.s,c)):
            opts.append(button("repair","Восстановить"))
        if c["phase"]=="live":
            opts.extend([button("resume" if c.get("paused") else "pause","Продолжить" if c.get("paused") else "Пауза"),
                         button("result","Указать победителя"),button("dq","Дисквалификация")])
            if c.get("history"):
                opts.append(button("undo","Исправить последний результат"))
        if c["phase"]=="open" and not judge_only:
            if c.get("teamSize",1)==1:
                opts.append(button("mode","Комнаты по матчам" if c["mode"]=="personal" else "Личные комнаты"))
            opts.append(button("series."+version,"Сменить серию · BO"+str(c.get("bestOf",1))))
        if c["phase"] in ACTIVE and not judge_only:
            opts.append(button("cancel","Отменить турнир"))
        status="Пауза" if c.get("paused") else PHASES[c["phase"]]
        return (f"{c['name']} · {rules.format_name(c)} · {status}\nВедущий <@{c['host']}> · Готовы {len(c.get('ready',[]))} из {len(c['players'])}"
                f"\nРезультатов — {len(c.get('history',[]))} · Активных — {len(list(b.arena.matches(c)))}"
                f"\n{c.get('fault') or c.get('step','Ожидание старта')}"),opts
    if op=="links":
        rows=[f"<#{cid}>" for k,cid in c.get("resources",{}).items() if k!="category"]
        return "\n".join(rows) or "Комнаты появятся после жеребьёвки.",[]
    if op=="retry_post":
        check_version()
        key=c.get("uncertain")
        require(key and key in c.get("sending",{}),"Повтор уже не требуется.")
        c["retry_sends"]=[key]
        c.pop("uncertain",None)
        c.pop("post_error",None)
        c.pop("post_retry",None)
        changed(b,c,u,"Подтверждён повтор публикации")
        return "Публикация будет проверена повторно.",[]
    if op=="repair":
        for state in (b.s,c):
            state.pop("creating10",None)
        for champion, cup_id in b.s.get("cup_honours",{}).items():
            if g.get_member(int(champion)):
                b.s.setdefault("cup_awards",{}).setdefault(champion,cup_id)
        c.pop("post_retry",None)
        c.pop("fault",None)
        c.pop("retry",None)
        b.s.pop("cup_award_retry",None)
        changed(b,c,u,"Восстановление")
        return "Бот проверит комнаты, роли и незавершённые действия.",[]
    require(c["phase"] in ACTIVE)
    if op=="series":
        check_version()
        require(c["phase"]=="open" and now<c["start"])
        c["bestOf"]={1:3,3:5,5:1}[c.get("bestOf",1)]
        msg="Установлена серия BO"+str(c["bestOf"])+"."
    elif op=="mode":
        require(c["phase"]=="open" and c.get("teamSize",1)==1)
        c["mode"]="pair" if c["mode"]=="personal" else "personal"
        msg="Установлены комнаты по матчам." if c["mode"]=="pair" else "Установлены личные комнаты."
    elif op in ("pause","resume"):
        require(c["phase"]=="live" and bool(c.get("paused"))==(op=="resume"))
        c["paused"]=op=="pause"
        msg="Турнир приостановлен." if c["paused"] else "Турнир продолжается."
    elif op=="undo":
        require(c["phase"]=="live" and c.get("history"),"Нет доступных результатов для отмены.")
        return "Отменить последний результат · "+rules.names(c)[c["history"][-1][2]]+"?",[button("revert."+version,"Отменить результат")]
    elif op=="revert":
        check_version()
        require(c["phase"]=="live" and c.get("history"))
        rules.undo(c)
        msg="Последний результат отменён."
    elif op=="dq":
        require(c["phase"]=="live" and not c.get("paused"),"Сначала возобновите турнир.")
        choices=[button(f"exclude.{a}.{j}.{v}.{version}",f"{a+1}.{j+1} · {rules.names(c)[v]}")
                 for a,j,p in b.arena.matches(c) for v in p]
        return "Кому назначить техническое поражение?",choices
    elif op in ("exclude","disqualify"):
        check_version()
        require(c["phase"]=="live" and not c.get("paused") and len(rest)==4)
        a,j=map(int,rest[:2])
        loser=rest[2]
        pair=next((p for x,y,p in b.arena.matches(c) if (x,y)==(a,j)),None)
        require(pair and loser in pair)
        if op=="exclude":
            return "Назначить техническое поражение · "+rules.names(c)[loser]+"?",[button("disqualify."+".".join(rest),"Подтвердить")]
        b.arena.win(c,a,j,pair[1-pair.index(loser)],u,technical=True)
        c.setdefault("dq",{})[f"{a}.{j}"]=loser
        msg="Техническое поражение записано."
    else:
        require(op in ("result","pair","confirm","win","cancel","abort"))
        require(not c.get("paused") or op in ("cancel","abort"),"Сначала возобновите турнир.")
        if op=="win" or op=="abort" or (op=="confirm" and c.get("bestOf",1)>1):
            check_version()
        if op=="abort":
            args=args[:-1]
        msg,opts=b.arena.action(c,args,u,name,True,now)
        if op in ("confirm","cancel") or (op=="pair" and c.get("bestOf",1)>1):
            opts=[v.replace("|","."+version+"|",1) for v in opts]
        if op not in ("win","abort"):
            return msg,opts
    terminal(b,c,now)
    changed(b,c,u,op)
    return msg,[]


async def service(b,g,*,match_only=False):
    """Recover managed work even if announcements or the Pro module are disabled."""
    s=b.s
    c=s.get("cup")
    if not c and not s.get("cup_awards"):
        return
    async with lock:
        c=s.get("cup")
        now=int(time.time())
        enabled=b.running04("cups")
        if c and c["phase"] in ACTIVE and not c.get("managed"):
            c.update(managed=True,host=str(g.owner_id),mode="personal",cleanup=5,ready=[])
            changed(b,c,g.owner_id,"Подключено управление комнатами")
        if not match_only:
            await rooms.award(g,b.db)
        if c and c.get("managed") and c.get("retry",0)<=now:
            try:
                if c["phase"] in ACTIVE and not enabled and "cups" not in s.get("module_pending",[]):
                    # A temporary plan change must not destroy a bracket.
                    raise ValueError("Турнир сохранён. Подключите модуль или подтвердите отмену турнира в панели.")
                if c["phase"]=="open" and enabled and now>=c["start"]:
                    preflight(b,g)
                    c["registration8"]=c.get("mid",0)
                    b.arena.start(c,{u for u in b.db.online if g.get_member(int(u))})
                    if c["phase"]=="preparing":
                        c["step"]="Подготовка комнат"
                    terminal(b,c,now)
                    changed(b,c,"bot","Жеребьёвка")
                if c["phase"] in ("preparing","live") and enabled:
                    if not c.get("resources"):
                        rooms.note(b.db,c,"Создание комнат")
                    await rooms.reconcile(b,g,c)
                    c["step"]="Комнаты готовы"
                    if c["phase"]=="preparing":
                        c["phase"]="live"
                        changed(b,c,"bot","Комнаты проверены")
                elif match_only and c.get("resources") and c["phase"]=="done" and enabled:
                    # The final match has no next room. Remove its voice
                    # channel immediately, while normal cleanup keeps the
                    # information and judge channels for the configured delay.
                    await rooms.reconcile(b,g,c)
                if not match_only and c["phase"]=="done" and not c.get("cleaned") and not c.get("announced"):
                    cid=c.get("resources",{}).get("info")
                    info=g.get_channel(cid) if cid else None
                    if info and now<c["cleanup_at"]:
                        try:
                            winners=" ".join(f"<@{uid}>" for uid in rules.champions(c))
                            await deliver(b.db,c,info,"final",f"🏆 Победа — {winners}! "
                                            f"Каналы закроются <t:{c['cleanup_at']}:R>.",
                                            allowed_mentions=d.AllowedMentions.none())
                        except (d.HTTPException,ValueError,OSError):
                            logging.warning("Не удалось объявить финал %s",c["id"])
                    c["announced"]=True
                if not match_only and c["phase"] not in ACTIVE and not c.get("cleaned") and now>=c.get("cleanup_at",0):
                    await rooms.cleanup(g,b.db,c)
                c.pop("fault",None)
                c.pop("retry",None)
            except (d.HTTPException,ValueError,OSError) as exc:
                if isinstance(exc,ValueError):
                    logging.info("Проверка турнира %s: %s",g.id,exc)
                else:
                    logging.exception("Турнир %s на сервере %s",c["id"],g.id)
                c["fault"]=str(exc) if isinstance(exc,ValueError) else "Проверьте права бота на роли и каналы. Повтор через 30 секунд."
                c["retry"]=now+30
            b.db.save()
    if c and c.get("managed") and (enabled or (c.get("mid") and c["phase"] not in ACTIVE)):
        if c.get("post_retry",0)<=now:
            try:
                await b.arena.sync(g,b.db,b.buttons)
                if c.pop("post_error",None):
                    c.pop("post_retry",None)
                    b.db.save()
            except (d.HTTPException,OSError,ValueError) as exc:
                c["post_error"]=str(exc) if isinstance(exc,ValueError) else "Публикация прервана. Проверка через 30 секунд."
                c["post_retry"]=now+30
                b.db.save()
                logging.warning("Публикация сетки %s: %s",c["id"],exc)


def public_cup(c):
    if not c:
        return None
    return dict(id=c["id"],name=c["name"],status=PHASES[c["phase"]],phase=c["phase"],
                start=c["start"],players=c["players"],info=c["info"],rounds=c["rounds"],
                teamSize=c.get("teamSize",1),bestOf=c.get("bestOf",1),judges=c.get("judges",[]),
                labels=rules.names(c),teams=c.get("teams",{}),scores=c.get("scores",{}),
                checkin=c.get("checkin",False),reserve=c.get("reserve",0),capacity=rules.capacity(c),
                substitutes=c.get("substitutes",[]),reserves=c.get("reserves",[]),
                order=c.get("order",list(c["players"])),rewards=c.get("rewards",{}),
                champions=rules.champions(c),uncertain=c.get("uncertain"),
                ready=c.get("ready",[]),mode=c.get("mode","personal"),
                roomPolicy=c.get("room_policy","legacy"),size=c["size"],
                paused=bool(c.get("paused")),host=c.get("host"),history=c.get("history",[]),
                dq=c.get("dq",{}),cleanup=c.get("cleanup",5),cleanupAt=c.get("cleanup_at"),
                cleaned=c.get("cleaned",False),absent=c.get("absent",[]),
                resources={k:str(v) for k,v in c.get("resources",{}).items()},
                step=c.get("step",""),fault=c.get("fault") or c.get("post_error",""),managed=bool(c.get("managed")),
                bronzeEnabled=c.get("bronzeEnabled",False),bronzePair=rules.bronze_pair(c),
                bronzeWinner=c.get("bronzeWinner"),captainTeams=c.get("captainTeams",False),
                draftTeams=c.get("draftTeams",{}),spectatorKey=c.get("spectatorKey"),
                actions=c.get("actions",[])[-10:])


def view(b,g,uid):
    s=b.s
    c=s.get("cup")
    try:
        preflight(b,g)
        problem=""
    except ValueError as exc:
        problem=str(exc)
    wins=rules.standings(s)
    uncertain=next((x.get("creating10") for x in (s,c or {})
                    if x.get("creating10")),None)
    return dict(creating=uncertain,gid=str(g.id),selfId=str(uid),problem=problem,enabled=b.running04("cups"),
                revision=c.get("revision",0) if c else 0,current=public_cup(c),
                history=[public_cup(t) for t in reversed(s.get("cups",[])[-40:])],
                members={str(m.id):m.display_name for m in g.members if not m.bot},
                winners=sorted(wins.values(),key=lambda x:-x["wins"])[:20],
                tiers={str(threshold):[title,color] for _,threshold,title,color in rules.tier_config(s)},
                tierThresholds={str(key):threshold for key,threshold,_,_ in rules.tier_config(s)},
                tierRevision=s.get("cup_tier_revision",0),
                title=rooms.TITLE,titleId=str(s.get("cup_title_id","")),
                pending=list(s.get("cup_awards",{})),awardError=s.get("cup_award_error",""))


async def web_action(b,g,uid,data):
    # The outer API checks the active web session, selected guild and management rights.
    from bunker_roles import admin
    if not admin(b,g,uid) or b.s.get("guild")!=g.id:
        raise web.HTTPForbidden()
    op=data.get("op","view")
    if op=="view":
        return view(b,g,uid)
    if lock.locked() or b.busy or b.lock.locked() or b.s.get("rebuild") or g.unavailable:
        raise web.HTTPConflict(text="Бот обновляет сервер. Повторите через несколько секунд.")
    created = False
    async with lock:
        c=b.s.get("cup")
        if data.get("id")!=(c or {}).get("id") or data.get("revision")!=(c or {}).get("revision",0):
            raise web.HTTPConflict(text="Сетка изменилась. Обновите турнир перед действием.")
        v=data.get("value",{})
        try:
            require(isinstance(v,dict) and isinstance(op,str),"Некорректное действие.")
            require(b.running04("cups") or op in ("repair","abort","spectator"),"Подключите модуль «Турниры».")
            if op=="tiers":
                require(data.get("tierRevision")==b.s.get("cup_tier_revision",0),"Пороги изменились. Обновите страницу.")
                rules.set_thresholds(b.s,v)
                b.db.save()
            elif op=="spectator":
                target=next((x for x in [c,*b.s.get("cups",[])] if x and x["id"]==v.get("cup")),None)
                require(target and type(v.get("enabled")) is bool,"Турнир не найден.")
                if v["enabled"]:
                    target.setdefault("spectatorKey",secrets.token_urlsafe(24))
                else:
                    target.pop("spectatorKey",None)
                if target is c:
                    changed(b,c,uid,"Изменена публичность сетки")
                else:
                    b.db.save()
            elif op=="create":
                require(type(v.get("start")) is int and time.time()+30<=v["start"]<=time.time()+366*86400,
                        "Выберите старт через минуту или позже, в пределах года.")
                require(isinstance(v.get("name"),str) and isinstance(v.get("info"),str),"Заполните название и правила.")
                when=datetime.fromtimestamp(v["start"],MSK).strftime("%d.%m.%Y %H:%M")
                create(b,g,uid,[v["name"].strip(),when,str(v.get("size")),str(v.get("delay",30)),v["info"].strip()],v)
                created = True
            else:
                require(c and c.get("managed"),"Обновите страницу после запуска бота.")
                if op=="settings":
                    require(c["phase"] in ACTIVE)
                    options(c,v,g)
                    changed(b,c,uid,"Изменены параметры")
                else:
                    require(op in ("win","disqualify","revert","pause","resume","abort","repair","retry_post"))
                    extra=[]
                    if op in ("win","disqualify"):
                        require(all(type(v.get(k)) is int and 0<=v[k]<16 for k in ("round","slot")))
                        extra=[str(v["round"]),str(v["slot"]),str(v.get("player"))]
                    if op in ("win","disqualify","revert","retry_post"):
                        extra.append(str(c["revision"]))
                    if op=="abort":
                        extra.extend([c["phase"],str(c["revision"])])
                    operate(b,g,c,uid,"", [c["id"],op,*extra],True)
        except ValueError as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc
    if created or op in ("win", "disqualify", "revert"):
        # The cup is already committed. Service publishes its public
        # registration card and reconciles the current match room. It keeps
        # the saved state if Discord is offline.
        await service(b,g,match_only=not created)
    return view(b,g,uid)
