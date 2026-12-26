"""Exercise the owner API against an isolated real guild store without Discord."""
import asyncio
import contextlib
import copy
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch, AsyncMock
from types import SimpleNamespace as N

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from cryptography.fernet import Fernet
import bunker_config as cfg
import bunker_web as panel
from core.host import Gateway
from tests.test_hub4 import guild


async def run():
    with tempfile.TemporaryDirectory() as work, contextlib.chdir(work), patch.dict(os.environ,BUNKER_KEY=Fernet.generate_key().decode()):
        g=guild()
        host=Gateway()
        b=host.mount(g,Path("data"))
        host.apps[g.id]=b
        b.s.update(guild=g.id,ready=True)
        b.bot.get_guild=lambda i:g
        b.access8.blocked={"music"}
        app=web.Application()
        panel.mount(app,host,"bunker.test")
        panel.sessions["flow"]=(time.monotonic()+120,g,g.owner_id)
        headers={"Cookie":panel.cookie+"=flow","Origin":"https://bunker.test"}
        with patch.object(panel.access,"allowed",return_value=True), patch.object(panel.access,"restore"):
            async with TestClient(TestServer(app)) as client:
                async def state():
                    response=await client.get("/api/state",headers=headers)
                    assert response.status==200,await response.text()
                    return await response.json()
                old=await state()
                async def save(sections,expected=200,base=old):
                    response=await client.post("/api/save",headers=headers,json=dict(gid=str(g.id),version=base["version"],rev=base["rev"],sections=sections))
                    assert response.status==expected,await response.text()
                d=copy.deepcopy(old["config"])
                d["modules"]["voice"]=False
                d["guard"]["window"]=15
                d["xp"]["voice"]=45
                d["rates"]["Рейд"][3]=120
                d["plus"]["welcome"]="Привет, {user}!"
                d["rooms"]["limit"]=7
                d["squad"]["rocket"]=6
                d["questions"]=[dict(title="Опыт",kind="number",required=True),dict(title="Портфолио",kind="url",required=False)]
                d["exceptions"]["domains"]=["example.org"]
                d["logging"]["voice"]=False
                await save(dict(questions=[]),400)
                await save(dict(questions=[dict(title="Тест",kind="unknown",required=True)]),400)
                await save(dict(exceptions=dict(d["exceptions"],domains=["https://example.org"])),400)
                await save(dict(xp=d["xp"],guard=dict(d["guard"],burst=1)),400)
                assert (await state())["config"]==old["config"]
                await save(dict(modules=dict(d["modules"],music=True)),400)
                await save(dict(rooms=dict(d["rooms"],bitrate=999)),400)
                await save(dict(roles={"Лидер":"none"}),400)
                await save(dict(unknown=True),400)
                sections={k:v for k,v in d.items() if old["config"][k]!=v}
                await save(sections)
                new=await state()
                assert new["config"]==d and new["rev"]==old["rev"]+1
                assert not b.journal.enabled("voice")
                await save(sections,409)
                before=copy.deepcopy(b.s)
                with patch.object(b.db,"save",side_effect=OSError("disk")):
                    try:
                        cfg.commit(b,g,2,{"web_xp":{}},"test")
                    except OSError:
                        pass
                    else:
                        raise AssertionError("store failure swallowed")
                assert b.s==before
                assert [v.required for v in b.Form("apply").children]==[True,True,True,False]
                event=b.db.create("Рейд",int(time.time())+9000,60,15,False,int(time.time()))
                assert b.s["events"][event]["limits"][0]==6 and b.s["events"][event]["rate"][3]==120
                b.db.voice({"222","333"},600,int(time.time()))
                assert b.db.user("222")["xp"]>=45
                b.s["filter"]=True
                b.s["channels"]["общение"]=99
                m=N(author=N(id=888,roles=[],display_name="Test",guild=g,bot=False),channel=N(id=99,mention="#test"),guild=g,
                    mentions=[],content="discord.gg/example",delete=AsyncMock())
                with patch.object(b.mod74,"report"):
                    assert await b.mod74.filter_message(b,m)
                    m.delete.assert_awaited_once()
                    m.content="https://chat.example.org"
                    assert await b.mod74.filter_message(b,m)
                    m.content="https://goodexample.org"
                    assert not await b.mod74.filter_message(b,m)
                panel.sessions.clear()
                await save(sections,401)
        print("OK · batch save, rollback, permissions, tariff, runtime guard, revision, owner session")


if __name__=="__main__":
    asyncio.run(run())
