"""Discord authorization code flow. Access tokens live only during the callback."""
import os, secrets, time, math
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode
import aiohttp
import bunker_access as access
from aiohttp import web

def client_id():
    return os.getenv("DISCORD_CLIENT_ID","1583829982092726294").strip()

BASE="https://discord.com/api/v10"
STATE="__Host-bunker-state"
accounts={}
pending={}
started=time.monotonic()


def cleanup(sessions):
    for k in list(accounts):
        if k not in sessions:
            accounts.pop(k,None)
    for k,expiry in list(pending.items()):
        if expiry<=time.monotonic():
            pending.pop(k,None)


async def identify(code,redirect):
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12),raise_for_status=True) as http:
        async with http.post(BASE+"/oauth2/token",data=dict(client_id=client_id(),
                client_secret=os.environ["DISCORD_CLIENT_SECRET"],grant_type="authorization_code",
                code=code,redirect_uri=redirect)) as r:
            token=(await r.json())["access_token"]
        auth={"Authorization":"Bearer "+token}
        async with http.get(BASE+"/users/@me",headers=auth) as r:
            user=await r.json()
        async with http.get(BASE+"/users/@me/guilds?limit=200",headers=auth) as r:
            guilds=await r.json()
        return int(user["id"]),dict(name=user.get("global_name") or user["username"],
            avatar=user.get("avatar"),images={g["id"]:[g.get("icon"),g.get("banner")] for g in guilds},
            guilds=[(int(g["id"]),g["name"],bool(int(g["permissions"]) & 40 or g["owner"])) for g in guilds])


def mount(app,domain,sessions,cookie,headers):
    from portal import origin
    redirect=origin(domain)+"/oauth/callback"
    secure=redirect.startswith("https://")
    STATE="__Host-bunker-state" if secure else "bunker-pc-state"
    async def begin(request):
        cleanup(sessions)
        if not os.getenv("DISCORD_CLIENT_SECRET"):
            raise web.HTTPFound("/panel?error=setup")
        if len(pending)>=2000:
            raise web.HTTPTooManyRequests()
        state=secrets.token_urlsafe(32)
        pending[state]=time.monotonic()+300
        params=urlencode(dict(client_id=client_id(),redirect_uri=redirect,scope="identify guilds",
                              response_type="code",state=state))
        resp=web.HTTPFound("https://discord.com/oauth2/authorize?"+params,headers=headers)
        resp.set_cookie(STATE,state,secure=secure,httponly=True,max_age=300,samesite="Lax")
        raise resp

    async def callback(request):
        state=request.query.get("state","")
        if not state or state!=request.cookies.get(STATE) or pending.pop(state,0)<=time.monotonic():
            raise web.HTTPFound("/panel?error=state",headers=headers)
        try:
            uid,account=await identify(request.query["code"],redirect)
        except (aiohttp.ClientError,TimeoutError,KeyError,ValueError,TypeError):
            raise web.HTTPFound("/panel?error=discord",headers=headers)
        access.forget(request.cookies.get(cookie))
        sessions.pop(request.cookies.get(cookie),None)
        sid=secrets.token_urlsafe(32)
        sessions[sid]=(time.monotonic()+access.WEEK,None,uid)
        access.persist(sid,uid,account)
        accounts[sid]=account
        access.web_metric("oauth")
        resp=web.HTTPFound("/servers?welcome=1",headers=headers)
        resp.set_cookie(cookie,sid,secure=secure,httponly=True,max_age=access.WEEK,samesite="Lax")
        resp.set_cookie(STATE,"",secure=secure,httponly=True,max_age=0,samesite="Lax")
        raise resp
    app.router.add_get("/oauth/start",begin)
    app.router.add_get("/oauth/callback",callback)


def directory(host,account,uid):
    from bunker_studio import grants
    from bunker_policy import manager, superuser
    from bunker_roles import manages
    result=[]
    guilds=list(account["guilds"])
    if superuser(uid):
        known={int(n) for n,_,_ in guilds}
        guilds.extend((g.id,g.name,True) for g in host.guilds if g.id not in known and g.id in host.apps)
    for gid,name,manage in guilds:
        g=host.get_guild(gid)
        item=access.grant(gid)
        if g or manage:
            icon,banner=account.get("images",{}).get(str(gid),[None,None])
            profile=access.clan_profile_get(str(gid))
            result.append(dict(id=str(gid),name=name,owner=bool(g and g.owner_id==uid),technical=bool(g and g.owner_id!=uid and manages(host,g,uid)),
                team=bool(g and gid in host.apps and grants(host.apps[gid],g,uid)),manage=manage,installed=bool(g),ready=gid in host.apps and access.allowed(gid),
                icon=icon,banner=banner,count=g.member_count if g else None,
                discord=bool(g and (manages(host,g,uid) or manager(g,uid))),
                top_public=bool(profile and profile.get("is_public")),status=item["status"],expires=item["expires"],
                plan=access.plan(gid)['name'],
                reason=item["reason"] if manage else "",
                install_url=access.installation_url(host,gid) if manage and item["status"]=="active" and not g else ""))
    out=dict(name=account["name"],guilds=result)
    if access.dev()==str(uid):
        latency=host.latency
        out["developer"]=dict(servers=len(host.guilds),loaded=len(host.apps),
              uptime=int((time.monotonic()-started)/60),
              latency=round(latency*1000) if math.isfinite(latency) else None)
    return out


def personal(b,g,uid):
    s=b.s
    key=str(uid)
    p=s.get('users',{}).get(key,{})
    member=g.get_member(uid)
    now=int(time.time())
    recent=sorted(p.get('days',{}).items())[-14:]
    events=sorted((r for r in s.get('events',{}).values() if not r.get('closed') and not r.get('cancel') and r.get('end',0)>=now and key in {str(u) for u in r.get('invited',[])}),key=lambda r:r.get('start',0))[:12]
    cases=[dict(kind=z.get('type'),status=z.get('signal',''),closed=bool(z.get('closed')),days=z.get('days')) for z in s.get('cases',{}).values() if str(z.get('u'))==key and z.get('type') in ('apply','leave')][-20:]
    applications=[dict(name=r['name'],status=r['status'],updated=r['updated']) for r in access.db().execute('SELECT c.name,a.status,a.updated FROM clan_applications a JOIN clan_profiles c ON a.clan_gid=c.gid WHERE a.applicant_uid=? ORDER BY a.updated DESC LIMIT 20',(key,))]
    return dict(progress=b.plus.progress(p) if hasattr(b,'plus') else {},guild=g.name,stats={k:p.get(k,0) for k in ('xp','bp','scrap','events','raids','sec','contracts')},
        name=getattr(member,'display_name',''),roles=[r.name for r in getattr(member,'roles',[]) if r.id!=g.id],leave=p.get('leave',0),plan=access.plan(g.id)['name'],
        days=[[date,row.get('msg',0),row.get('voice',0)] for date,row in recent],
        upcoming=[dict(name=r.get('reason') or r.get('type','Сбор'),start=r.get('start',0)) for r in events],cases=cases,applications=applications,
        prefs=[[k,label,b.wizard.enabled(s,uid,k)] for k,label in b.wizard.prefs.items()])


def overview(b,g):
    s=b.s
    now=datetime.now(timezone(timedelta(hours=3))).date()
    dates=[str(now-timedelta(days=i)) for i in reversed(range(30))]
    totals={d:[0,0] for d in dates}
    for p in s.get("users",{}).values():
        for d,row in p.get("days",{}).items():
            if d in totals:
                totals[d][0]+=row.get("msg",0)
                totals[d][1]+=row.get("voice",0)
    members=[m for m in getattr(g,"members",[]) if not m.bot]
    upcoming = sorted((r["next"],r["name"]) for r in s.get("calendar",[]) if r["next"]>=time.time())[:4]
    import sqlite3
    try:
        log=list(b.journal.sql.execute("SELECT ts,action FROM ops8 WHERE gid=? ORDER BY id DESC LIMIT 5",(g.id,)))
    except (AttributeError,sqlite3.Error):
        log=[]
    from bunker_center import dashboard
    from bunker_diagnostics import runtime
    return dict(runtime=runtime(b,g),center=dashboard(b,g,members),upcoming=upcoming,log=[list(r) for r in log],
        trial=sum(b.access8.trial(s,m) for m in members) if hasattr(getattr(b,"access8",None),"trial") else None,applications=sum(z.get("type")=="apply" and not z.get("closed") for z in s.get("cases",{}).values()),
        tickets=sum(z.get("state",7)<5 for z in s.get("support_cases",{}).values()),
        voice=sum(bool(m.voice and m.voice.channel) for m in members),
        roster=[[str(m.id),m.display_name,s.get("users",{}).get(str(m.id),{}).get("bp",0)] for m in members],
        days=[[d,*totals[d]] for d in dates])
