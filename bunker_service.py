"""Private, guild-local maintenance views. No message bodies or exception text in exports."""
import re
import time
import asyncio
import sqlite3
from pathlib import Path
from contextlib import closing
from aiohttp import web
from bunker_config import require


GROUPS={
    'Безопасность':('безопас','security','доступ','карантин','vault','сейф'),
    'Диагностика':('диагност','проверк','восстанов','копи','diag','backup','repair'),
    'Роли':('рол','roles','матриц','полномоч'),
    'Каналы и категории':('канал','категор','structure','привяз'),
    'Модерация':('модера','бан','мут','warn','discipline','mod'),
    'Музыка':('музык','music','play','pause'),
    'Антирейд':('антирейд','alarm','тревог'),
    'Сборы':('сбор','event','attendance','create'),
    'Турниры':('турнир','cup'),
    'Вайпы':('вайп','wipe_'),
    'Автоматизация':('автомат','rules','automation'),
    'Модули':('модул','мастер','setup','установ'),
    'Настройки':('настрой','веб-панель','конфиг'),
    'Управление':()
}


def category(action):
    value=str(action).casefold()
    return next(k for k,words in GROUPS.items() if not words or any(w in value for w in words))


def safe(value):
    text=str(value or '')[:160]
    if re.search(r'(?i)https?://|парол|token|secret|bearer|password|webhook|ключ\s*[=:]|[\w.-]{32,}',text):
        return 'Скрыто'
    return ' '.join(text.split())


async def read_journal(b,g,d):
    require(b.s.get('guild')==g.id,'Сервер не привязан.')
    gid=g.id
    path=b.journal.sql.execute('PRAGMA database_list').fetchone()[2]
    if not path:
        return journal(b.journal.sql,gid,d)
    def read():
        with closing(sqlite3.connect(Path(path).as_uri()+'?mode=ro',uri=True)) as c:
            deadline=time.monotonic()+8
            c.set_progress_handler(lambda: int(time.monotonic()>deadline),10000)
            return journal(c,gid,d)
    try:
        return await asyncio.to_thread(read)
    except sqlite3.Error as exc:
        raise web.HTTPBadRequest(text='Журнал недоступен. Сократите период и повторите проверку.') from exc


def journal(c,gid,d):
    now=int(time.time())
    start,end=d.get('start',now-86400),d.get('end',now+1)
    offset=d.get('offset',0)
    require(all(type(v) is int for v in (start,end,offset)) and 0<=start<end<=4102444800 and
            0<=offset<=1000000,'Проверьте период и страницу.')
    group,level,actor,query=[d.get(k,'') for k in ('category','level','actor','query')]
    require(all(isinstance(x,str) and len(x)<=100 for x in (group,level,actor,query)))
    require((not group or group in GROUPS) and level in ('','Ошибка','Отказ','Действие'))
    require(not actor or re.fullmatch('[0-9]{1,20}',actor),'Введите Discord ID.')
    c.create_function('category11',1,category)
    c.create_function('safe11',1,safe)
    c.create_function('fold11',1,lambda s:str(s).casefold())
    c.create_function('cause11',1,lambda s: next((k for k in ('ValueError','Forbidden','NotFound','HTTPException','TimeoutError','OperationalError','PermissionError','RuntimeError') if str(s).startswith(k)), 'Ошибка обработки'))
    source="""SELECT ts,actor,safe11(action) AS title,
      CASE WHEN result LIKE 'отказ%' OR result LIKE 'Отказ%' THEN 'Отказ'
           WHEN action LIKE 'Диагностика · %' OR result LIKE '%#ERR-%' THEN 'Ошибка'
           ELSE 'Действие' END AS severity,'' AS code,'' AS cause,id
      FROM ops8 WHERE gid=? AND ts>=? AND ts<?"""
    params=[gid,start,end]
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='errors'").fetchone():
        source+=""" UNION ALL SELECT ts,CAST(actor AS TEXT),safe11(operation),'Ошибка',safe11(code),
          cause11(detail),-rowid FROM errors WHERE ts>=? AND ts<?"""
        params.extend([start,end])
    where=['1']
    for column,value in [('category11(title)',group),('severity',level),('actor',actor)]:
        if value:
            where.append(column+'=?')
            params.append(value)
    if query:
        where.append("instr(fold11(title||' '||code||' '||cause),?)>0")
        params.append(query.casefold())
    sql=f"""WITH events AS ({source}), filtered AS
        (SELECT * FROM events WHERE {' AND '.join(where)})
        SELECT min(ts),max(ts),title,severity,cause,count(*),count(DISTINCT actor),
            CASE WHEN count(DISTINCT actor)=1 THEN min(actor) END,
            max(code),category11(title),max(id)
        FROM filtered GROUP BY title,severity,cause,CASE WHEN severity='Ошибка' THEN 0 ELSE id END
        ORDER BY max(ts) DESC,max(id) DESC LIMIT ? OFFSET ?"""
    limit=1000 if d.get('export') is True else 30
    rows=c.execute(sql,(*params,limit+1,offset)).fetchall()
    items=[]
    for first,last,title,severity,cause,count,actors,single,code,cat,_ in rows[:limit]:
        hint=''
        if severity=='Ошибка':
            hint={'Forbidden':'Проверьте права бота и иерархию ролей.',
                  'NotFound':'Проверьте привязки и восстановите недостающие каналы.',
                  'TimeoutError':'Проверьте соединение и повторите позже.',
                  'OperationalError':'Проверьте диск и доступ к базе.'}.get(cause,'Откройте диагностику и проверьте настройки раздела.')
        items.append(dict(first=first,last=last,action=title,level=severity,category=cat,count=count,
            actor=single if single and str(single).isdecimal() else ('Система' if actors<=1 else f'Участников · {actors}'),
            code=code if re.fullmatch('#ERR-[A-F0-9]{8}',code or '') else '',cause=cause,hint=hint))
    return dict(items=items,more=len(rows)>limit,categories=list(GROUPS),offset=offset,start=start,end=end)


PORTABLE=('logmode','guard','xp','squad','voice')


def inventory(b,g,state):
    files=[]
    if hasattr(b,'folder'):
        for folder in ('auto8','exports8'):
            for p in sorted((Path(b.folder)/folder).glob('Bunker-*.zip'),reverse=True)[:30]:
                try:
                    info=p.stat()
                except OSError:
                    continue
                files.append(dict(name=p.name,auto=folder=='auto8',size=info.st_size,ts=int(info.st_mtime)))
    from bunker_config import OPTIONS
    values={}
    for k in PORTABLE:
        v=state['config'].get(k)
        if k in OPTIONS and isinstance(v,dict) and set(v)==set(OPTIONS[k]) and all(type(n) in (bool,int) for n in v.values()):
            values[k]=v
        elif k=='voice' and isinstance(v,list) and len(v)==3 and all(type(n) is int for n in v):
            values[k]=v
        elif k=='logmode' and v in ('minimal','normal','debug'):
            values[k]=v
    return dict(databases=files,keep=b.s.get('keep11',7),hours=b.s.get('hours11',24),
                portable=dict(format=11,guild=str(g.id),settings=values))


def portable_patch(b,g,state,v):
    import bunker_config
    doc=v['portable']
    require(v.get('version')==state['version'],'Настройки изменились. Обновите страницу.')
    require(isinstance(doc,dict) and doc.get('format')==11 and doc.get('guild')==str(g.id),'Файл другого сервера или версии.')
    values=doc.get('settings')
    require(isinstance(values,dict) and values and set(values)<=set(PORTABLE),'Проверьте разделы файла.')
    patch={}
    for group,value in values.items():
        patch.update(bunker_config.changes(b,g,dict(group=group,value=value,version=state['version']),state))
    return patch
