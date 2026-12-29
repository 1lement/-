"""Guild-local operations. Never expose the owner snapshot to delegates."""
import asyncio, time, logging, secrets, shutil
from pathlib import Path
from aiohttp import web
import bunker_access as access
from bunker_roles import admin, decision, WEB_SCOPES
from bunker_config import require, string, number, commit

SCOPES=WEB_SCOPES
MANAGE=('copies','rights','public','rules','history')
def grants(b,g,uid):
    m=g.get_member(uid)
    if not m or m.bot:
        return set()
    if admin(b,g,uid):
        return set(SCOPES+MANAGE)
    acl=b.s.get('acl57',{})
    ids=['u'+str(uid)]+['r'+str(r.id) for r in m.roles if r.id!=g.id]
    effective={k for i in ids for k in acl.get(i,[]) if k in SCOPES}
    for key in SCOPES:
        override=decision(b.s,m,"web."+key)
        if override is True:
            effective.add(key)
        elif override is False:
            effective.discard(key)
    return effective

def board():
    db=access.db()
    db.execute("CREATE TABLE IF NOT EXISTS ideas57(id INTEGER PRIMARY KEY, author TEXT, body TEXT, created INT, state TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS votes57(idea INTEGER, voter TEXT, PRIMARY KEY(idea,voter))")
    return db

def ideas(uid,d,developer):
    db=board()
    op=d.get('op')
    now=int(time.time())
    if op=='suggest':
        body=string(d.get('text'),600)
        require(not db.execute("SELECT 1 FROM ideas57 WHERE author=? AND created>?",(str(uid),now-300)).fetchone(),'Повторите через пять минут.')
        db.execute("INSERT INTO ideas57(author,body,created,state) VALUES(?,?,?,'pending')",(str(uid),body,now))
    if op=='vote':
        key=number(d.get('key'),1,2**53-1)
        require(db.execute("SELECT 1 FROM ideas57 WHERE id=? AND state IN ('open','plan')",(key,)).fetchone())
        if not db.execute("DELETE FROM votes57 WHERE idea=? AND voter=?",(key,str(uid))).rowcount:
            db.execute("INSERT INTO votes57 VALUES(?,?)",(key,str(uid)))
    if op=='review':
        if not developer:raise web.HTTPForbidden()
        state=d.get('state')
        require(state in ('open','plan','done','hidden'))
        db.execute("UPDATE ideas57 SET state=? WHERE id=?",(state,number(d.get('key'),1,2**53-1)))
    rows=db.execute("""SELECT i.id,body,state,count(v.voter) score,max(v.voter=?) voted FROM ideas57 i LEFT JOIN votes57 v ON i.id=v.idea
        WHERE state IN ('open','plan','done') OR (? AND state='pending') OR (author=? AND state='pending')
        GROUP BY i.id ORDER BY state='pending' DESC,i.id DESC LIMIT 100""",(str(uid),developer,str(uid)))
    return dict(items=[dict(r) for r in rows],developer=developer,logged=bool(uid))

def public(host,key):
    require(isinstance(key,str) and key.isdecimal() and len(key)<=20)
    g=host.get_guild(int(key))
    b=host.apps.get(int(key))
    page=b.s.get('public57',{}) if b else {}
    if not g or not page.get('enabled') or not access.allowed(g.id):
        raise web.HTTPNotFound()
    return dict(name=g.name,description=page['description'],recruit=page['recruit'],count=g.member_count)

backup_lock=asyncio.Lock()
async def ops(host,d):
    from core.preflight import snapshot
    root=Path('data/backups')
    if d.get('op')=='backup':
        if backup_lock.locked():raise web.HTTPConflict()
        require(not any(time.time()-x.stat().st_mtime<300 for x in root.glob('startup-*.zip')),'Свежая копия уже есть. Интервал — 5 минут.')
        need=sum(p.stat().st_size for p in Path('data').rglob('*.db') if 'backups' not in p.parts)
        require(shutil.disk_usage('.').free>need*3+10000000,'Недостаточно места.')
        async with backup_lock:
            await asyncio.to_thread(snapshot)
    return dict(copies=[[int(p.stat().st_mtime),p.stat().st_size] for p in sorted(root.glob('startup-*.zip'),reverse=True)[:3]],
        servers=[[g.name,g.id in host.apps,access.allowed(g.id),len(getattr(host.apps.get(g.id),'s',{}).get('rules57',[]))] for g in host.guilds])

def roster(g):
    return [[str(m.id),m.display_name] for m in g.members if not m.bot]

def mapdata(v):
    pts=v.get('points')
    require(isinstance(pts,list) and len(pts)<=100,'До 100 меток на карту.')
    points=[]
    for p in pts:
        require(isinstance(p,dict) and p.get('kind') in ('base','danger','meet','route','monument'))
        points.append(dict(kind=p['kind'],x=number(p.get('x'),0,10000),y=number(p.get('y'),0,10000),name=string(p.get('name'),80)))
    return dict(size=number(v.get('size'),1000,8000),seed=string(v.get('seed'),40),points=points)

def channel(g,key):
    import discord
    require(isinstance(key,str) and key.isdecimal() and len(key)<=20)
    c=g.get_channel(int(key))
    require(isinstance(c,discord.TextChannel) and c.permissions_for(g.me).send_messages and c.permissions_for(g.me).view_channel,'Проверьте канал и доступ бота.')
    return c

async def studio(b,g,uid,d):
    s=b.s
    rights=grants(b,g,uid)
    if not rights:raise web.HTTPForbidden()
    if 'automation' in access.plan(g.id)['disabled'] or 'automation' in s.get('installation_disabled',[]):rights.discard('rules')
    section=d.get('section','menu')
    if section=='menu':return dict(rights=sorted(rights),guild=g.name)
    if not isinstance(section,str) or section not in rights:raise web.HTTPForbidden()
    op=d.get('op','read')
    warning=''
    if section=='history' and op=='read':
        import bunker_service
        return await bunker_service.read_journal(b,g,d)
    if section=='copies' and op=='database':
        require(s.get('guild')==g.id and d.get('rev')==s.get('rev8',0) and not b.busy and not b.lock.locked() and not s.get('rebuild'),'Обновите страницу или дождитесь завершения операции.')
        require(time.time()-s.get('manual11',0)>=300,'Между копиями должно пройти 5 минут.')
        await b.health8.backup(b,g,None)
        s['manual11']=int(time.time())
        b.db.save()
        b.health8.log(b,g,uid,'Резервная копия','Проверена')
        return dict(ok=True)
    if op!='read':
        if d.get('rev')!=s.get('rev8',0) or b.busy or b.lock.locked() or b.answers76.cases.locked() or 'rebuild' in s:
            raise web.HTTPConflict()
        require(s.get('guild')==g.id,'Сначала завершите /setup.')
        v=d.get('value')
        require(isinstance(v,dict))
        require(op in ('save','delete','approve','deny','archive'))
        patch={}
        if section=='copies':
            import bunker_config
            from copy import deepcopy
            state=bunker_config.snapshot(b,g)
            groups=tuple(k for k in ('clan','voice','logmode','moderation','support','xp','rates','guard','rooms','greetings','questions','plus','squad') if k in state['config'])
            copies=s.get('copies57',[])
            current={k:deepcopy(state['config'][k]) for k in groups}
            if 'hours' in v:
                require(type(v['hours']) is int and v['hours'] in (6,12,24,48))
                patch.update(hours11=v['hours'],keep11=number(v.get('keep'),2,30))
            elif 'portable' in v:
                import bunker_service
                patch.update(bunker_service.portable_patch(b,g,state,v))
            elif v.get('restore'):
                group=v.get('group')
                require(group in groups)
                selected=next((x for x in copies if x['id']==v['restore']),None)
                require(selected and group in selected['config'] and state['version']==v.get('version'),'Снимок или настройки изменились.')
                patch.update(bunker_config.changes(b,g,dict(group=group,version=state['version'],value=selected['config'][group])))
            if 'hours' not in v:
                patch['copies57']=[dict(id=secrets.token_hex(6),ts=int(time.time()),config=current),*copies][:4]
        elif section=='rights':
            key=string(v.get('key'),21)
            require(key[1:].isdecimal() and key[0] in 'ur')
            entries=s.get('acl57',{}).copy()
            scopes=v.get('scopes')
            require(isinstance(scopes,list) and all(k in SCOPES for k in scopes))
            if scopes:
                ident=int(key[1:])
                require(ident!=g.id and (g.get_member(ident) if key[0]=='u' else g.get_role(ident)))
                entries[key]=sorted(set(scopes))
            else:entries.pop(key,None)
            require(len(entries)<=100)
            patch['acl57']=entries
        elif section=='map':
            if op=='archive':
                patch['maps57']=[s.get('map57',{}),*s.get('maps57',[])][:5]
                patch['map57']={}
            else:patch['map57']=mapdata(v)
        elif section=='public':
            patch['public57']=dict(description=string(v.get('description'),900),enabled=v.get('enabled') is True,recruit=v.get('recruit') is True)
        elif section=='rules':
            rows=s.get('rules57',[])
            if op=='delete':
                rows=[r for r in rows if r['id']!=v.get('id')]
            else:
                editing=v.get('id')
                old=next((r for r in rows if r['id']==editing),None)
                require(editing is None or old is not None,'Правило не найдено. Обновите список.')
                require((old is not None or len(rows)<12) and v.get('kind') in ('daily','applications','voice','meeting','tickets','wipe','trial_end','leave_end'))
                action=v.get('action','channel')
                require(action in ('channel','journal'),'Недопустимое действие.')
                c=channel(g,v.get('channel')) if action=='channel' else None
                require(not c or c.id!=s['channels'].get('обновления'))
                days=v.get('days',list(range(7)))
                require(isinstance(days,list) and 1<=len(days)<=7 and all(type(n) is int and 0<=n<=6 for n in days),'Выберите дни недели.')
                rule=dict(id=editing or secrets.token_hex(5),kind=v['kind'],channel=str(c.id) if c else '',action=action,limit=number(v.get('limit'),0 if v['kind']=='daily' else 1,23 if v['kind']=='daily' else 10080 if v['kind'] in ('meeting','wipe','trial_end','leave_end') else 1000),body=string(v.get('body'),1200),days=days,
                                 members=number(v.get('members',0),0,10000000),cooldown=number(v.get('cooldown',5),5,1440))
                if old is not None:
                    # Keep delivery timestamps so edits cannot bypass notification cooldowns.
                    rows=[dict(r,**rule) if r is old else r for r in rows]
                else:
                    rows=[*rows,rule]
            patch['rules57']=rows
        elif section in ('leave','interviews'):
            key=string(v.get('key'),30)
            z=s['cases'].get(key)
            require(z and not z['closed'] and z['type']==('leave' if section=='leave' else 'apply'))
            now=int(time.time())
            if section=='interviews':
                require(not z.get('voice'))
                when=number(v.get('when'),now+30,now+365*86400)
                updated=dict(z,interview=when,signal='Назначено собеседование')
                msg=f'Собеседование назначено на <t:{when}:F>.'
            else:
                require(op in ('approve','deny'))
                u=str(z['u'])
                if op=='approve':
                    until=now+86400*number(z['days'],1,30)
                    require(u in s['users'] and g.get_member(int(u)),'Участник недоступен.')
                    patch['users']={**s['users'],u:dict(s['users'][u],leave=max(until,s['users'][u].get('leave',0)))}
                    patch['events']={k:dict(e,free=[*e.get('free',[]),u]) if not e['closed'] and e['start']<until and u not in e.get('free',[]) else e for k,e in s['events'].items()}
                msg='Отпуск одобрен' if op=='approve' else 'Отпуск отклонён'
                updated=dict(z,closed=True,signal=msg,operator=g.get_member(uid).display_name,finished=now)
            patch['cases']={**s['cases'],key:updated}
        else:raise web.HTTPForbidden()
        commit(b,g,uid,patch,section+' • '+op[:24])
        if section in ('leave','interviews'):
            import discord
            c=g.get_channel(z.get('c',0))
            try:
                if not c or c.permissions_for(g.default_role).view_channel:
                    warning='Сохранено. Сообщите участнику лично.'
                else:
                    await c.send(msg,allowed_mentions=discord.AllowedMentions.none())
                    if section=='leave':
                        await c.edit(name='закрыт-'+key)
            except discord.HTTPException:warning='Сохранено. Проверьте уведомление и канал вручную.'
    out=dict(rev=s.get('rev8',0),warning=warning)
    if section=='copies':
        import bunker_config
        state=bunker_config.snapshot(b,g)
        import bunker_service
        out.update(bunker_service.inventory(b,g,state))
        out.update(version=state['version'],copies=[dict(id=x['id'],ts=x['ts'],changed=[k for k,v in x['config'].items() if v!=state['config'].get(k)]) for x in s.get('copies57',[])])
    if section=='rights':
        out.update(acl=s.get('acl57',{}),choices=[['u'+u,n] for u,n in roster(g)]+[['r'+str(r.id),'@'+r.name] for r in g.roles if r.id!=g.id])
    if section=='map':out.update(current=s.get('map57',{}),archives=s.get('maps57',[]))
    if section=='public':out.update(page=s.get('public57',{}))
    if section=='rules':out.update(rules=s.get('rules57',[]),channels=[[str(c.id),c.name] for c in g.text_channels if c.id!=s['channels'].get('обновления')])
    if section in ('leave','interviews'):
        out.update(cases=[dict(key=k,name=b.nick(g,z['u']),status=z['signal'],days=z.get('days'),when=z.get('interview'),channel=str(z.get('c','')),summary=z.get('summary','')) for k,z in s['cases'].items() if not z['closed'] and z['type']==('leave' if section=='leave' else 'apply')])
        if section=='leave':out['active']=[[b.nick(g,k),p['leave']] for k,p in s['users'].items() if p.get('leave',0)>time.time()]
    if section=='people':
        out['people']=[[n,*[s['users'].get(u,{}).get(k,0) for k in ('bp','xp','events','miss','sec','leave')]] for u,n in roster(g)]
    if section=='analytics':
        import bunker_accounts
        data=bunker_accounts.overview(b,g)
        data.pop('roster');data.pop('log');data.pop('upcoming')
        out.update(data)
    return out

def triggered(r,s,g,t):
    if time.gmtime(t+10800).tm_wday not in r.get('days',range(7)) or (g.member_count or 0)<r.get('members',0):
        return False
    kind=r['kind']
    n=r['limit']
    if kind=='daily':return (t//3600+3)%24==n and r.get('day')!=(t+10800)//86400
    if kind=='applications':return sum(z['type']=='apply' and not z['closed'] for z in s['cases'].values())>=n
    if kind=='tickets':return sum(z.get('state',7)<5 for z in s.get('support_cases',{}).values())>=n
    if kind=='voice':return sum(bool(m.voice and m.voice.channel) for m in g.members if not m.bot)>=n
    if kind=='wipe':return 0<s.get('plus',{}).get('wipe',0)-t<=n*60
    if kind=='trial_end':return any(0<(z.get('trial_until') or 0)-t<=n*60 for z in s.get('cases',{}).values() if z.get('type')=='apply')
    if kind=='leave_end':return any(0<p.get('leave',0)-t<=n*60 for p in s.get('users',{}).values())
    return any(0<c['next']-t<=n*60 for c in s.get('calendar',[]))

async def tick(b,g):
    import discord
    s=b.s
    if 'automation' in access.plan(g.id)['disabled'] or 'automation' in s.get('installation_disabled',[]) or not s.get('ready'):return
    if b.busy or b.lock.locked() or 'rebuild' in s:return
    t=int(time.time())
    for r in s.get('rules57',[]):
        if r['kind']=='wipe':
            from bunker_center import enabled
            if not enabled(b):
                continue
        if not triggered(r,s,g,t):
            if r.pop('active',None):b.db.save()
            continue
        if (r.get('active') and r['kind']!='daily') or t-r.get('last',0)<60*r.get('cooldown',5):continue
        try:
            r.update(last=t)
            b.db.save()
            body=r['body'].replace('{server}',g.name).replace('{member_count}',str(g.member_count)).replace('{date}',time.strftime('%d.%m.%Y',time.gmtime(t+10800)))
            if r.get('action','channel')=='channel':
                c=channel(g,r['channel'])
                if c.id==s['channels'].get('обновления'):continue
                await c.send(body[:2000],allowed_mentions=discord.AllowedMentions.none())
                b.health8.log(b,g,0,'Автоматизация',r['id'])
            else:
                b.health8.log(b,g,0,'Автоматизация',body[:300])
            r.update(active=True,day=(t+10800)//86400)
            b.db.save()
        except (discord.HTTPException,web.HTTPException):
            b.health8.log(b,g,0,'Ошибка автоматизации',r['id'])
        break

async def worker(host):
    while not host.is_closed():
        await asyncio.sleep(45)
        for gid,b in list(host.apps.items()):
            try:
                g=host.get_guild(gid)
                if g and access.allowed(gid) and b.s.get('rules57'):await tick(b,g)
            except Exception:logging.exception('BUNKER • правило %s',gid)
