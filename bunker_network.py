"""Opt-in player directory and guild-local wipe readiness. No farm tracking."""
import time
import re
import secrets
import json
from itertools import islice

AD_TTL = 86400
from aiohttp import web
import bunker_access as access

REGIONS = ('EU', 'RU/CIS', 'NA', 'SA', 'ASIA', 'OCE', 'OTHER')
PLAYSTYLES = ('Vanilla', 'x2', 'x3', 'x5+', 'Modded', 'Other')
ROLES = ('Комбат', 'Билдер', 'Электрик', 'Пилот', 'Фермер', 'Универсал')


def db():
    c = access.db()
    c.execute('''CREATE TABLE IF NOT EXISTS wipe_ready(gid TEXT, wipe INTEGER, uid TEXT,
        status TEXT NOT NULL, role TEXT NOT NULL, updated INTEGER NOT NULL,
        PRIMARY KEY(gid,wipe,uid))''')
    c.execute('''CREATE TABLE IF NOT EXISTS wipe_server_votes(gid TEXT, wipe INTEGER, uid TEXT,
        server TEXT NOT NULL, PRIMARY KEY(gid,wipe,uid))''')
    c.execute('CREATE INDEX IF NOT EXISTS player_expiry ON network_players(updated DESC,uid)')
    return c


def expire_ads():
    c = db()
    cutoff = int(time.time()) - AD_TTL
    if c.execute('SELECT 1 FROM network_players WHERE updated<=? LIMIT 1', (cutoff,)).fetchone():
        c.execute('DELETE FROM network_players WHERE updated<=?', (cutoff,))
    return c


def players(data):
    q = access.field(data, 'search', 100).casefold()
    region = access.field(data, 'region', 20)
    kind = access.field(data, 'playstyle', 20)
    offset = data.get('offset', 0)
    access.check(type(offset) is int and 0 <= offset <= 10000)
    access.check(not region or region in REGIONS)
    access.check(not kind or kind in PLAYSTYLES)
    # Expire inactive adverts automatically; no Discord IDs or private telemetry.
    job=access.field(data,'profession',40)
    access.check(not job or job in ROLES)
    c=expire_ads()
    rows = c.execute('''SELECT name,region,playstyle,hours,bio,contact,updated,ref,revision,profession,updated+? AS expires
        FROM network_players WHERE (?='' OR region=?)
        AND (?='' OR playstyle=?) AND (?='' OR profession=?) ORDER BY updated DESC,uid''',
        (AD_TTL,region,region,kind,kind,job,job))
    matches = (r for r in rows if not q or q in (r['name']+' '+r['bio']).casefold())
    page = list(islice(matches,offset,offset+31))
    counts=dict(c.execute("SELECT ref,count(*) FROM directory_views WHERE ref IN ("+
                ','.join('?' for r in page)+") GROUP BY ref",[r['ref'] for r in page])) if page else {}
    return dict(items=[dict(r,views=counts.get(r['ref'],0)) for r in page[:30]],more=len(page)>30 and offset+30<=10000,now=time.time())


def player(uid, account, data):
    c = expire_ads()
    with c:
        c.execute('BEGIN IMMEDIATE')
        return edit_player(c,uid,account,data)


def edit_player(c,uid,account,data):
    op = data.get('op','read')
    current=c.execute('SELECT * FROM network_players WHERE uid=?',(str(uid),)).fetchone()
    if op in ('save','delete'):
        access.check(data.get('revision')==(current['revision'] if current else None),'Анкета изменилась или истекла. Обновите страницу.')
    if op == 'delete':
        c.execute('DELETE FROM network_players WHERE uid=?',(str(uid),))
    elif op == 'save':
        access.check(data.get('consent') is True, 'Подтвердите публикацию анкеты.')
        name = access.field(data,'name',60)
        bio = access.field(data,'bio',500)
        contact = access.field(data,'contact',80)
        region = access.field(data,'region',20)
        kind = access.field(data,'playstyle',20)
        hours = data.get('hours')
        access.check(name and region in REGIONS and kind in PLAYSTYLES and type(hours) is int and 0<=hours<=100000,'Проверьте поля анкеты.')
        access.check(re.fullmatch(r'[a-zA-Z0-9_.-]{2,32}', contact), 'Укажите имя пользователя Discord без ссылки.')
        job=access.field(data,'profession',40)
        access.check(not job or job in ROLES)
        now=int(time.time())
        access.check(not current or now-current['updated']>=30,'Повторное сохранение доступно через 30 секунд.')
        c.execute('DELETE FROM ad_activity WHERE ts<=?',(now-3600,))
        access.check(c.execute('SELECT count(*) FROM ad_activity WHERE uid=?',(str(uid),)).fetchone()[0]<10,
                     'Не более 10 публикаций и обновлений за час.')
        c.execute('INSERT INTO ad_activity VALUES(?,?)',(str(uid),now))
        c.execute('''INSERT INTO network_players(uid,name,region,playstyle,hours,bio,contact,updated,ref,profession,revision)
            VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(uid) DO UPDATE SET name=excluded.name,region=excluded.region,
            playstyle=excluded.playstyle,hours=excluded.hours,bio=excluded.bio,contact=excluded.contact,
            updated=excluded.updated,profession=excluded.profession,revision=excluded.revision''',
            (str(uid),name,region,kind,hours,bio,contact,now,secrets.token_hex(16),job,secrets.token_hex(16)))
    elif op != 'read':
        raise web.HTTPBadRequest()
    row=c.execute('SELECT name,region,playstyle,hours,bio,contact,updated,revision,profession,updated+? AS expires FROM network_players WHERE uid=?',(AD_TTL,str(uid))).fetchone()
    return dict(profile=dict(row) if row else None, name=account.get('name',''),now=time.time())


def readiness(host, uid, data):
    gid=data.get('gid')
    access.check(isinstance(gid,str) and re.fullmatch(r'[0-9]{15,20}',gid),'Неверный сервер.')
    guild=host.get_guild(int(gid))
    bot=host.apps.get(int(gid))
    return readiness_for(guild,bot,uid,data)


def readiness_for(guild,bot,uid,data):
    member=guild.get_member(uid) if guild else None
    if not guild or not bot or not member or member.bot or not access.allowed(guild.id):
        raise web.HTTPForbidden()
    gid=str(guild.id)
    if bot.s.get('guild') not in (guild.id,str(guild.id)) or not bot.s.get('ready'):
        raise web.HTTPBadRequest(text='Сначала завершите /setup.')
    import bunker_center as center
    if not bot.access8.level(bot.s,member):
        raise web.HTTPForbidden()
    if data.get('op') in ('card','steam08'):
        return center.card(bot,guild,uid,data,db())
    if not center.enabled(bot) or 'wipe_center' in access.plan(guild.id)['disabled']:
        raise web.HTTPForbidden(text='Включите WIPE CENTER в разделе «Быстрый старт».')
    from bunker_roles import decision
    if decision(bot.s,member,'wipe_ready') is False and data.get('op','read') in ('read','respond','vote'):
        raise web.HTTPForbidden()
    wipe=int(bot.s.get('plus',{}).get('wipe',0) or 0)
    servers=[i for i in str(bot.s.get('plus',{}).get('servers','')).split() if re.fullmatch(r'[0-9]{1,20}',i)][:4]
    c=db()
    op=data.get('op','read')
    if op=='respond':
        access.check(wipe>time.time() and data.get('wipe')==wipe,'Дата вайпа изменилась или уже прошла.')
        status=data.get('status'); role=data.get('role')
        if role=='Комбатер':role='Комбат'
        access.check(status in ('yes','maybe','no') and role in ROLES,'Выберите готовность и роль.')
        c.execute('INSERT OR REPLACE INTO wipe_ready VALUES(?,?,?,?,?,?)',(gid,wipe,str(uid),status,role,int(time.time())))
    elif op=='vote':
        access.check(wipe>time.time() and data.get('wipe')==wipe,'Дата вайпа изменилась или уже прошла.')
        server=data.get('server')
        access.check(server in servers,'Выберите один из серверов клана.')
        c.execute('INSERT OR REPLACE INTO wipe_server_votes VALUES(?,?,?,?)',(gid,wipe,str(uid),server))
    elif op in ('plan','copy','finish'):
        rows=[r for r in c.execute('SELECT uid,status FROM wipe_ready WHERE gid=? AND wipe=?',(gid,wipe))
              if (m:=guild.get_member(int(r['uid']))) and not m.bot and bot.access8.level(bot.s,m)]
        center.change(bot,guild,uid,data,wipe,rows)
        return readiness_for(guild,bot,uid,{})
    elif op!='read':
        raise web.HTTPBadRequest()
    def eligible(value):
        m=guild.get_member(int(value))
        return m is not None and not m.bot and bool(bot.access8.level(bot.s,m))
    rows=[dict(r) for r in c.execute('SELECT uid,status,role FROM wipe_ready WHERE gid=? AND wipe=?',(gid,wipe)) if eligible(r['uid'])]
    mine=next((r for r in rows if r['uid']==str(uid)),None)
    result=dict(wipe=wipe,mine=mine,counts={k:sum(r['status']==k for r in rows) for k in ('yes','maybe','no')},roles={k:sum(r['role']==k and r['status']=='yes' for r in rows) for k in ROLES})
    votes=[r for r in c.execute('SELECT uid,server FROM wipe_server_votes WHERE gid=? AND wipe=?',(gid,wipe)) if eligible(r['uid']) and r['server'] in servers]
    result['servers']=[dict(id=k,name=bot.s.get('monitor',{}).get(k,{}).get('name','BattleMetrics '+k),votes=sum(r['server']==k for r in votes)) for k in servers]
    result['my_vote']=next((r['server'] for r in votes if r['uid']==str(uid)),None)
    from bunker_roles import admin
    result.update(guildRev=bot.s.get('rev8',0),plan=bot.s.get('plan08',{}),revision=bot.s.get('revision08',0),
                  history=center.history(bot.s),professions=ROLES)
    if admin(bot,guild,uid):
        from bunker_wipe_publish import publication_status
        result['publication']=publication_status(bot,guild,wipe)
        result['assignees']=[dict(id=str(m.id),name=m.display_name) for m in guild.members
                             if not m.bot and bot.access8.level(bot.s,m)]
        result['roster']=[dict(name=guild.get_member(int(r['uid'])).display_name,status=r['status'],role=r['role']) for r in rows]
    return result


def clean():
    c=expire_ads()
    c.execute('DELETE FROM wipe_ready WHERE wipe<?',(int(time.time())-365*86400,))
    c.execute('DELETE FROM wipe_server_votes WHERE wipe<?',(int(time.time())-365*86400,))


def publication(c,kind,target):
    if kind=='player':
        row=c.execute('SELECT * FROM network_players WHERE ref=? AND updated>?',(target,int(time.time())-AD_TTL)).fetchone()
        if row:
            return row['revision'],dict((k,row[k]) for k in ('name','region','profession','bio','contact')),row['uid']
    elif kind=='clan':
        row=access.clan_profile_get(target)
        if row and row['is_public']:
            return access.clan_revision(row),access.clan_publication(row),None
    return None


def directory(uid,data):
    c=expire_ads()
    actor=str(uid)
    kind=access.field(data,'kind',10)
    target=access.field(data,'target',32)
    now=int(time.time())
    with c:
        c.execute('BEGIN IMMEDIATE')
        post=publication(c,kind,target)
        access.check(post and post[0]==data.get('revision'),'Публикация изменилась. Обновите страницу.')
        revision,snapshot,owner=post
        if data.get('op')=='view' and kind=='player':
            if actor!=owner:
                c.execute('INSERT OR IGNORE INTO directory_views VALUES(?,?,?)',(target,actor,now))
            return dict(views=c.execute('SELECT count(*) FROM directory_views WHERE ref=?',(target,)).fetchone()[0])
        access.check(data.get('op')=='report' and actor!=owner,'Нельзя пожаловаться на свою анкету.')
        reason=access.field(data,'reason',500)
        access.check(len(reason)>=5,'Опишите причину жалобы подробнее.')
        access.check(c.execute('SELECT count(*) FROM directory_reports WHERE reporter=? AND created>?',(actor,now-3600)).fetchone()[0]<5,'Лимит жалоб за час исчерпан.')
        result=c.execute('''INSERT OR IGNORE INTO directory_reports(kind,target,revision,reporter,reason,snapshot,created)
                            VALUES(?,?,?,?,?,?,?)''',(kind,target,revision,actor,reason,json.dumps(snapshot,ensure_ascii=False),now))
        access.check(result.rowcount,'Вы уже отправили жалобу на эту публикацию.')
        return dict(ok=True)


def reports(uid,data):
    if str(uid)!=access.dev() or not access.dev():
        raise web.HTTPForbidden()
    c=expire_ads()
    action=data.get('decision')
    if action:
        ident=data.get('id')
        access.check(action in ('hide','dismiss') and type(ident) is int and 0<ident<2**63)
        with c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM directory_reports WHERE id=? AND decision IS NULL',(ident,)).fetchone()
            access.check(r,'Жалоба уже обработана.')
            if action=='hide':
                post=publication(c,r['kind'],r['target'])
                access.check(post and post[0]==r['revision'],'Публикация изменилась или снята. Закройте жалобу без скрытия.')
                if r['kind']=='player':
                    c.execute('DELETE FROM network_players WHERE ref=?',(r['target'],))
                else:
                    c.execute('UPDATE clan_profiles SET is_public=0,updated=? WHERE gid=?',(int(time.time()),r['target']))
            c.execute('UPDATE directory_reports SET decision=?,moderator=?,closed=? WHERE id=?',(action,str(uid),int(time.time()),ident))
            access.log(f'Жалоба №{ident} · {action}')
    closed=data.get('closed') is True
    offset=data.get('offset',0)
    access.check(type(offset) is int and 0<=offset<=1000000)
    rows=c.execute('SELECT * FROM directory_reports WHERE (decision IS NOT NULL)=? ORDER BY id DESC LIMIT 26 OFFSET ?',(closed,offset)).fetchall()
    return dict(items=[dict(r,snapshot=json.loads(r['snapshot'])) for r in rows[:25]],more=len(rows)>25)


def moderate(data):
    c=expire_ads()
    if data.get('op')=='remove':
        uid=access.field(data,'uid',20)
        access.check(re.fullmatch(r'[0-9]{15,20}',uid))
        c.execute('DELETE FROM network_players WHERE uid=?',(uid,))
        access.log('Скрыта анкета игрока · '+uid)
    elif data.get('op','read')!='read':
        raise web.HTTPBadRequest()
    return dict(items=[dict(r) for r in c.execute('SELECT uid,name,region,bio,contact FROM network_players ORDER BY updated DESC LIMIT 100')])


def health(host):
    c=access.db()
    return dict(discord=bool(getattr(host,'is_ready',lambda:False)()),
                database=c.execute('SELECT 1').fetchone()[0]==1,
                pending_dm=c.execute("SELECT count(*) FROM applications WHERE status='pending' AND dm_message_id IS NULL").fetchone()[0],
                dm_errors=c.execute("SELECT count(*) FROM applications WHERE status='pending' AND dm_message_id IS NULL AND dm_error!=''").fetchone()[0],
                guilds=len(host.guilds),loaded=len(host.apps),
                metrics=access.bunker_guard.metrics())
