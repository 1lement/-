"""Offline checks for deployment, guild scope, availability and field operations."""

from unittest.mock import patch, AsyncMock
from types import SimpleNamespace as N
import discord as d
import time, asyncio
from ..cogs import operations as op
from ..core import access as ac
from ..core import health as h
from ..core import dispatch as dispatch


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Ожидался отказ")


async def run(b, g, users, event):
    s = b.s
    new, member, staff, leader = users
    for name in (
        "factory_reset",
        "full_setup",
        "comms_lock",
        "maintenance",
        "activity",
        "unblacklist",
    ):
        assert b.tree.get_command(name)
    for key in ("wipe", "wipeconfirm", "full_setup"):
        for actor in users[:3]:
            reject(lambda: op.guard(b, event(g, actor), key))
        with patch.object(ac, "owner", g.owner.id):
            op.guard(b, event(g, g.owner), key)
    s["maintenance9"] = time.time() + 60
    for who in users[:3]:
        reject(lambda: op.guard(b, event(g, who), "help"))
    op.guard(b, event(g, leader), "help")
    s.pop("maintenance9")
    for name in ("сейф-кодов", "основной-чат", "сдача-фарма"):
        ow = b.chan(g, name).overwrites
        assert (
            g.get_role(s["roles"]["Рекрут"]) not in ow
            and ow[g.get_role(s["roles"]["Основа"])].view_channel
        )
    assert not b.chan(g, "логи").overwrites[g.default_role].view_channel
    assert op.islink("https://steamcommunity.com/profiles/76561198000000000")
    assert not op.islink("https://example.com/id/X")
    record = dict(id="76561198000000000", hours=100, vac=0, game=0)
    with patch.object(op, "steam", AsyncMock(return_value=record)):
        x = ["a", record["id"], "б", "г"]
        await op.application(b, event(g, new), x)
        assert x[1] == "100"
        s["black"] = {record["id"]: True}
        reject(lambda: op.checklist(s, "1", record["id"]))
        s.pop("black")
    e = dict(
        start=time.time() + 300,
        end=time.time() + 500,
        closed=False,
        type="Рейд",
        votes={"1": 0, "2": 0},
        limits=[1, 1, 1, 1],
    )
    op.select(e, "1", 0)
    op.select(e, "1", 0)
    reject(lambda: op.select(e, "2", 0))
    op.select(e, "1", 1)
    op.select(e, "2", 0)
    assert e["squad"] == {"1": 1, "2": 0}
    c = b.chan(g, "Рейд")
    c.edit = AsyncMock()
    target = g.get_role(s["roles"]["Рекрут"])
    s["radio"] = dict(cid=c.id, old={str(target.id): [True, False]})
    g.fetch_channel = AsyncMock(
        return_value=N(
            overwrites={target: d.PermissionOverwrite(speak=False, connect=True)}
        )
    )
    await op.radio_off(b, g)
    restored = c.edit.call_args.kwargs["overwrites"][target]
    assert restored.speak and restored.connect and "radio" not in s
    b.journal.sql.execute("DELETE FROM ops8")
    h.log(b, g, leader.id, "Тарифы", "5 → 10")
    with patch.object(b.journal, "post", AsyncMock()) as post:
        await h.flush(b, g)
        await h.flush(b, g)
        assert post.await_count == 1 and post.call_args.args[2] == "actions"
    calls = []

    async def step(x):
        calls.append(x)

    await asyncio.gather(*(dispatch.send(step, j) for j in range(3)))
    assert calls == [0, 1, 2]
    print(
        "OK · OWNER_ID, техработы, сейф, Steam, ЧС, отряд, возврат связи, журнал, очередь"
    )
