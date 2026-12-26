import logging
import os, time, tempfile, asyncio
from types import SimpleNamespace as N
from unittest.mock import Mock, AsyncMock, patch
from ..cogs import assistant as core74
from ..cogs import mod as mod74
from ..cogs import live as live74
from .. import install as install74
import discord as d
from ..core.engine import Store
from ..core.journal import Journal
from ..tests.simulate import Guild, Node


async def test(b):
    for cmd in (
        "ai",
        "clear",
        "moderation",
        "history",
        "case",
        "ban",
        "mute",
        "reinstall",
        "setup",
    ):
        assert b.tree.get_command(cmd)
    for k in b.forms:
        assert all(len(label) <= 45 for label in b.forms[k]), (k, b.forms[k])
    z = {"at": 100}
    assert core74.decision(z, 699) == "" and core74.decision(z, 700) == "warn"
    z.update(warning=700)
    assert core74.decision(z, 4000) == "last" and core74.decision(z, 4300) == "delete"
    core74.active(z)
    assert not core74.decision(z, z["at"] + 599)
    db = Store(":memory:")
    s = db.s
    g = Guild()
    await b.setup(g, db)
    s.update(ready=True)
    g.me.id = 1
    g.me.top_role = 100
    owner = N(
        bot=False, id=g.owner_id, guild=g, display_name="Owner", roles=[], top_role=101
    )
    user = N(
        id=2,
        guild=g,
        display_name="Alex",
        bot=False,
        roles=[],
        guild_permissions=d.Permissions.none(),
        top_role=5,
        timeout=AsyncMock(),
        is_timed_out=lambda: False,
        send=AsyncMock(),
    )
    g.members = [owner, user]
    j = Journal(b.bot, db, b.buttons, ":memory:")
    db.journal = j
    i = N(user=owner, guild=g, followup=N(send=AsyncMock()))
    with (
        patch.object(b, "s", s),
        patch.object(b, "db", db),
        patch.object(b, "journal", j),
    ):
        b.roster(g)
        assert mod74.allowed(s, owner, "mute", user) and not mod74.allowed(
            s, user, "mute", owner
        )
        await mod74.prompt(b, i, 2, "mute", "Причина", 10)
        token = (
            i.followup.send.await_args.kwargs["view"]
            .children[0]
            .custom_id.split(".")[-1]
        )
        await mod74.run(b, i, "mdconfirm", [token], [])
        assert user.timeout.await_count == 1 and mod74.reputation(s, 2) == 90
        try:
            mod74.take(i, token)
        except ValueError:
            logging.debug("Ожидаемое исключение в тесте", exc_info=True)
        else:
            raise AssertionError
        first = next(iter(s["discipline"].values()))
        first["end"] = 1
        await mod74.tick(b, g)
        assert not first["active"]
        key = db.create("Антирейд", 100, 60, 99, False, 100)
        db.finish(key, 170, True)
        card, buttons = b.eventcard(key, s["events"][key])
        assert (
            "ОТМЕНЕНА" in card[1]
            and len(buttons) == 1
            and not s["events"][key]["result"]
        )
        c = Node(837, "Приват")
        c.members = [user]
        s["rooms"]["837"] = dict(owner="2")
        with patch.object(j, "post", AsyncMock(return_value=N(id=89))) as post:
            live74.room(b, c, "Создана")
            await live74.flush(b, g)
            live74.room(b, c, "Закрыта")
            s["rooms"].pop("837")
            with patch.object(live74, "now", return_value=int(time.time()) + 5):
                await live74.flush(b, g)
            assert post.await_count == 2 and post.await_args.kwargs["previous"] == 89
        m = N(
            pinned=True,
            is_system=lambda: False,
            author=user,
            guild=g,
            attachments=[],
            mentions=[],
            content="hello",
        )
        assert not mod74.match(m, None, "все", "")
        m.pinned = False
        assert mod74.match(m, None, "все", "")
        for obj in g.objs.values():
            obj.delete = AsyncMock()
        g.rules_channel = g.public_updates_channel = None
        for rid in s["roles"].values():
            r = g.get_role(rid)
            r.is_default = lambda: False
            r.is_assignable = lambda: True
            r.managed = False

        class Category(Node):
            """Model for the category fixture."""

        for cid in s["cats"].values():
            g.get_channel(cid).__class__ = Category
        with patch.object(install74.d, "CategoryChannel", Category):
            plan = install74.inventory(s, g)
            assert sum(row[0] == "category" for row in plan) == 13
            await install74.execute(b, i, "wipe")
            code = install74.pending[(g.id, i.user.id)][1]
            try:
                await install74.execute(b, i, "wipeconfirm", [code], ["wrong"])
            except ValueError:
                logging.debug("Ожидаемое исключение в тесте", exc_info=True)
            else:
                raise AssertionError
        text = Mock(spec=d.TextChannel)
        text.id = 9000
        text.mention = "#chat"
        text.permissions_for = lambda _: d.Permissions.all()
        text.delete_messages = AsyncMock()

        async def sample(**kwargs):
            for n in range(12):
                yield N(
                    id=100 + n,
                    pinned=n == 0,
                    is_system=lambda: False,
                    author=user,
                    guild=g,
                    attachments=[],
                    mentions=[],
                    content="message",
                    created_at=d.utils.utcnow(),
                )

        text.history = sample
        i.channel = text
        i.channel_id = text.id
        i.response = N(defer=AsyncMock())
        await b.tree.get_command("clear").callback(i, 10)
        assert not text.delete_messages.called
        token = (
            i.followup.send.call_args.kwargs["view"]
            .children[0]
            .custom_id.split(".")[-1]
        )
        await mod74.run(b, i, "clearok", [token], [])
        assert [msg.id for msg in text.delete_messages.await_args.args[0]] == list(
            range(101, 111)
        )
        g.roles = []

        async def empty(**kwargs):
            if False:
                yield

        g.get_channel(s["channels"]["вступить-в-клан"]).history = empty
        original = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            try:
                os.chdir(td)
                with patch.object(b, "publish", AsyncMock()):

                    async def publish(c, name, *args):
                        s["panels"][name] = dict(id=123)

                    b.publish.side_effect = publish
                    await install74.execute(b, i, "upgrade")
                assert (
                    len(list(install74.Path("data").glob("snapshot-*/server.json")))
                    == 1
                )
            finally:
                os.chdir(original)
        mid = s["channels"]["мейн"]
        assert mid not in {row[1] for row in plan}
        try:
            await install74.execute(b, N(guild=g, user=user), "wipe")
        except ValueError:
            logging.debug("Ожидаемое исключение в тесте", exc_info=True)
        else:
            raise AssertionError
        assert all(not obj.delete.called for obj in g.objs.values())
        for cid in s["channels"].values():
            ch = g.get_channel(cid)
            ch.overwrites = {}
        n = len(g.objs)
        await install74.reconcile(b, g)
        await b.setup(g, db)
        await install74.reconcile(b, g)
        assert len(g.objs) == n and s["version"] == "8.0" and s["discipline"]
        entry = g.get_channel(plan[1][1])
        entry.delete.side_effect = [RuntimeError("test"), None]
        try:
            await install74.reset(b, g, plan)
        except RuntimeError:
            logging.debug("Ожидаемое исключение в тесте", exc_info=True)
        else:
            raise AssertionError
        assert not s["ready"] and s["rebuild"][0][1] == entry.id
        await install74.reset(b, g, s["rebuild"])
        assert not s["users"] and not s["roles"] and s["channels"] == {"мейн": mid}
        assert not g.get_channel(mid).delete.called
    j.sql.close()
    db.db.close()
    print(
        "OK · CORE timer / clear / hierarchy / duplicate actions / room edit / upgrade x2 / interrupted reset"
    )
