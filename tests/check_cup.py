import logging
import time, io, json
from unittest.mock import AsyncMock
from types import SimpleNamespace as NS
from PIL import Image
from ..cogs import tournament as a
from ..core.engine import Store
from ..core.layout import base


def demo(n):
    c = a.create(
        "17", ["Кубок Бункера", "21.12.2035 20:00", str(n), "30", "До двух побед"], 0
    )
    for j, name in enumerate(
        "Ghost Nova Hunter Alex Demon Blade Viper Max Raven Shadow Spark Ion Storm Titan Dusk Rico".split()[
            :n
        ]
    ):
        a.signup(c, str(j + 1), name, True, 100)
    return c


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Expected rejection")


async def test(b):
    for n in range(2, 17):
        c = demo(n)
        a.start(c, c["players"])
        count = 0
        while c["phase"] == "live":
            c = json.loads(json.dumps(c))
            i, j, p = next(a.matches(c))
            a.win(c, i, j, p[0], "77")
            reject(lambda: a.win(c, i, j, p[1], "77"))
            count += 1
        assert count == n - 1 and c["rounds"][-1][0]
    c = demo(2)
    reject(lambda: a.signup(c, "1", "A", False, 129))
    a.signup(c, "1", "A", False, 130)
    reject(lambda: a.signup(c, "1", "A", True, 131))
    a.start(c, c["players"])
    assert c["phase"] == "short"
    db = Store(":memory:")
    s = db.s
    s["roles"] = {r: i + 10 for i, r in enumerate(base)}
    s["cats"]["УВЕДОМЛЕНИЯ"] = 50
    s["channels"]["турниры"] = 51
    ch = NS(
        id=51,
        category_id=50,
        name=a.channel_name("турниры"),
        type=a.d.ChannelType.text,
        permissions_for=lambda m: m,
        send=AsyncMock(side_effect=[NS(id=100), NS(id=200)]),
        purge=AsyncMock(),
        fetch_message=AsyncMock(),
        get_partial_message=lambda x: NS(edit=AsyncMock()),
    )
    g = NS(me=a.d.Permissions.all(), get_channel=lambda i: ch if i == 51 else NS(id=50))
    assert a.destination(g, s) == (ch, "")
    ch.category_id = 70
    assert a.destination(g, s)[0] is None
    ch.category_id = 50
    g.me.attach_files = False
    assert "Прикреплять" in a.destination(g, s)[1]
    g.me.attach_files = True
    c = s["cup"] = demo(8)
    db.online = set(c["players"])
    await a.sync(g, db, b.buttons)
    await a.sync(g, db, b.buttons)
    assert ch.send.await_count == 1 and not ch.purge.called
    assert ch.send.call_args.kwargs["allowed_mentions"].to_dict()["roles"]
    ch.name = "Кубок клана"
    c["start"] = 1
    ch.send.side_effect = [RuntimeError("test"), NS(id=200)]
    try:
        await a.sync(g, db, b.buttons)
    except RuntimeError:
        logging.debug("Ожидаемое исключение в тесте", exc_info=True)
    assert not ch.purge.called
    await a.sync(g, db, b.buttons)
    await a.sync(g, db, b.buttons)
    assert ch.purge.await_count == 1 and ch.purge.call_args.kwargs["before"].id == 200
    reject(lambda: a.action(c, ["17", "result"], "1", "Ghost", False, 2))
    for stage in ["result", "pair", "confirm", "win"]:
        if stage == "result":
            args = ["17", stage]
        msg, opts = a.action(c, args, "55", "Boss", True, 2)
        if opts:
            args = opts[0].split("|")[0].split(".")[1:]
    assert len(c["history"]) == 1
    assert Image.open(io.BytesIO(a.picture(c))).n_frames == 20
    db.db.close()
    print("OK · tournaments 2–16, cooldown, persistence, failed send, purge, winner")
