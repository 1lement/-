"""Use real loopback HTTP. No Discord requests, credentials or production files."""
import asyncio
import contextlib
import os
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit

import aiohttp
import pc


def rejects(action):
    try:
        action()
    except pc.Problem:
        return
    raise AssertionError("Expected configuration rejection")


async def exercise(port):
    import portal
    import bunker_accounts as accounts
    import bunker_access as access
    from core.host import Gateway
    base = f"http://127.0.0.1:{port}"
    assert portal.origin("example.org") == "https://example.org"
    local = SimpleNamespace(user=SimpleNamespace(id=1), login=AsyncMock(), connect=AsyncMock())
    try:
        await pc.connect(local)
    except pc.Problem:
        local.connect.assert_not_awaited()
    else:
        raise AssertionError("Token identity mismatch ignored")
    local.user.id = int(os.environ["DISCORD_CLIENT_ID"])
    await pc.connect(local)
    local.connect.assert_awaited_once_with(reconnect=True)

    async def fake_connect(client):
        await asyncio.Event().wait()

    for mode in ("web", "all", "bot"):
        stop = Path("stop-" + mode)
        with patch.object(pc, "connect", fake_connect), patch.object(pc.webbrowser, "open"):
            task = asyncio.create_task(pc.run(mode, port, stop))
            try:
                for _ in range(100):
                    await asyncio.sleep(.05)
                    if task.done() or mode == "bot" or portal.runner:
                        break
                    if mode == "web":
                        try:
                            pc.check_port(port)
                        except pc.Problem:
                            break
                if task.done():
                    await task
                    raise AssertionError("Stopped before request")
                if mode == "bot":
                    assert portal.runner is None
                    await portal.start(Gateway())
                    pc.check_port(port)
                    continue
                rejects(lambda: pc.check_port(port))
                async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as session:
                    async def get(path, **kw):
                        return await session.get(base + path, allow_redirects=False, **kw)
                    assert (await get("/api/status")).status == 200
                    assert (await get("/ui/app.js")).status == 200
                    assert (await get("/api/me", headers={"Host":"example.org"})).status == 403
                    assert (await session.post(base+"/api/state",json={},headers={"Origin":"http://example.org"})).status == 403
                    if mode == "web":
                        assert (await get("/demo")).status == 200
                        assert (await get("/oauth/start")).status == 404
                        assert (await session.post(base+"/api/state",json={})).status == 403
                        continue
                    assert (await get("/panel")).status == 200
                    assert (await get("/api/state")).status == 401
                    assert (await session.post(base+"/api/login",json={},headers={"Origin":base})).status == 401
                    response = await get("/oauth/start")
                    params = parse_qs(urlsplit(response.headers["Location"]).query)
                    assert params["redirect_uri"] == [base+"/oauth/callback"]
                    assert params["client_id"] == [os.environ["DISCORD_CLIENT_ID"]]
                    assert "bunker-pc-state" in response.cookies
                    bad = await get("/oauth/callback?state=bad&code=x")
                    assert bad.headers["Location"].endswith("error=state")
                    callback = "/oauth/callback?code=x&state=" + params["state"][0]
                    with patch.object(accounts,"identify",AsyncMock(return_value=(123,dict(name="Test",guilds=[])))):
                        result = await get(callback)
                        assert "bunker-pc" in result.cookies and result.cookies["bunker-pc"]["httponly"]
                        assert (await (await get("/api/me")).json())["uid"] == "123"
                        assert (await get(callback)).headers["Location"].endswith("error=state")
            finally:
                stop.touch()
                await asyncio.wait_for(task, 5)
        assert portal.pc_mode is None
    if access.DB:
        access.DB.close()
        access.DB = None


def test_pc():
    with tempfile.TemporaryDirectory(prefix="Бункер тест ") as tmp, contextlib.chdir(tmp), patch.dict(os.environ):
        home = Path(tmp)
        with patch.object(pc,"HOME",home), patch.object(pc,"CONFIG",home/".env.pc"):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port = sock.getsockname()[1]
                rejects(lambda: pc.check_port(port))
            os.environ["DISCORD_TOKEN"] = "inherited-test-value"
            pc.configure("web")
            assert "DISCORD_TOKEN" not in os.environ
            rejects(lambda: pc.configure("bot"))
            pc.CONFIG.write_text("PORT=70000",encoding="utf-8")
            rejects(lambda: pc.configure("web"))
            settings = f"PORT={port}\nDISCORD_TOKEN=fake\nDISCORD_CLIENT_SECRET=fake\nDISCORD_CLIENT_ID="
            pc.CONFIG.write_text(settings + pc.PRODUCTION,encoding="utf-8")
            rejects(lambda: pc.configure("all"))
            pc.CONFIG.write_text(settings + "123456789012345678",encoding="utf-8")
            assert pc.configure("all") == port
            key = os.environ["BUNKER_KEY"]
            pc.configure("all")
            assert key == os.environ["BUNKER_KEY"]
            with pc.single_run():
                rejects(lambda: pc.single_run().__enter__())
                asyncio.run(exercise(port))
            assert not (home / "running").exists()
            print("OK • local modes, session, port, identity, login, OAuth2 callback, anti-replay")


if __name__ == "__main__":
    test_pc()
