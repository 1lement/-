import asyncio
import contextlib
import importlib
import tempfile
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, patch

import discord as d
from aiohttp import web
import bunker_panel_studio as studio
from core.host import Gateway, package


async def run():
    package("hqfixture")
    guild = importlib.import_module("clan_hqfixture.tests.simulate").Guild()
    event = importlib.import_module("clan_hqfixture.tests.suite").event
    guild.roles = guild.categories = []
    with tempfile.TemporaryDirectory() as td, contextlib.chdir(td):
        host = Gateway()
        b = host.mount(guild, Path("data"))
        b.dispatch.delay = 0
        await b.setup(guild, b.db)
        owner = N(id=77, roles=[], guild=guild, bot=False, display_name="Owner")
        guild.members.append(owner)
        first = event(guild, owner)
        first.type = d.InteractionType.application_command
        first.data = {"name":"setup"}
        async def cold_start(g):
            first.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
            return b
        with patch("bunker_access.allowed", return_value=True), patch("bunker_access.command"), \
                patch.object(host, "ensure", cold_start), patch.object(type(host.tree), "_call", AsyncMock()):
            await host.tree._call(first)
        first.response.defer.reset_mock()
        first.response.type = d.InteractionResponseType.deferred_channel_message
        await b.handle(first, "setup")
        first.response.defer.assert_not_awaited()
        assert "/servers" in first.followup.send.call_args.args[0]
        assert first.followup.send.call_args.kwargs["ephemeral"]
        log = event(guild, owner)
        await b.handle(log, "journal.export")
        assert log.followup.send.call_args.kwargs["file"].filename.endswith(".txt")
        items = next(items for key, _, items in b.panels(guild) if key == "управление")
        with patch.object(studio.access,"plan",return_value={"name":"Pro"}), patch.object(studio.access,"allowed",return_value=True):
            async def edit(op, rev, value=None):
                return await studio.handle(b,guild,77,dict(key="управление",op=op,rev=rev,value=value))
            meta=await edit("read",0)
            for name,(_,keys) in meta["panels"].items():
                assert keys==list(meta["defaults"][name])
            assert meta["channels"]["управление"]["name"]
            options=dict(hidden=["review"],headings={"help":"Помощь"},order=["lookup","desk"])
            saved=await edit("save",meta["rev"],options)
            style=saved["settings"]["управление"]
            _,actions=studio.apply_style((1,"Test",[]),items,style)
            menus=b.hq_view(actions,style["headings"]).children
            assert menus[-1].placeholder=="Помощь"
            assert [o.value for o in menus[3].options][:2]==["lookup","desk"]
            assert all(o.value!="review" for o in menus[3].options)
            for invalid in [dict(hidden=["alarm"]),dict(hidden=["refresh"]),dict(hidden=["fake"]),dict(headings={"fake":"x"})]:
                try:
                    await edit("save",saved["rev"],invalid)
                except web.HTTPBadRequest:
                    pass
                else:
                    raise AssertionError(invalid)
            try:
                await edit("reset",meta["rev"])
            except web.HTTPConflict:
                pass
            else:
                raise AssertionError("stale revision accepted")
            reset=await edit("reset",saved["rev"])
            assert "управление" not in reset["settings"]
            restored=await edit("undo",reset["rev"])
            assert restored["settings"]["управление"]==style
        view = b.hq_view(items)
        assert len(view.children) == 6 and view.children[0].custom_id == "b7:alarm"
        assert [x.custom_id for x in view.children[1:3]] == ["b7:comms_lock.mute", "b7:comms_lock.unmute"]
        assert sorted(o.value for v in view.children[3:] for o in v.options) == sorted(
            item.split("|")[0] for item in items if not item.startswith("alarm|"))
        assert b.tree.get_command("raid")
        def request(uid, roles):
            user = N(id=uid, roles=roles, guild=guild, bot=False, display_name=str(uid))
            guild.members.append(user)
            i = event(guild, user)
            i.type = d.InteractionType.application_command
            i.data = {"name": "raid"}
            return i
        raid = b.tree.get_command("raid").callback
        await raid(request(9, []))
        assert not b.s["events"]
        denied = event(guild, guild.members[-1])
        await b.handle(denied, "journal.export")
        assert all("file" not in call.kwargs for call in denied.followup.send.call_args_list)
        role = guild.get_role(b.s["roles"]["Основа"])
        with patch.object(b, "file", AsyncMock(return_value=None)):
            await asyncio.gather(raid(request(10, [role])), raid(request(11, [role])))
        assert len(b.s["events"]) == 1, b.s["events"]
        key, alarm = next(iter(b.s["events"].items()))
        assert alarm["type"] == "Антирейд" and len(b.eventcard(key, alarm)[1]) == 5
        channel = b.chan(guild, "сборы")
        channel.send.assert_awaited_once()
        assert f"<@&{role.id}>" in channel.send.call_args.args[0]
        alarm["size"] = 1
        for uid in ("10", "11"):
            b.db.vote(key, uid, 0, alarm["start"])
            assert alarm["votes"][uid] == 0
            alarm["seconds"][uid] = 3600
        with patch.object(b.db, "pay") as pay:
            b.db.finish(key, alarm["end"])
            pay.assert_not_called()
        msg = N(channel=channel, id=22, pinned=False, pin=AsyncMock(side_effect=TimeoutError))
        channel.guild = guild
        channel.permissions_for = lambda _: d.Permissions.none()
        await b.community.pin(b, channel, msg)
        msg.pin.assert_not_awaited()
        channel.permissions_for = lambda _: d.Permissions.all()
        await b.community.pin(b, channel, msg)
        msg.pin.assert_awaited_once()
        await host.close()


if __name__ == "__main__":
    asyncio.run(run())
