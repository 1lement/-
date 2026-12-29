"""Offline tests for complaint validation, native admin close and voice sessions."""
import asyncio
import importlib
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, Mock, patch
import discord as d
from core.host import package


def check(ok, text="Denied"):
    if not ok:
        raise ValueError(text)


def rejected(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Unexpected permission or invalid content")


async def run():
    package("supportvoice12")
    sp = importlib.import_module("clan_supportvoice12.cogs.support")
    op = importlib.import_module("clan_supportvoice12.cogs.operations")
    ac = importlib.import_module("clan_supportvoice12.core.access")
    from importlib import import_module
    event = import_module("clan_supportvoice12.tests.suite").event
    members = {}
    g = N(id=10, owner_id=11, get_member=members.get, afk_channel=None,
          me=N(top_role=100))
    c = N(id=20, name="Рейд", guild=g, members=[], permissions_for=lambda _: d.Permissions(mute_members=True))
    def person(uid, roles=(), native=False, muted=False):
        m = N(id=uid, guild=g, bot=False, roles=[N(id=r, managed=False) for r in roles],
              top_role=10, voice=N(channel=c,mute=muted), display_name=str(uid),
              guild_permissions=d.Permissions(administrator=native))
        async def edit(**kw):
            m.voice.mute=kw["mute"]
        m.edit=AsyncMock(side_effect=edit)
        members[uid]=m
        c.members.append(m)
        return m
    owner=person(11)
    caller=person(12,[32])
    senior=person(13,[33])
    user=person(14)
    pre_muted=person(15,muted=True)
    operator=person(16,[34])
    protected=person(17,[35])
    native=person(18,native=True)
    s=dict(guild=10,roles={"Рейд-лидер":32,"Офицер":33},radio_settings={
        "minutes":5,"operators":["34"],"protected":["35"]})
    b=N(s=s,check=check,db=N(save=Mock(),uid=Mock(side_effect=range(1,100))),
        reply=AsyncMock(),journal=N(emit=Mock()),buttons=lambda *pairs: N(
            children=[N(custom_id="b7:"+x.split("|")[0]) for x in pairs]))
    assert ac.radio_operator(s,owner) and ac.radio_operator(s,caller)
    assert ac.radio_operator(s,operator) and not ac.radio_operator(s,user)
    for msg in ("123","123 456 789","аааааааааа","test test test","asdf qwerty"):
        assert not sp.complaint_text(msg), msg
    assert sp.complaint_text("Игрок оскорблял участников")
    rejected(lambda: sp.new_case(b,user,"anon",["123"]))
    num,z=sp.new_case(b,native,"anon",["Игрок нарушает правила"])
    assert not sp.allowed(b,native,z) and sp.discord_admin(b,native)
    with patch.object(sp.health,"log"):
        i=event(g,native)
        await sp.route(b,i,["stateask",num,"5"],None)
        key=i.followup.send.call_args.kwargs["view"].children[0].custom_id
        await sp.route(b,event(g,native),key[3:].split(".")[1:],None)
        assert z["state"]==5 and z["log"][-1][1]==native.id
    rejected(lambda: sp.new_case(b,native,"anon",["Другая проблема с участником"]))
    rejected(lambda: sp.new_case(b,native,"report",["Другая проблема с участником"],user))
    z["created"]-=901
    sp.new_case(b,native,"anon",["Другая проблема с участником"])
    with patch.object(op.d,"VoiceChannel",N):
        await op.comms(b,event(g,caller),"mute")
        assert user.voice.mute and operator.voice.mute and pre_muted.voice.mute
        assert not any(m.voice.mute for m in (owner,caller,senior,protected,native))
        assert s["radio"]["muted"]==["14","16"]
        await op.comms(b,event(g,caller),"unmute")
        assert not user.voice.mute and not operator.voice.mute and pre_muted.voice.mute
        assert "radio" not in s and not s["radio_release"]
        await op.comms(b,event(g,operator),"mute")
        moving=N(id=21)
        user.voice.channel=moving
        await op.voice(b,user,N(channel=c),N(channel=moving))
        assert not user.voice.mute
        await op.radio_off(b,g)
        assert not s.get("radio")
    print("Support and voice control: OK")


if __name__=="__main__":
    asyncio.run(run())
