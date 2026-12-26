import os, tempfile, time
from pathlib import Path
from unittest.mock import patch, AsyncMock
from types import SimpleNamespace as N
from cryptography.fernet import Fernet
import portal


async def run():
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
        g = N(id=12, owner_id=7, name="Группа")
        user = N(id=7)
        token = portal.issue(g, user).split("/")[-1]
        request = N(
            match_info={"token": token},
            headers={"Origin": "https://unit.invalid"},
            method="POST",
            post=AsyncMock(return_value={"key": "A" * 32}),
        )
        with patch.object(portal, "valid", AsyncMock(return_value=True)):
            assert "подключён" in (await portal.connect(request)).text
            assert "недействительна" in (await portal.connect(request)).text
        assert portal.read(12) == "A" * 32 and not portal.read(13)
        portal.path(13).write_bytes(portal.path(12).read_bytes())
        assert not portal.read(13) and b"A" * 32 not in portal.path(12).read_bytes()
        request.match_info["token"] = portal.issue(g, user).split("/")[-1]
        g.owner_id = 8
        assert "недействительна" in (await portal.connect(request)).text
        portal.revoke(g.id)
        print("OK • Steam, одноразовая форма, изоляция ключей, смена владельца")
