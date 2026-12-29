"""Integration test for the public Linux listener. No Discord connection."""
import asyncio, tempfile, os
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
from main import frontend

async def run():
    from bunker_web import announcement_fields
    field=dict(name='Канал',value='Рейд',inline=True)
    assert announcement_fields([field])==[field]
    for invalid in ([field]*7, [None], [dict(field,inline=1)], [dict(field,value=' ')], [dict(field,name='a'*81)]):
        try:
            announcement_fields(invalid)
        except web.HTTPBadRequest:
            continue
        raise AssertionError('Expected validation failure')
    with tempfile.TemporaryDirectory() as work:
        sock=work+'/worker.sock'
        async with TestClient(TestServer(frontend(sock,'bunker.test'))) as client:
            for path in ['/','/demo','/docs','/ui/deck.css','/ui/command.js','/healthz']:
                assert (await client.get(path)).status==200
            assert (await client.get('/ui/demo.html')).status==404
            assert not (await (await client.get('/api/status')).json())['online']
            assert (await client.get('/readyz')).status==503
            assert (await client.get('/api/state')).status==503
            async def submit(req):
                assert req.headers['Origin']=='https://bunker.test'
                assert req.cookies.get('a')=='x'
                assert (await req.post())['k']=='ok'
                r=web.Response(text='ok')
                r.set_cookie('s','y',secure=True,httponly=True)
                r.set_cookie('t','z',secure=True,httponly=True)
                return r
            async def start(req):
                raise web.HTTPFound('/panel')
            async def ready(req):
                return web.json_response({"ready":True})
            for _ in range(2):
                app=web.Application()
                app.router.add_post('/connect/a',submit)
                app.router.add_get('/oauth/start',start)
                app.router.add_get('/readyz',ready)
                r=web.AppRunner(app)
                await r.setup()
                await web.UnixSite(r,sock).start()
                try:
                    assert (await (await client.get('/readyz')).json())['ready']
                    res=await client.post('/connect/a',data={'k':'ok'},headers={'Origin':'https://bunker.test','Cookie':'a=x'})
                    assert res.status==200 and await res.text()=='ok'
                    assert len(res.headers.getall('Set-Cookie'))==2 and res.cookies['s']['secure']
                    res=await client.get('/oauth/start',allow_redirects=False)
                    assert res.status==302 and res.headers['Location']=='/panel'
                finally:
                    await r.cleanup()
                assert (await client.get('/')).status==200
                assert (await client.get('/readyz')).status==503
                assert (await client.post('/connect/a')).status==503
    print('OK · public pages, offline mode, isolated cookies, form, redirect, restart')
if __name__=='__main__':
    asyncio.run(run())
