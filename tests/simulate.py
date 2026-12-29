from types import SimpleNamespace as NS
from ..cogs import runtime as b
from unittest.mock import AsyncMock


class Node:
    def __init__(self, id, name):
        self.id = id
        self.name = name
        self.mention = f"<#{id}>"
        self.send = AsyncMock(return_value=NS(id=888))
        self.edit = AsyncMock()
        self.delete = AsyncMock()

    def get_partial_message(self, mid):
        return self


class Guild:
    def __init__(self):
        self.id = 7
        self.name = "Test guild"
        self.features = ["COMMUNITY"]
        self.default_role = Node(0, "everyone")
        self.me = Node(1, "bot")
        self.me.guild_permissions = b.d.Permissions.all()
        self.objs = {}
        self.text_channels = []
        self.members = []
        self.channels = []
        self.owner_id = 77

    async def create(self, name, **kw):
        node = Node(100 + len(self.objs), name)
        node.permissions = b.d.Permissions.none()
        node.guild = self
        node.category_id = getattr(kw.get("category"), "id", None)
        node.permissions_for = lambda r: b.d.Permissions.none()
        node.overwrites = kw.get("overwrites", {})
        node.members = []
        self.objs[node.id] = node
        return node

    create_role = create_category = create_voice_channel = create_text_channel = (
        create_forum
    ) = create

    def get_channel(self, id):
        return self.objs.get(id)

    get_role = get_channel

    def get_member(self, id):
        return next((m for m in self.members if m.id == id), None)


async def simulation():
    g = Guild()
    before = b.db, b.s
    b.db = b.Store(":memory:")
    b.s = b.db.s
    try:
        await b.setup(g, b.db)
        n = len(g.objs)
        await b.setup(g, b.db)
        assert (
            len(g.objs) == n
            and len(b.s["channels"]) == 32
            and "вайпы" in b.s["channels"]
            and "обновления" not in b.s["channels"]
            and "статистика" not in b.s["channels"]
            and len(b.s["cats"]) == 13
        )
        user = NS(id=77, bot=False, guild=g, display_name="ALEX", mention="<@77>")
        g.members.append(user)
        i = NS(guild=g, user=user, followup=NS(send=AsyncMock()))
        await b.act(i, "alarm", [], [])
        key = next(iter(b.s["events"]))
        c = b.chan(g, "сборы")
        assert c.send.await_count == 1 and not b.chan(g, "мейн").send.called
        await b.act(i, "vote", [key, "0"], [])
        await b.act(i, "vote", [key, "1"], [])
        await b.act(i, "stop", [key], [])
        assert c.delete.await_count == 1 and not b.chan(g, "мейн").send.called
        assert b.s["events"][key]["closed"] and b.s["events"][key]["votes"]["77"] == 1
        b.db.pay("77", "Уровень", 10, 375)
        assert b.s["queue"][0]["rank"] == 1
        await b.publish(b.chan(g, "рейтинг"), "рейтинг", b.board(g), b.boardbuttons())
        b.db.pay("77", "Уровень", 10, 1000)
        await b.publish(b.chan(g, "рейтинг"), "рейтинг", b.board(g), b.boardbuttons())
        assert b.chan(g, "рейтинг").edit.called
        await b.demo(g)
        await b.demo(g)
        assert b.chan(g, "консоль").send.await_count == 1
        console = b.chan(g, "консоль")
        assert not console.send.call_args.kwargs["allowed_mentions"].to_dict()["parse"]
        q = b.s["queue"][0]
        await b.announce_level(g, console, q)
        await b.announce_level(g, console, q)
        assert console.send.await_count == 2
        call = console.send.call_args
        assert "<@77>" in call.args[0]
        perms = call.kwargs["allowed_mentions"].to_dict()
        assert perms["users"] == [77] and not perms["parse"]
        card, keys = next(
            (card, keys) for name, card, keys in b.panels(g) if name == "устав"
        )
        assert not keys
        await b.publish(b.chan(g, "устав"), "устав", card, ["rules|Правила начислений"])
        await b.publish(b.chan(g, "устав"), "устав", card, keys)
        assert not b.chan(g, "устав").edit.call_args.kwargs["view"].children
        await b.act(i, "top", ["bp", "0"], [])
        assert "b7:rules" in [
            x.custom_id for x in i.followup.send.call_args.kwargs["view"].children
        ]
        user.voice = None
        from datetime import datetime

        when = datetime.fromtimestamp(b.time.time() + 90000, b.MSK).strftime(
            "%d.%m.%Y %H:%M"
        )
        await b.act(
            i, "create", ["Собрание"], ["Планы на вайп", when, "45", "20", "да"]
        )
        key = list(b.s["events"])[-1]
        e = b.s["events"][key]
        assert e["room"] == "База" and e["reason"] in b.eventcard(key, e)[0][2]
        e["invited"].clear()
        await b.act(i, "vote", [key, "0"], [])
        assert e["votes"]["77"] == 0
        e["seconds"]["77"] = 1800
        b.db.finish(key, e["end"])
        assert e["result"]["77"] == 25
        for opt in ["bp", "xp", "sec", "contracts", "raids"]:
            await b.act(i, "top", [opt, "0"], [])
        await b.act(i, "place", [], [])
        b.db.user("77")["scrap"] = 500
        await b.act(i, "preview", ["35"], [])
        assert b.db.user("77")["scrap"] == 500
        for _ in range(2):
            await b.act(i, "equip", ["35"], [])
        assert b.db.user("77")["scrap"] == 250
        room = NS(id=88, voice_states={77: 1}, members=[], delete=AsyncMock())
        r = {"owner": "77", "empty": 1}
        b.s["rooms"]["88"] = r
        from unittest.mock import patch

        with (
            patch.object(b, "roomview", AsyncMock()),
            patch.object(b.bot, "is_ready", return_value=True),
        ):
            await b.maintain(room, r, 100)
            assert "empty" not in r and not room.delete.called
            room.voice_states = {}
            await b.maintain(room, r, 101)
            await b.maintain(room, r, 130)
            assert not room.delete.called
            await b.maintain(room, r, 131)
            assert room.delete.called and "88" not in b.s["rooms"]
        assert "5 600" in b.raid.calc(1, 1)[2][1]
        assert b.music.query("трек") == "ytsearch1:трек"
        print("OK · demo / meeting / vote / tabs / skins / private / calculator")
        print("OK · setup x2 / anti-raid / leaderboard")
    finally:
        b.db.db.close()
        b.db, b.s = before
