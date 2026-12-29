"""Offline regressions for service failures and independent module selection."""
import asyncio
import contextlib
import io
import sqlite3
import tempfile
import time
import wave
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, Mock, patch

import discord
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import bunker_config as config
import bunker_diagnostics as diag
import bunker_installation as policy
import bunker_roles
import bunker_setup as wizard
import bunker_web as panel
from core.host import package
from main import frontend
from tests.test_hub4 import guild
from tests.test_roles03 import Role


@contextlib.contextmanager
def raises(kind):
    try:
        yield
    except kind:
        return
    raise AssertionError(f"Expected {kind.__name__}")


def test_cooldown():
    g=N(id=909)
    b=N(s={},db=Mock())
    with patch.object(config,"_module_change_at",{}),patch.object(config.time,"monotonic",return_value=3):
        b.db.save.side_effect=OSError()
        with raises(OSError):
            config.commit(b,g,1,dict(disabled8={"voice":True}),"test")
        assert b.s=={} and not config._module_change_at
        b.db.save.side_effect=None
        config.commit(b,g,1,dict(disabled8={"voice":True}),"test")
        with raises(web.HTTPTooManyRequests):
            config.commit(b,g,1,dict(disabled8={"voice":False}),"test")
        assert b.s["rev8"]==1 and b.s["disabled8"]["voice"]


def test_selection():
    s=dict(safe_install=True,installation_sections=["events","clan"],ready=True)
    policy.migrate_selection(s)
    before=repr(s)
    policy.migrate_selection(s)
    assert before==repr(s) and "wipe_center" in s["installation_sections"]
    assert policy.module_enabled(s,"tickets") and not policy.panel_enabled(s,"тикеты")
    assert policy.panel_enabled(s,"сборы")
    s["module_pending"]=["events"]
    assert not policy.panel_enabled(s,"сборы")
    assert policy.section_status(s,"events",[],None)=="Не применён"
    assert policy.section_status(s,"music",["music"],None)=="Тариф"
    assert policy.section_status(s,"clan",[],lambda *_:None)=="Нужны привязки"
    assert not policy.module_enabled(s,"music")
    b=package("policy125")
    g=guild()
    s["guild"]=g.id
    i=N(guild=g,user=g.members[0])
    for action in ("existing","detail","add","reply","commit"):
        b.access8.authorize(s,i,"support",[action])
    for action in ("new","reopen","create"):
        with raises(ValueError):
            b.access8.authorize(s,i,"support",[action])


def test_swaps():
    b=package("swap125")
    g=guild()
    g.me.guild_permissions=discord.Permissions.all()
    roles={i:Role(g,i) for i in (21,22)}
    g.get_role=roles.get
    channels={i:N(id=i,type=discord.ChannelType.text,permissions_for=lambda _:discord.Permissions.all()) for i in (11,12)}
    g.get_channel=channels.get
    s=b.s=dict(guild=g.id,roles={"Рекрут":21,"Основа":22},channels={"вайпы":11,"сборы":12},
               cats={},safe_install=True,panels={"сборы":{"id":100}})
    state=dict(version="1",config=dict(channels=s["channels"],roles=s["roles"]))
    with patch.object(config,"snapshot",return_value=state):
        def batch(changes):
            return config.batch(b,g,dict(version="1",sections=dict(channels=changes)))
        for edits in ({"вайпы":"12","сборы":"11"},{"сборы":"11","вайпы":"12"}):
            p=batch(edits)
            assert p["channels"]=={"вайпы":12,"сборы":11} and not p["panels"]
            assert p["installation_external"]["channels"]==[11,12]
        assert batch({"сборы":""})["channels"]=={"вайпы":11}
        assert s["panels"] and s["channels"]["сборы"]==12
        for invalid in ("11","0",False,"invalid"):
            with raises(web.HTTPBadRequest):
                batch({"сборы":invalid})
        roles_patch=bunker_roles.binding_patch(b,g,{"Основа":"21","Рекрут":"22"},s["roles"])
        assert roles_patch["roles"]=={"Основа":21,"Рекрут":22}


async def operations():
    b=package("service125")
    g=guild()
    g.me.guild_permissions=discord.Permissions.all()
    b.init("store")
    s=b.s
    try:
        g.get_role=lambda rid:None
        g.create_role=AsyncMock(return_value=Role(g,22))
        interaction=N(user=g.members[0],guild=g)
        with patch.object(b.install74,"backup"),patch.object(b,"reply",AsyncMock()):
            token=[[],b.console8.installation_signature(g,s)]
            await b.console8.setup_wizard(b,interaction,["connect"],token,True)
            g.create_role.assert_awaited_once()
            assert s["roles"][b.access8.TECH]==22
        s["web_first"]=False
        s["cases"]={"1":dict(type="apply",closed=False,u="11",c=90,poll={"3":1}),
                    "2":dict(type="apply",closed=True,u="11",c=80)}
        with patch.object(b.community.private_window,"follow",AsyncMock()) as send:
            await b.community.queue(b,interaction)
            assert "Прошлых заявок · 1   За · 1" in send.await_args.kwargs["embed"].description
        s.update(guild=g.id,ready=True,safe_install=True,installation_sections=["events"],
                 disabled8={"events":True})
        with patch.object(b,"setup",AsyncMock(side_effect=ValueError("API"))),patch.object(wizard.logging,"exception"),patch.object(wizard.licenses,"plan",return_value={"disabled":[]}):
            patch_state=dict(disabled8={"events":False})
            wizard.stage_modules(b,g,patch_state)
            s.update(patch_state)
            b.db.save()
            with raises(web.HTTPConflict):
                await wizard.apply_modules(b,g,1)
            assert not b.busy and not b.running04("events")
            again=b.Store(b.folder/"bunker7.db")
            assert again.s["module_pending"]==["events"]
            again.db.close()
            b.setup.side_effect=None
            plan=wizard.preview(b,g,"resume",None,[])
            assert "включение" in plan["lines"][0]
            await wizard.apply(b,g,dict(plan,actor=1))
            assert b.running04("events") and not s.get("module_pending")
        t=int(time.time())
        key=b.db.create("Антирейд",t-80,1,5,False,t-80)
        b.last=t-5
        with patch.object(b.bot,"get_guild",return_value=g),patch.object(b.bot,"is_ready",return_value=True),patch.object(b.db,"voice") as voice:
            await b.tick.coro()
            assert s["events"][key]["closed"]
            voice.assert_not_called()
        room={"owner":"1","blocked":[]}
        s["rooms"]={"3":room}
        c=N(id=3,members=[N(id=2)],voice_states={2:True},edit=AsyncMock(side_effect=ValueError()))
        b.db.online={"2"}
        with patch.object(b,"roomrights",AsyncMock(return_value={})),patch.object(b,"roomview",AsyncMock()):
            with raises(ValueError):
                await b.maintain(c,room,t)
            assert room["owner"]=="1"
            c.edit.side_effect=None
            await b.maintain(c,room,t)
            assert room["owner"]=="2"
        case=dict(kind="voicemute",uid=1000,active=True)
        with raises(ValueError):
            await b.mod74.release(g,"1",case)
        assert case["active"]
        s["support_cases"]={"1":dict(state=1)}
        s["discipline"]={"2":dict(active=True,end=t-1)}
        with patch.object(b.bot,"get_guild",return_value=g),patch.object(b.bot,"is_ready",return_value=True),patch.object(b,"guard",AsyncMock()) as guard:
            await b.services74.coro()
            guard.assert_any_await(b.mod74.tick,b,g)
            guard.assert_any_await(b.support.tick,b,g)
        s["ai"]={"1":dict(id=12,mode=0,count=0)}
        s["cats"]["НЕЙРОСЕТЬ"]=5
        s["core74"]=["ollama","test",1]
        m=N(author=N(id=1),channel=N(id=12,category_id=5,typing=Mock(side_effect=asyncio.CancelledError)),content="test")
        with patch.object(b.core74,"has",return_value=True),patch.object(b.core74,"touch",AsyncMock()):
            with raises(asyncio.CancelledError):
                await b.core74.message(b,m)
        assert s["aiquota"]["1"][1]==0 and not b.core74.working
        g.get_channel=lambda _:N()
        g.create_text_channel=AsyncMock()
        await b.arena.sync(g,b.db,b.buttons)
        g.create_text_channel.assert_not_awaited()
        b.last_sync=t-300
        r=diag.runtime(b,g)
        assert r["database"] and r["stale"] and r["stopped"]
        z=b.db.user("1")
        with patch.object(b.db,"jobs",return_value=[["msg",0,"Проверка",1,2]]):
            b.db.award("1",t)
            b.db.award("1",t)
        assert z["contracts"]==1
    finally:
        b.journal.sql.close()
        b.db.db.close()


def test_services():
    with tempfile.TemporaryDirectory() as work, contextlib.chdir(work):
        asyncio.run(operations())


def test_audio_attachment():
    b=package("audio125")
    data=io.BytesIO()
    with wave.open(data,"wb") as stream:
        stream.setparams((2,2,48000,0,"NONE",""))
        stream.writeframes(bytes(3840))
    src=b.music.Track(data.getvalue())
    assert len(src.read())==3840 and src.read()==b""
    src.cleanup()


def test_readiness():
    async def probe():
        with tempfile.TemporaryDirectory() as work,contextlib.chdir(work):
            async with TestClient(TestServer(frontend(work+"/missing","test.invalid"))) as cli:
                assert (await cli.get("/healthz")).status==200
                assert (await cli.get("/readyz")).status==503
            conn=sqlite3.connect(":memory:")
            app=web.Application()
            panel.mount(app,N(is_ready=lambda:True),"test.invalid")
            with patch.object(panel.access,"db",return_value=conn):
                async with TestClient(TestServer(app)) as cli:
                    assert (await cli.get("/readyz")).status==200
                    conn.close()
                    assert (await cli.get("/readyz")).status==503
    asyncio.run(probe())


if __name__=="__main__":
    for test in (test_cooldown,test_selection,test_swaps,test_services,test_audio_attachment,test_readiness):
        test()
        print("OK",test.__name__)
