"""Public HTTP listener and private bot worker for Linux BotHost."""
import asyncio, json, os, signal, sys, tempfile
from contextlib import suppress
from pathlib import Path
if __name__ == '__main__':
    os.chdir(Path(__file__).resolve().parent)
import aiohttp
from aiohttp import web
from yarl import URL
import bunker_web, portal


class Offline:
    guilds = ()
    apps = {}
    def is_ready(self):
        return False


def frontend(socket, domain):
    @web.middleware
    async def dispatch(request, handler):
        if request.path not in ('/developer','/readyz') and not request.path.startswith(('/api/', '/connect/', '/steam/', '/oauth/')):
            return await handler(request)
        if request.method not in ('GET','HEAD','POST'):
            raise web.HTTPMethodNotAllowed(request.method, ['GET','HEAD','POST'])
        headers = {k: request.headers[k] for k in ('Content-Type','Cookie','Origin','Accept') if k in request.headers}
        if 'Content-Encoding' in request.headers:
            raise web.HTTPUnsupportedMediaType()
        url = URL('http://localhost'+request.rel_url.raw_path_qs, encoded=True)
        try:
            async with client.request(request.method, url, data=await request.read(),
                                      headers=headers, allow_redirects=False,
                                      timeout=aiohttp.ClientTimeout(total=3 if request.path=="/readyz" else 300 if request.path=="/api/installation" else 70)) as upstream:
                response = web.Response(status=upstream.status,body=await upstream.read())
                for k,v in upstream.headers.items():
                    if k.lower() in ('set-cookie','location','content-type','cache-control',
                                     'content-security-policy','referrer-policy','retry-after','x-frame-options',
                                     'x-bunker-error-code','x-bunker-request-id'):
                        response.headers.add(k,v)
                return response
        except (aiohttp.ClientError, asyncio.TimeoutError):
            if request.path == '/readyz':
                return web.json_response(dict(ready=False,discord=None,database=None),status=503,headers=bunker_web.headers)
            if request.path == '/api/status':
                return web.json_response(dict(online=False,servers=None),headers=bunker_web.headers)
            if request.path == '/api/updates':
                try:
                    rows=json.loads(bunker_web.bunker_releases.STATE.read_text(encoding="utf8"))["history"]
                except (OSError,ValueError,KeyError):
                    rows=[]
                return web.json_response(rows,headers=bunker_web.headers)
            if request.path == '/api/me':
                return web.json_response({},headers=bunker_web.headers)
            raise web.HTTPServiceUnavailable(text='Бот временно недоступен',headers=bunker_web.headers)

    async def session(app):
        nonlocal client
        async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(path=socket,force_close=True),
                cookie_jar=aiohttp.DummyCookieJar(),timeout=aiohttp.ClientTimeout(total=70)) as client:
            yield

    async def health(request):
        return web.Response(text='BUNKER Web OK')

    client = None
    app = web.Application(middlewares=[dispatch])
    app.cleanup_ctx.append(session)
    bunker_web.mount(app,Offline(),domain)
    app.router.add_get('/healthz',health)
    return app


async def run(folder):
    socket = folder+'/bot.sock'
    runner = web.AppRunner(frontend(socket,portal.domain_name()),access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner,'0.0.0.0',int(os.getenv('PORT','8080'))).start()
        proc = await asyncio.create_subprocess_exec(sys.executable,'-u','-B','watchdog.py',
            env=dict(os.environ,BUNKER_SOCKET=socket),start_new_session=True)
        stop = asyncio.Event()
        for sig in (signal.SIGINT,signal.SIGTERM):
            asyncio.get_running_loop().add_signal_handler(sig,stop.set)
        waits = [asyncio.create_task(proc.wait()), asyncio.create_task(stop.wait())]
        try:
            await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
            if proc.returncode is not None:
                print('Процесс бота остановлен, код',proc.returncode,'• сайт доступен. Проверьте логи и перезапустите контейнер.',flush=True)
                await stop.wait()
        finally:
            for sig in (signal.SIGINT, signal.SIGTERM):
                asyncio.get_running_loop().remove_signal_handler(sig)
            for task in waits:
                task.cancel()
            await asyncio.gather(*waits, return_exceptions=True)
            if proc.returncode is None:
                with suppress(ProcessLookupError):
                    os.killpg(proc.pid,signal.SIGTERM)
                try:
                    await asyncio.wait_for(proc.wait(),10)
                except asyncio.TimeoutError:
                    with suppress(ProcessLookupError):
                        os.killpg(proc.pid,signal.SIGKILL)
                    await proc.wait()
    finally:
        await runner.cleanup()


if __name__ == '__main__':
    os.environ['PYTHONUNBUFFERED']='1'
    os.environ['DISCORD_TOKEN']=os.getenv('DISCORD_TOKEN','').strip() or os.getenv('BOT_TOKEN','').strip()
    if sys.platform.startswith('linux') and os.getenv('PUBLIC_DOMAIN','').strip():
        with tempfile.TemporaryDirectory() as folder:
            asyncio.run(run(folder))
    else:
        from watchdog import main
        sys.exit(main())
