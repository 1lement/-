"""Owner-only API. Public account endpoints must not use this payload."""
from collections import Counter
import re,time,secrets
from aiohttp import web
from bunker_config import require,number,string,commit

def moment(value):
    return number(value,int(time.time())+30,int(time.time())+366*86400)

def view(b,g):
    s=b.s
    config=b.plus.config(s)
    groups=s.get("object_access",{})
    try:
        objects=[dict(id=k,name=row[0],**groups.get(k,dict(users=[],until=0,base=""))) for k,row in b.vault.load(s,g.id).items()]
    except ValueError:
        objects=[]
    applications=[]
    staff=Counter()
    for k,z in s["cases"].items():
        if z["type"]!="apply":
            continue
        if z.get("reviewer"):
            staff[b.nick(g,z["reviewer"])]+=1
        applications.append(dict(id=k,name=b.nick(g,z["u"]),summary=z.get("summary",""),signal=z["signal"],
            closed=z["closed"],poll=list(z.get("poll",{}).values()),interview=z.get("interview"),trial=z.get("trial_until"),
            finished=z.get("finished"),reviewer=b.nick(g,z["reviewer"]) if z.get("reviewer") else ""))
    events=[]
    for k,e in sorted(s["events"].items(),key=lambda item:item[1]["start"],reverse=True)[:60]:
        start=e["start"]
        credited=b.events76.credited(e)
        events.append(dict(id=k,kind=e["type"],name=e.get("reason",""),start=start,end=e["end"],closed=e["closed"],
            cancel=e["cancel"],must=e["must"],invited=len(e["invited"]),attended=len(credited),
            people=[dict(name=b.nick(g,u),uid=u,vote=b.events76.label(e,e["votes"].get(u,4)),reason=e.get("reasons",{}).get(u,""),
                response=e.get("reactions",{}).get(u,0)-(e.get("posted") or start) if u in e.get("reactions",{}) else None,
                late=max(0,e["arrival"][u]-start) if u in e.get("arrival",{}) else None,
                seconds=e.get("seconds",{}).get(u,0),team=e.get("teams",{}).get(u,""),credited=u in credited)
                for u in e["invited"]]))
    return dict(rev=s.get("rev8",0),safeRev=s.get("safe_rev",0),objects=objects,config=config,defaults=b.plus.DEFAULT,
        calendar=s.get("calendar",[]),calendar_problem=b.plus.calendar_problem(b,g),
        kinds=[k for k in s["rate"] if k!="Антирейд"],
        events=sorted(events,key=lambda e:e["start"],reverse=True)[:60],staff=dict(staff),
        applications=[a for a in reversed(applications) if not a["closed"]],
        application_archive=sorted((a for a in applications if a["closed"]),key=lambda a:a["finished"] or 0,reverse=True),
        monitor=s.get("monitor",{}),seasons=[dict(name=k,count=len(v),top=[(b.nick(g,u),n) for u,n in v[:5]]) for k,v in list(s["archive"].items())[-12:] if isinstance(v,list) and all(isinstance(t,list) and len(t)==2 and str(t[0]).isdecimal() for t in v[:5])],
        memberList=[[str(m.id),m.display_name] for m in g.members if not m.bot])

def member(b,g,key):
    require(isinstance(key,str) and key.isdecimal() and len(key)<=20)
    m=g.get_member(int(key))
    require(m and not m.bot,"Участник недоступен.")
    return m

def details(b,g,key):
    m=member(b,g,key)
    s=b.s
    p=s["users"].get(key,{})
    history=b.mod74.history(s,key)
    return dict(progress=b.plus.progress(p) if hasattr(getattr(b,"plus",None),"progress") else {},
        recent=[[day,p["days"][day].get("msg",0),p["days"][day].get("voice",0)] for day in sorted(p.get("days",{}))[-14:]],
        leave=p.get("leave"),name=m.display_name,roles=[r.name for r in m.roles if not r.is_default()],
        avatar=str(m.display_avatar.url),joined=int(m.joined_at.timestamp()) if m.joined_at else None,
        note=s.get("notes4",{}).get(key,""),steam=s.get("verified9",{}).get(key) or p.get("steam9",{}).get("id"),
        cases=[str(v["kind"]) for _,v in history if v.get("active")],
        stats={k:p.get(k,0) for k in ("xp","bp","scrap","events","miss","last")},log=p.get("log",[])[:25],
        jobs=b.jobs,changes=s.get("member_changes",{}).get(key,[])[:15])

def validate_plus(b,v):
    s=b.s
    patch={}
    base=b.plus.DEFAULT
    require(v.keys()==base.keys())
    for k in ("minimum","blockvac","reset","gif"):
        require(type(v[k]) is bool)
    for k,lo,hi in [("cooldown",0,720),("trial",0,90),("alarm",30,3600),("repeat",0,45),("bonus",0,300),("wipe",0,4102444800)]:
        number(v[k],lo,hi)
    for k in ("specialty","question","title"):
        v[k]=string(v[k],40)
    for k in ("rules","welcome","farewell","servers"):
        require(isinstance(v[k],str) and len(v[k])<=900)
    require(re.fullmatch(r"#[a-fA-F0-9]{6}",str(v["color"])))
    ids=v["servers"].split()
    require(len(ids)<=4 and all(re.fullmatch("[0-9]{1,14}",n) for n in ids),"До четырёх числовых ID BattleMetrics через пробел.")
    if v['wipe']!=b.plus.config(s)['wipe']:
        from bunker_center import history,enabled
        require(enabled(b),'WIPE CENTER отключён.')
        require(not s.get('plan08'),'Завершите план в WIPE CENTER перед сменой даты.')
        require(not any(h['wipe']==v['wipe'] for h in history(s)),'Эта дата уже в архиве.')
    patch["plus"]=v
    if b.plus.config(s)["servers"]!=v["servers"]:
        patch.update(monitor={},monitor_due=0)
    return patch

async def handle(b,g,uid,d):
    op=d.get("op","view")
    s=b.s
    if op=="view":
        return view(b,g)
    if op=="person":
        return details(b,g,d.get("key"))
    if d.get("rev")!=s.get("rev8",0) or b.busy or b.lock.locked() or b.answers76.cases.locked() or "rebuild" in s:
        raise web.HTTPConflict()
    require(s.get("guild")==g.id,"Сначала завершите /setup.")
    v=d.get("value",{})
    require(isinstance(v,dict))
    patch={}
    if op=="config":
        patch=validate_plus(b,v)
    elif op=="calendar":
        require(s.get("ready"),"Завершите настройку сервера в разделе «Модули».")
        problem=b.plus.calendar_problem(b,g,v.get("room") if isinstance(v.get("room"),str) else None)
        require(not problem,problem)
        require(v.get("kind") in s["rate"] and v["kind"]!="Антирейд")
        require(v.get("repeat") in (0,1,7) and type(v.get("must")) is bool and v.get("room") in ("База","Рейд"))
        entries=[r for r in s.get("calendar",[]) if r["repeat"] or r["next"]>time.time()]
        require(len(entries)<25,"Максимум 25 записей.")
        entries.append(dict(id=secrets.token_hex(5),name=string(v.get("name"),64),next=moment(v.get("next")),repeat=v["repeat"],
            must=v["must"],duration=number(v.get("duration"),1,720),size=number(v.get("size"),1,500),room=v["room"],kind=v["kind"],actor=str(uid)))
        patch["calendar"]=entries
    elif op=="stop":
        patch["calendar"]=[r for r in s.get("calendar",[]) if r["id"]!=v.get("key")]
    elif op=="team":
        key=string(v.get("key"),30)
        event=s["events"].get(key)
        require(event and not event["closed"] and v.get("user") in event["invited"])
        team=string(v.get("team"),40)
        patch["events"]={**s["events"],key:dict(event,teams={**event.get("teams",{}),v["user"]:team})}
    elif op=="interview":
        key=string(v.get("key"),30)
        z=s["cases"].get(key)
        require(z and z["type"]=="apply" and not z["closed"] and not z.get("voice"))
        when=moment(v.get("when"))
        patch["cases"]={**s["cases"],key:dict(z,interview=when,signal="Назначено собеседование")}
    elif op=="object":
        key=string(v.get("key"),30)
        require(d.get("safeRev")==s.get("safe_rev",0) and key in b.vault.load(s,g.id),"Запись изменилась. Обновите страницу.")
        groups=s.get("object_access",{}).copy()
        if v.get("clear") is True:
            groups.pop(key,None)
        else:
            require(isinstance(v.get("users"),list) and len(v["users"])<=100)
            for x in v["users"]:
                require(b.vault.allowed(s,member(b,g,x)),"Участнику нужен общий доступ к сейфу.")
            groups[key]=dict(users=v["users"],until=moment(v["until"]) if v.get("until") else 0,base=string(v.get("base"),40))
        patch.update(object_access=groups,safe_rev=s.get("safe_rev",0)+1)
    elif op in ("note","role"):
        key=v.get("key")
        m=member(b,g,key)
        if op=="note":
            note=v.get("note")
            require(isinstance(note,str) and len(note)<=500)
            patch["notes4"]={**s.get("notes4",{}),key:note}
        else:
            job=string(v.get("job"),60)
            require(job in b.jobs and type(v.get("add")) is bool and b.access8.level(s,m)==1)
            role=g.get_role(s["roles"].get(job,0))
            require(role and role.is_assignable() and not role.permissions.value,"Проверьте права роли.")
            require(not (set(b.jobs)&set(k for k,r in s["roles"].items() if r==role.id and k!=job)) and sum(r==role.id for r in s["roles"].values())==1)
            try:
                await (m.add_roles if v["add"] else m.remove_roles)(role,reason="BUNKER • владелец сервера")
            except b.d.HTTPException:
                raise web.HTTPBadRequest(text="Discord не разрешил изменение роли.")
            changes=s.get("member_changes",{}).copy()
            changes[key]=[time.strftime("%d.%m.%Y ")+("+" if v["add"] else "−")+job,*changes.get(key,[])][:50]
            patch["member_changes"]=changes
    else:
        raise web.HTTPBadRequest()
    commit(b,g,uid,patch,op)
    if op=="calendar" and v["next"]-time.time()<=120:
        # A near-term event cannot wait for the next one-minute supervision pass.
        b.roster(g)
        b.plus.schedule(b,int(time.time()),g)
    result=view(b,g)
    if op=="interview":
        c=g.get_channel(z["c"])
        if c and not c.permissions_for(g.default_role).view_channel:
            try:
                await c.send(f"Собеседование назначено на <t:{when}:F>. Голосовая комната откроется в назначенное время.")
            except b.d.HTTPException:
                result["warning"]="Время сохранено. Уведомите кандидата вручную."
    return result
