"""Run from the project directory with python -m tests.test_portal_http."""

import asyncio
import os
import tempfile
from pathlib import Path
from unittest.mock import patch, AsyncMock
from types import SimpleNamespace as N
from aiohttp.test_utils import TestClient, TestServer
from aiohttp import web
from cryptography.fernet import Fernet
import portal


async def run():
    g = N(id=103, owner_id=99, name="Клан <MT>")
    user = N(id=99)
    with (
        tempfile.TemporaryDirectory() as td,
        patch.object(portal, "root", Path(td)),
        patch.object(portal, "runner", True),
        patch.dict(
            os.environ,
            PUBLIC_DOMAIN="unit.invalid",
            BUNKER_KEY=Fernet.generate_key().decode(),
        ),
    ):
        app = web.Application(client_max_size=2048)
        app.router.add_get("/connect/{token}", portal.connect)
        app.router.add_post("/connect/{token}", portal.connect)
        async with TestClient(TestServer(app)) as client:
            link = portal.issue(g, user).replace("https://unit.invalid", "")
            view = await client.get(link)
            assert view.status == 200 and view.headers["Cache-Control"] == "no-store"
            assert "&lt;MT&gt;" in await view.text()
            headers = {"Origin": "https://unit.invalid"}
            with patch.object(portal, "valid", AsyncMock(side_effect=[False, True])):
                invalid = await client.post(
                    link, headers=headers, data={"key": "INVALID"}
                )
                assert "не подтвердил" in await invalid.text() and not portal.read(103)
                saved = await client.post(link, headers=headers, data={"key": "F" * 32})
                assert "подключён" in await saved.text()
                assert portal.read(103) == "F" * 32 and not portal.read(104)
                assert "недействительна" in await (await client.get(link)).text()
    print("OK • локальная веб-форма, ответ Steam имитирован")


if __name__ == "__main__":
    asyncio.run(run())
