import asyncio, contextlib, tempfile
from unittest.mock import patch, AsyncMock
from types import SimpleNamespace as N
from aiohttp import web
import bunker_access as a


async def run():
    host=N(apps={},guilds=[],get_user=lambda uid:N(send=AsyncMock()))
    async def call(user,op='list',**kw):
        return await a.inbox(host,user,dict(op=op,**kw),'bunker.test')
    with tempfile.TemporaryDirectory() as td, contextlib.chdir(td), patch.object(a,'DB',None), patch.object(a,'dev',return_value='77'):
        a.db().execute("INSERT INTO letters(uid,sender,ts,body) VALUES('11','11',123,'legacy')")
        a.DB.close()
        a.DB=None
        assert len((await call(11))['tickets'])==1
        new=await call(11,'create',subject='Ошибка',category='Ошибка',priority='Высокий',body='private')
        tid=new['current']['id']
        assert len(new['messages'])==1
        assert not (await call(22))['tickets']
        for op in ('read','close','reply','reopen'):
            try: await call(22,op,ticket=tid,body='other')
            except web.HTTPForbidden: pass
            else: raise AssertionError(op)
        assert not (await call(77))['tickets']
        assert len((await call(77,queue='active'))['tickets'])==2
        await call(77,'reply',ticket=tid,body='answer')
        assert len((await call(11,'read',ticket=tid))['messages'])==2
        await call(11,'close',ticket=tid)
        assert (await call(77,queue='closed'))['tickets'][0]['id']==tid
        try: await call(77,'reply',ticket=tid,body='late')
        except web.HTTPBadRequest: pass
        else: raise AssertionError()
        await call(77,'reopen',ticket=tid)
        a.DB.close()
        a.DB=None
        assert (await call(11))['counts']==dict(active=2,closed=0)
        a.DB.close()
    print('OK · migration, private tickets, queues, close, reopen, restart')


if __name__=='__main__':
    asyncio.run(run())
