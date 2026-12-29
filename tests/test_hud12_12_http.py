"""Local aiohttp and Discord menu tests. No credentials or external requests."""
import asyncio
import importlib
import io
import sqlite3
import sys
import time
import types
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch, AsyncMock

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from PIL import Image
from core.engine import Store, daily
from cogs import player_menu

ROOT = Path(__file__).resolve().parents[1]
GID = 110000000000000001
UID = 330000000000000001
SID = "local-profile"


def load():
    # The tested functions do not call the SDK. Stand in only for its import
    # when running the tests on an offline machine without discord.py.
    try:
        import discord
    except ModuleNotFoundError:
        discord = types.ModuleType("discord")
    name = "offline_hud12_12"
    pkg = types.ModuleType(name)
    pkg.__path__ = [str(ROOT)]
    with patch.dict(sys.modules, {name:pkg, "discord":discord}):
        import bunker_web as panel
        return (panel, *(importlib.import_module(name + "." + k) for k in (
            "core.access", "core.layout", "cogs.operations", "cogs.community", "cogs.art")))


class HTTP(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.loaded = load()

    async def asyncSetUp(self):
        panel, access, layout, operations, community, _ = self.loaded
        self.db = Store(":memory:")
        self.addCleanup(self.db.db.close)
        s = self.db.s
        s.update(guild=GID, ready=True, roles={"Основа": 31})
        self.p = self.db.user(UID)
        self.p.update(scrap=200)
        self.g = g = N(id=GID, name="Клан", owner_id=999, unavailable=False)
        self.m = m = N(id=UID, display_name="Игрок", guild=g, bot=False, roles=[N(id=31,name="Основа")])
        self.people = {UID:m}
        g.get_member = self.people.get
        self.b = b = N(s=s, db=self.db, busy=False, lock=asyncio.Lock(), running04=lambda k:True,
                        base=layout.base, has=layout.has, access8=access, bunker=operations, community=community,
                        wizard=N(prefs={}), reply=AsyncMock())
        host = N(apps={GID:b}, get_guild=lambda i:g if i==GID else None)
        sql = sqlite3.connect(":memory:")
        self.addCleanup(sql.close)
        sql.executescript("create table clan_applications(applicant_uid,clan_gid,status,updated);"
                          "create table clan_profiles(gid,name);")
        ctx = ExitStack()
        self.addCleanup(ctx.close)
        ctx.enter_context(patch.dict(panel.sessions, {SID:(time.monotonic()+300,None,UID)},clear=True))
        ctx.enter_context(patch.dict(panel.accounts.accounts, {SID:dict(guilds=[[str(GID),g.name,0]])},clear=True))
        ctx.enter_context(patch.multiple(panel.access, restore=lambda *a:None, allowed=lambda i:True,
                                         plan=lambda i:{"name":"Basic"},db=lambda:sql))
        app=web.Application()
        panel.mount(app,host,"example.invalid")
        self.client=TestClient(TestServer(app))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def post(self, payload=None, auth=True, origin="https://example.invalid"):
        async with self.client.post("/api/profile", json={"gid":str(GID), **(payload or {})},
                                    headers={"Origin":origin}, cookies={"__Host-bunker":SID} if auth else {}) as r:
            return r.status, await r.json()

    async def test_real_route_and_racing_clicks(self):
        status, data = await self.post()
        self.assertEqual(status,200)
        p = data["player"]
        self.assertEqual(len(p["themes"]),36)
        request = dict(op="skin", choice="0", rev=p["rev"], today=p["today"])
        responses = await asyncio.gather(self.post(request), self.post(request))
        self.assertEqual(sorted(r[0] for r in responses),[200,409])
        self.assertEqual(self.p["scrap"],100)
        self.assertEqual(self.p["skin"],0)
        self.assertEqual(len(self.p["wallet12"]),1)

    async def test_cross_origin_session_and_scope(self):
        self.assertEqual((await self.post(auth=False))[0],401)
        self.assertEqual((await self.post(origin="https://foreign.invalid"))[0],403)
        self.assertEqual((await self.post({"gid":str(GID+1)}))[0],403)
        p=(await self.post())[1]["player"]
        request = dict(op="skin", choice="0", rev=p["rev"], today=p["today"])
        for extra in (dict(uid=123),dict(price=0),dict(scrap=1500)):
            self.assertEqual((await self.post(dict(request,**extra)))[0],400)
        self.assertEqual((await self.post(dict(request,rev=False)))[0],409)
        self.assertEqual(self.p["scrap"],200)
        del self.people[UID]
        self.assertEqual((await self.post(request))[0],403)

    async def test_module_roles_quarantine_and_lock(self):
        p=(await self.post())[1]["player"]
        request=dict(op="skin", choice="0", rev=p["rev"], today=p["today"])
        async with self.b.lock:
            self.assertEqual((await self.post(request))[0],409)
        self.b.s["action_roles"] = {"equip":["Лидер"],"log":["Лидер"]}
        d=(await self.post())[1]["player"]
        self.assertFalse(d["log"] or d["themes"] or d["wallet"] or d["legacy"])
        self.assertEqual((await self.post(request))[0],409)
        self.b.s.pop("action_roles")
        for field,value in (("ready",False), ("quarantine",{str(UID):True}),
                            ("black",{str(UID):["reason"]}), ("guild",GID+1),
                            ("roles",{}), ("safe_install",True)):
            with patch.dict(self.b.s,{field:value}):
                self.assertIsNone((await self.post())[1]["player"])
                self.assertEqual((await self.post(request))[0],403,field)
        self.assertEqual(self.p["scrap"],200)

    async def test_cross_surface_mission(self):
        i=N(guild=self.g,user=self.m)
        await player_menu.show(self.b,i,["mission"])
        buttons = self.b.reply.await_args.args[2]
        args=next(z.split("|")[0].split(".")[1:] for z in buttons if ".start.msg." in z)
        await player_menu.show(self.b,i,args)
        daily(self.p,time.time())["msg"]=5
        p=(await self.post())[1]["player"]
        self.assertTrue(p["mission"]["ready"])
        await player_menu.show(self.b,i,["mission"])
        args=self.b.reply.await_args.args[2][0].split("|")[0].split(".")[1:]
        status, data=await self.post(dict(op="claim",choice="msg",rev=p["rev"],today=p["today"]))
        self.assertEqual(status,200)
        self.assertEqual(data["stats"]["scrap"],220)
        with self.assertRaises(ValueError):
            await player_menu.show(self.b,i,args)
        self.assertEqual(self.p["scrap"],220)

    async def test_build_and_new_assets(self):
        info=await (await self.client.get("/build-info")).json()
        self.assertTrue(info["complete"],info["mismatched"])
        for f in ("progress.js","progress.css","bnkr_profile.png"):
            async with self.client.get("/ui/"+f+"?v=hud12-12") as r:
                self.assertEqual(r.status,200)
                self.assertEqual(await r.read(),(ROOT/"bunker_ui"/f).read_bytes())


class ProfileArt(unittest.TestCase):
    def test_profile_frames(self):
        art=load()[-1]
        rows=["Статус","Игрок","Голос","Контракты","Участие","Достижения","Турниры",
              "Репутация 42", "★  Ветеран  /  На связи  /  Надёжное плечо"]
        for frame in ("base","signal","polar","gold"):
            result=art.render(0,"Игрок",rows,0,0,None,None,frame)
            with Image.open(io.BytesIO(result)) as gif:
                self.assertEqual(gif.n_frames,24)
                self.assertEqual(gif.size,(960,459))
                gif.seek(23)
                gif.load()
