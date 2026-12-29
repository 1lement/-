"""Guild state lives in the existing store. RSVPs remain in the access DB."""
import re
import time
from aiohttp import web
from bunker_access import check, field
from bunker_roles import admin

YEAR = 365 * 86400
FIELDS = dict(server=100, description=500, lineup=500, duties=700, plan=900,
              farm=500, priority=300, tasks=1200)


def enabled(b):
    from bunker_installation import active
    return active(b.s,'wipe_center') and b.access8.enabled(b.s,'wipe_center')


def history(s):
    return [h for h in s.get('history08', []) if h['finished'] >= time.time()-YEAR]


def save(b, **changes):
    s = b.s
    check(not getattr(b, 'busy', False) and not s.get('rebuild') and
          not (getattr(b,'lock',None) and b.lock.locked()), 'Сервер занят. Повторите позже.')
    changes['rev8'] = s.get('rev8', 0)+1
    old = s.copy()
    try:
        s.update(changes)
        b.db.save()
    except Exception:
        s.clear()
        s.update(old)
        raise


def objectives(b,guild,items):
    check(isinstance(items,list) and len(items)<=30,'До 30 задач в плане.')
    result=[]
    for item in items:
        check(isinstance(item,dict))
        title=field(item,'title',120)
        owner=field(item,'owner',20)
        check(title,'Введите название задачи.')
        member=guild.get_member(int(owner)) if re.fullmatch('[0-9]{1,20}',owner) else None
        check(not owner or (member and not member.bot and b.access8.level(b.s,member)),'Выберите участника этого клана.')
        target=item.get('target')
        done=item.get('done')
        due=item.get('due',0)
        check(type(target) is int and type(done) is int and 0<=done<=target<=10**9 and target>0,'Проверьте цель и выполненное количество.')
        check(type(due) is int and 0<=due<=4102444800,'Проверьте срок задачи.')
        result.append(dict(title=title,owner=owner,name=member.display_name if member else '',
                           target=target,done=done,due=due))
    return result


def change(b, guild, uid, data, wipe, rows):
    s = b.s
    if not admin(b, guild, uid):
        raise web.HTTPForbidden()
    check(data.get('wipe') == wipe and data.get('revision') == s.get('revision08',0),
          'План изменился. Откройте WIPE CENTER заново.')
    op = data['op']
    archive = history(s)
    current = s.get('plan08', {})
    rev = s.get('revision08',0)+1
    if op == 'finish':
        check(wipe and data.get('confirm') is True, 'Подтвердите завершение вайпа.')
        snapshot = dict(wipe=wipe, finished=int(time.time()), plan=current,
                        counts={k:sum(r['status']==k for r in rows) for k in ('yes','maybe','no')})
        save(b, history08=[snapshot]+archive, plan08={}, revision08=rev,
             plus={**s.get('plus',{}),'wipe':0})
        return
    date = data.get('date',wipe)
    check(type(date) is int and date and (date==wipe or time.time()<date<=4102444800),
          'Выберите будущую дату.')
    check(not wipe or date==wipe,'Завершите текущий вайп перед созданием следующего.')
    check(not any(h['wipe']==date for h in archive),'Эта дата уже в архиве.')
    if op=='copy':
        check(archive and not wipe,'Нет завершённого вайпа для копирования.')
        plan = dict(archive[0]['plan'],progress=0,lineup='',duties='')
        plan['objectives']=[dict(o,owner='',name='',done=0,due=0) for o in plan.get('objectives',[])]
    else:
        plan = {key:field(data,key,limit) if key in data else current.get(key,'') for key,limit in FIELDS.items()}
        progress = data.get('progress',current.get('progress',0))
        check(type(progress) is int and 0<=progress<=100,'Прогресс от 0 до 100.')
        plan['progress'] = progress
        items=objectives(b,guild,data['objectives']) if 'objectives' in data else current.get('objectives',[])
        plan['objectives']=items
        if items:
            plan['progress']=int(sum(o['done']/o['target'] for o in items)*100/len(items))
        check(plan['server'],'Укажите название игрового сервера.')
    save(b, plan08=plan, revision08=rev,history08=archive,plus={**s.get('plus',{}),'wipe':date})


def card(b,g,actor,data,c):
    s=b.s
    key=field(data,'member',20) or str(actor)
    check(re.fullmatch('[0-9]{1,20}',key) and str(int(key))==key)
    member=g.get_member(int(key))
    staff=admin(b,g,actor)
    if not member or member.bot or not b.access8.level(s,member):
        raise web.HTTPForbidden()
    if str(actor)!=key and not staff:
        raise web.HTTPForbidden()
    if data['op']=='steam08':
        if str(actor)!=key:
            raise web.HTTPForbidden()
        steam=field(data,'steam',17)
        check(not steam or re.fullmatch('7656119[0-9]{10}',steam),'Введите SteamID64 или очистите поле.')
        save(b,manual08={**s.get('manual08',{}),key:steam})
    p=s.get('users',{}).get(key,{})
    verified=s.get('verified9',{}).get(key)
    joined=getattr(member,'joined_at',None)
    events=[e for e in s.get('events',{}).values() if e.get('closed') and not e.get('cancel') and key in map(str,e.get('invited',[]))]
    visited=[e for e in events if key in b.events76.credited(e)]
    cups=s.get('cups',[])+([s['cup']] if s.get('cup') else [])
    dates={h['wipe'] for h in history(s)}
    dates.add(s.get('plus',{}).get('wipe',0))
    responses=[r for r in c.execute("SELECT wipe,role FROM wipe_ready WHERE gid=? AND uid=? AND status='yes' ORDER BY wipe DESC",(str(g.id),key)) if r['wipe'] in dates]
    out=dict(id=key,name=member.display_name,self=str(actor)==key,
             steam=verified or s.get('manual08',{}).get(key) or (p.get('steam9') or {}).get('id',''),
             verified=bool(verified),joined=int(joined.timestamp()) if joined else None,
             roles=[r.name for r in getattr(member,'roles',[]) if not r.is_default()],
             status=str(member.status) if presences(b) else None,
             jobs=[job for job in getattr(b,'jobs',[]) if s.get('roles',{}).get(job) in {r.id for r in getattr(member,'roles',[])}],
             professions=list(dict.fromkeys(r['role'] for r in responses)),wipes=len(responses),
             events=len(events),attended=len(visited),alarms=sum(e['type']=='Антирейд' for e in visited),
             cups=sum(key in x.get('players',[]) for x in cups),
             messages=sum(v.get('msg',0) for v in p.get('days',{}).values()),
             minutes=sum(v.get('voice',0) for v in p.get('days',{}).values())//60)
    if staff:
        out['internal']=dict(note=s.get('notes4',{}).get(key,''),
            discipline=[{k:z.get(k) for k in ('kind','at','reason','active','end')}
                        for z in s.get('discipline',{}).values() if str(z.get('uid'))==key])
    return out


def presences(b):
    return getattr(getattr(getattr(b,'bot',None),'intents',None),'presences',False)


def dashboard(b,g,members):
    import bunker_installation as install
    import bunker_access as access
    import bunker_network as network
    import sqlite3
    s=b.s
    wipe=s.get('plus',{}).get('wipe',0) if enabled(b) else 0
    clan={}
    ready=None
    try:
        clan=access.clan_profile_get(g.id) or {}
        c=network.db()
        if wipe:
            ids={str(m.id) for m in members if b.access8.level(s,m)}
            ready=sum(r[0] in ids for r in c.execute("SELECT uid FROM wipe_ready WHERE gid=? AND wipe=? AND status='yes'",(str(g.id),wipe)))
        db=True
    except sqlite3.Error:
        db=False
    events=[e for e in s.get('events',{}).values() if not e.get('closed') and not e.get('cancel')]
    connected=getattr(getattr(b,'bot',None),'is_ready',lambda:None)()
    bindings={**{'Категория '+k:v for k,v in s.get('cats',{}).items()},
              **{'Канал '+k:v for k,v in s.get('channels',{}).items()},
              **{'Роль '+k:v for k,v in s.get('roles',{}).items()}}
    missing=[]
    for name,value in bindings.items():
        lookup=getattr(g,'get_role' if name.startswith('Роль ') else 'get_channel',None)
        if lookup and (not str(value).isdigit() or not lookup(int(value))):
            missing.append(name)
    modules=[label for k,(label,_) in install.SECTIONS.items() if s.get('ready') and install.active(s,k) and b.access8.enabled(s,k)]
    return dict(name=clan.get('name') or getattr(g,'name',''),logo=clan.get('logo_url') or str(getattr(g,'icon',None) or ''),modules=modules,
       online=sum(str(m.status)!='offline' for m in members) if presences(b) else None,
       rooms=len(getattr(g,'voice_channels',[])),active=len(events),
       alarms=sum(e.get('type')=='Антирейд' for e in events),cup=(s.get('cup') or {}).get('name'),
       wipe=wipe,ready=ready,bot=connected,db=db,bindings=len(bindings),missing=missing,
       disabled=sorted(set(s.get('installation_disabled',()))|{k for k,v in s.get('disabled8',{}).items() if v}))
