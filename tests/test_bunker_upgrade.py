"""Network-free regressions for the clan directory and private developer access."""
import asyncio
import contextlib
import sqlite3
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, patch

import discord
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import bunker_access as a
import bunker_accounts as accounts
import bunker_web as panel
from core.host import Gateway


DEV = "111111111111111111"
GID = "234567890123456789"
OTHER = "234567890123456790"


def bad(fn, error=web.HTTPBadRequest):
    try:
        fn()
    except error:
        return
    raise AssertionError("Expected validation failure")


async def invalid(host, account, data):
    try:
        await a.apply(host, 2, account, data, "bunker.test")
    except web.HTTPBadRequest as exc:
        assert ":" in exc.text
        return
    raise AssertionError("Invalid request accepted")


async def run():
    with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), patch.dict(a.os.environ, BUNKER_DEVELOPER_ID=DEV):
        # Mimic the pre-upgrade clan table, retaining an explicit private profile.
        Path("data").mkdir()
        with sqlite3.connect("data/bunker-access.db") as old:
            old.execute("""CREATE TABLE clan_profiles(gid TEXT PRIMARY KEY,name TEXT,tag TEXT,
                description TEXT,invite_link TEXT,contact_discord TEXT,contact_name TEXT,
                specialization TEXT,member_count INT DEFAULT 0,avg_online INT DEFAULT 0,
                wipe_schedule TEXT,requirements TEXT,social_links TEXT,logo_url TEXT,
                banner_url TEXT,is_public INT DEFAULT 0,created INT,updated INT)""")
            old.execute("INSERT INTO clan_profiles(gid,name,description,is_public) VALUES(?,?,?,0)",
                        (OTHER,"Private","Legacy private card"))
        sender = AsyncMock(return_value=N(id=999))
        get_user = N(send=sender)
        member = N(id=2, bot=False, roles=[], status=discord.Status.online, voice=N(channel=object()))
        guild = N(id=int(GID), name="Discord name", owner_id=2, members=[member], member_count=1)
        host = N(guilds=[], apps={}, intents=N(presences=True),
                 get_guild=lambda i: guild if i == guild.id else None, get_user=lambda i: get_user)
        account = dict(name="Player", guilds=[(int(GID), "Test", True)])
        a.initialize(host)
        assert a.clan_profile_get(OTHER)["description"] == "Legacy private card"
        assert a.clan_profile_get(OTHER)["is_public"] == 0
        good = dict(gid=GID, count=20, invite="discord.gg/test", contact="Player", description="Rust clan and raids")
        for values in [
            {"gid":"bad"}, {"gid":OTHER}, {"count":0}, {"count":5001},
            {"count":True}, {"count":2.5}, {"invite":"https://discord.gg.evil.com/test"},
            {"contact":"a"}, {"description":"short"},
        ]:
            await invalid(host, account, dict(good, **values))
        await invalid(host, dict(account, guilds=[(int(GID),"Test",False)]), good)
        assert a.grant(GID)["status"] == "none"
        await a.apply(host,2,account,good,"bunker.test")
        assert a.grant(GID)["status"] == "pending"
        row=a.db().execute("SELECT * FROM applications WHERE gid=?",(GID,)).fetchone()
        assert row["status"]=="pending" and row["member_count"]==20 and row["dm_message_id"]=="999"
        sent=sender.await_args.kwargs
        assert isinstance(sent["embed"], discord.Embed)
        assert {b.custom_id for b in sent["view"].children}=={f"bdev:decide:{GID}:{x}" for x in a.DM_PRESETS}
        assert a.admin(host,{}, {}, {})["counts"]["pending"]==1
        bad(lambda:a.dm_decide(host,2,GID,"30",999),web.HTTPForbidden)
        bad(lambda:a.dm_decide(host,DEV,GID,"30",998))
        # Actual gateway handler, with the Discord transport replaced by a mock.
        interaction=N(data={"custom_id":f"bdev:decide:{GID}:30"},user=N(id=int(DEV)),
                      guild_id=None,message=N(id=999,embeds=[sent["embed"]]),
                      response=N(edit_message=AsyncMock(),send_message=AsyncMock()))
        await Gateway.on_interaction(host,interaction)
        interaction.response.edit_message.assert_awaited_once()
        assert a.grant(GID)["status"]=="active"
        bad(lambda:a.dm_decide(host,DEV,GID,"30",999))
        assert a.db().execute("SELECT status FROM applications WHERE gid=?",(GID,)).fetchone()[0]=="active"
        for days in (30,60,90,180,365,17):
            previous=a.grant(GID)
            result=a.decide(host,dict(gid=GID,status="active",days=days,updated=previous["updated"]))
            assert result["expires"]==previous["expires"]+days*86400
        previous=a.grant(GID)
        result=a.decide(host,dict(gid=GID,status="active",days=0,updated=previous["updated"]))
        assert result["expires"]==0
        app=N(s={"roles":{},"users":{"2":{"sec":7200}}},access8=N(blocked=set()))
        host.apps[int(GID)]=app
        a.admin(host,dict(op="plan",gid=GID,updated=result["updated"],plan="Basic",disabled=["voice"]),{}, {})
        assert app.access8.blocked=={"core","cups","music","voice","automation"}
        assert a.grant(GID)["expires"]==0
        a.clan_profile_save(GID,"2",dict(name="Custom clan",tag="TAG",description="Test clan",recruiting=True),host)
        profile=a.clan_profile_get(GID)
        assert profile["is_public"]==1 and profile["name"]=="Custom clan"
        assert profile["voice_hours"]==2 and profile["online_count"]==1
        assert profile["roster_summary"]["Лидер"]==1
        with patch.object(a.time,"monotonic",side_effect=[100,115]):
            a.clan_sync_profile(host,GID)
            a.clan_sync_profile(host,GID)
        assert a.clan_profile_get(GID)["voice_hours"]>2
        assert [x["gid"] for x in a.clan_top_active(host,search="tag",recruiting=True)]==[GID]
        assert a.clan_top_active(host,search="private")==[]
        a.clan_profile_save(OTHER,"3",dict(name="Second",tag="OLD",description="Other",recruiting=False,member_count=20,is_public=True))
        assert [x["gid"] for x in a.clan_top_active(host,sort="members")]==[OTHER,GID]
        assert [x["gid"] for x in a.clan_top_active(host,sort="online")]==[GID,OTHER]
        assert len(a.clan_top_active(host,recruiting=True))==1
        a.clan_profile_save(OTHER,"3",dict(name="Second",description="Other",is_public=False))
        assert len(a.clan_top_active(host))==1
        # Direct developer page/API require the exact OAuth ID (not superadmins).
        app=web.Application()
        panel.mount(app,host,"bunker.test")
        origin={"Origin":"https://bunker.test"}
        async with TestClient(TestServer(app)) as client:
            assert (await client.get("/developer")).status==403
            assert (await client.post("/api/developer",json={},headers=origin)).status==403
            assert (await client.get("/clan-top")).status==200
            response=await client.get("/api/clan-top?search=tag&recruiting=1&sort=voice")
            assert response.status==200 and len(await response.json())==1
            response=await client.post("/api/clan-profile",json={"op":"get","gid":GID},headers=origin)
            assert response.status==200 and "contact_name" not in await response.json()
            assert (await client.post("/api/clan-profile",json={"op":"get","gid":OTHER},headers=origin)).status==403
            a.persist("dev-session",DEV,dict(name="Developer",guilds=[]))
            auth=origin|{"Cookie":panel.cookie+"=dev-session"}
            assert (await client.get("/developer",headers=auth)).status==200
            response=await client.post("/api/developer",json={},headers=auth)
            assert response.status==200 and (await response.json())["web_metrics"]["views_total"]>=2
        # Closed DMs must not roll back a submitted request.
        host.get_user=lambda i:N(send=AsyncMock(side_effect=discord.Forbidden(N(status=403,reason="Forbidden"),"closed")))
        account["guilds"].append((int(OTHER),"Test 2",True))
        assert (await a.apply(host,2,account,dict(good,gid=OTHER),"bunker.test"))["ok"]
        assert a.grant(OTHER)["status"]=="pending"
        a.dm_decide(host,DEV,OTHER,"reject")
        assert a.grant(OTHER)["status"]=="none"
        assert not a.db().execute("SELECT 1 FROM applications WHERE gid=?",(OTHER,)).fetchone()
        a.initialize(host)
        archived=a.db().execute("SELECT * FROM application_archive WHERE gid=?",(OTHER,)).fetchone()
        assert archived["actor"]==DEV and archived["reason"] and archived["snapshot"]
        await invalid(host,account,dict(good,gid=OTHER))
        assert a.activate_basic(N(id=int(OTHER),name="Free"))
        assert a.plan(OTHER)["name"]=="Basic"
        host.guilds=[guild]
        cards=a.admin(host,{}, {}, {})["records"]
        assert [x["name"] for x in cards if x.get("connected")]==["Discord name"]
        a.web_metric("oauth")
        assert a.web_stats()["oauth_total"]==1
        a.db().close()
        a.DB=None
        # Reopening an already migrated database is safe.
        assert a.clan_profile_get(GID)["name"]=="Custom clan"
        assert a.db().execute("PRAGMA quick_check").fetchone()[0]=="ok"
        a.db().close()
        a.DB=None
        panel.sessions.clear()
        accounts.accounts.clear()
        a._voice_samples.clear()
        print("OK · safe migrations, request validation, DM decision, access presets, tariff, public clan API, developer ACL, metrics")


if __name__=="__main__":
    asyncio.run(run())
