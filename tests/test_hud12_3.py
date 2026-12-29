"""Network-free regressions for manual wipe publication and catalogue consent."""
import asyncio
import contextlib
import io
import tempfile
import time
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, Mock, patch

import discord
from aiohttp import web
from PIL import Image

import bunker_access as access
import bunker_center
import bunker_wipe_publish as publication
import bunker_network


async def rejected(call, error=web.HTTPBadRequest):
    try:
        await call()
    except error:
        return
    raise AssertionError("Rejected request was accepted")


async def run():
    gid = 123456789012345678
    uid = 123456789012345679
    member_id = 123456789012345680
    channel_id = 123456789012345681
    wipe = int(time.time()) + 3600
    with tempfile.TemporaryDirectory() as td, contextlib.chdir(td), \
            patch.object(access, "DB", None), patch.object(access, "allowed", return_value=True), \
            patch.object(access, "plan", return_value={"disabled": []}), patch.object(bunker_center, "enabled", return_value=True):
        perms = discord.Permissions.all()
        owner = N(id=uid, bot=False, roles=[], display_name="Owner", voice=None, status="online")
        member = N(id=member_id, bot=False, roles=[], display_name="Member", voice=None, status="online")
        members = [owner, member]
        guild = N(id=gid, name="Test Clan", owner_id=uid, me=N(id=777), members=members, member_count=2,
                  get_member=lambda i: next((m for m in members if m.id == i), None))
        owner.guild = member.guild = guild
        hook = N(id=555, name=publication.HOOK_NAME, user=guild.me,
                 send=AsyncMock(return_value=N(id=999)),
                 edit_message=AsyncMock(return_value=N(id=999)))
        foreign = N(id=556, name=publication.HOOK_NAME, user=N(id=123),
                    send=AsyncMock())
        ch = N(id=channel_id, name="вайпы", type=discord.ChannelType.text, guild=guild,
               permissions_for=lambda _: perms, webhooks=AsyncMock(return_value=[foreign, hook]),
               create_webhook=AsyncMock(return_value=hook), send=AsyncMock())
        guild.get_channel = lambda i: ch if i == channel_id else None
        b = N(s=dict(guild=gid, ready=True, channels={"вайпы": channel_id}, roles={},
                     plus={"wipe": wipe}, revision08=1, plan08={"server": "Rust Main", "description": "Подготовка"}),
              access8=N(level=lambda _s, m: 3 if m.id == uid else 1),
              health8=N(log=Mock()), db=N(save=Mock()))
        request = dict(op="publish", wipe=wipe, revision=1, channel=str(channel_id), confirm=True,
                       note="Готовимся @everyone")
        assert bunker_network.readiness_for(guild, b, uid, {})["publication"]["ready"]
        assert "publication" not in bunker_network.readiness_for(guild, b, member_id, {})
        await rejected(lambda: publication.publish(b, guild, member_id, request), web.HTTPForbidden)
        await rejected(lambda: publication.publish(b, guild, uid, dict(request, revision=0)))
        await rejected(lambda: publication.publish(b, guild, uid, dict(request, confirm=False)))
        await rejected(lambda: publication.publish(b, guild, uid, dict(request, channel="10")))
        perms.manage_webhooks = False
        await rejected(lambda: publication.publish(b, guild, uid, request))
        perms.manage_webhooks = True
        hook.send.assert_not_awaited()
        # A regular plan read is side-effect free, and a real animated card is sent only on confirmation.
        result = await publication.publish(b, guild, uid, request)
        assert result["tracked"] and result["message"] == "999"
        hook.send.assert_awaited_once()
        foreign.send.assert_not_awaited()
        ch.send.assert_not_awaited()
        sent = hook.send.await_args.kwargs
        assert not sent["allowed_mentions"].to_dict()["parse"]
        assert sent["embed"].image.url == "attachment://wipe.gif"
        picture = Image.open(io.BytesIO(sent["file"].fp.getvalue()))
        assert picture.format == "GIF" and picture.n_frames > 1
        assert "Rust Main" in sent["embed"].description
        b.s["revision08"] = 2
        await publication.publish(b, guild, uid, dict(request, revision=2))
        hook.send.assert_awaited_once()
        hook.edit_message.assert_awaited_once()
        assert hook.edit_message.await_args.args == (999,)
        assert publication.publication_status(b, guild, wipe)["last"]["revision"] == 2
        assert not b._wipe_publishing
        # An automatically seeded profile stays private; an explicitly saved public
        # profile appears in the catalogue immediately, even if Discord cache disappears.
        b.s["clan"] = {"name": "Initial", "tag": "OLD", "age": 18, "hours": 1000}
        host = N(apps={gid: b}, guilds=[guild], get_guild=lambda i: guild if i == gid else None,
                 intents=N(presences=True))
        access.clan_auto_add(host, str(gid), guild.name)
        access.clan_sync_profile(host, str(gid), sample=False)
        assert not access.clan_top_active(host)
        first = access.clan_profile_get(gid)
        rev = access.clan_revision(first)
        access.clan_sync_profile(host, str(gid))
        assert access.clan_revision(access.clan_profile_get(gid)) == rev
        result = access.clan_profile_save(str(gid), str(uid), dict(name="Public Clan", tag="PC",
                                         description="Описание", is_public=True, recruiting=True), host)
        assert result["is_public"]
        rows = access.clan_top_active(host, search="PC")
        assert len(rows) == 1 and rows[0]["name"] == "Public Clan"
        assert access.clan_top_active(None)[0]["gid"] == str(gid)
        access.clan_profile_save(str(gid), str(uid), dict(name="Public Clan", tag="PC", is_public=False), host)
        assert not access.clan_top_active(host)
        access.DB.close()
    print("OK · manual webhook, GIF, stale plan, guild scope, no pings, edit in place, public directory and private draft")


if __name__ == "__main__":
    asyncio.run(run())
