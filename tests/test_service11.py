import asyncio, contextlib, json, os, sqlite3, tempfile, time
from pathlib import Path
from unittest.mock import patch
from aiohttp import web
from cryptography.fernet import Fernet
from core.host import Gateway
from tests.test_hub4 import guild
import bunker_access as access
import bunker_studio as studio
import restore11


async def run():
    with tempfile.TemporaryDirectory() as td, contextlib.chdir(td), patch.dict(os.environ,BUNKER_KEY=Fernet.generate_key().decode()),patch.object(access,'DB',None):
        host=Gateway()
        g=guild()
        root=Path('data/servers')/str(g.id)
        b=host.mount(g,root)
        b.s.update(guild=g.id,ready=True)
        access.activate_basic(g)
        async def call(section,op='read',**kw):
            return await studio.studio(b,g,g.owner_id,dict(section=section,rev=b.s.get('rev8',0),op=op,**kw))
        c=b.journal.sql
        b.health8.log(b,g,2,'Музыка','секрет')
        c.execute('INSERT INTO ops8(gid,ts,actor,action,result) VALUES(1,?,?,?,?)',(int(time.time()),'2','Чужая запись','x'))
        await b.health8.alert(b,g,'Проверка','token=secret','repair')
        c.execute('CREATE TABLE IF NOT EXISTS errors(code TEXT PRIMARY KEY, ts INTEGER, actor INTEGER, operation TEXT, detail TEXT)')
        for i in range(3):
            c.execute('INSERT INTO errors VALUES(?,?,?,?,?)',(f'#ERR-{i:08X}',int(time.time()),2,'play','Forbidden secret'))
        entries=await call('history')
        assert 'secret' not in str(entries) and 'Чужая' not in str(entries)
        result=await call('history',category='Музыка',level='Ошибка',actor='2')
        assert len(result['items'])==1 and result['items'][0]['count']==3
        assert (await call('history',query='#err-00000001'))['items'][0]['count']==1
        for i in range(32):
            b.health8.log(b,g,2,'Тест','done')
        assert (await call('history',query='Тест'))['more']
        assert len((await call('history',query='Тест',offset=30))['items'])==2
        c.execute('DELETE FROM ops8 WHERE gid=1')
        try:
            await studio.studio(b,g,99,dict(section='history'))
        except web.HTTPForbidden:pass
        else:raise AssertionError
        old=await call('copies')
        portable=old['portable']
        portable['settings']['logmode']='minimal'
        try:
            await call('copies','save',value=dict(portable=dict(portable,guild='1'),version=old['version']))
        except web.HTTPBadRequest:pass
        else:raise AssertionError
        await call('copies','save',value=dict(portable=portable,version=old['version']))
        assert b.s['logmode']=='minimal' and b.s['copies57']
        await call('copies','save',value=dict(hours=12,keep=5))
        assert b.s['hours11']==12 and b.s['keep11']==5
        await call('copies','database')
        archive=next((root/'exports8').glob('*.zip'))
        assert (await call('copies'))['databases']
        b.s['logmode']='debug'
        b.db.save()
        await host.detach(g.id)
        access.DB.close()
        def mode():
            with contextlib.closing(sqlite3.connect(root/'bunker7.db')) as db:
                return json.loads(db.execute('SELECT value FROM bunker7 WHERE id=1').fetchone()[0])['logmode']
        restore11.restore(root,archive,g.id)
        assert mode()=='debug'
        try:restore11.restore(root,archive,1,'1')
        except ValueError:pass
        else:raise AssertionError
        real=os.replace
        def fail_second(src,dst):
            if Path(src).name=='journal.db':raise OSError('simulated failure')
            real(src,dst)
        with patch.object(os,'replace',fail_second):
            try:restore11.restore(root,archive,g.id,str(g.id))
            except OSError:pass
            else:raise AssertionError
        assert mode()=='debug'
        rollback=restore11.restore(root,archive,g.id,str(g.id))
        assert mode()=='minimal'
        restore11.restore(root,rollback,g.id,str(g.id))
        assert mode()=='debug'
    print('OK · private journal, grouping, filters, settings, snapshot, restore and rollback')


if __name__=='__main__':
    asyncio.run(run())
