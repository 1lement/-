"""Offline regression checks for event closure and user-facing replies."""

import time, tempfile, logging, json
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch
from types import SimpleNamespace as N
from ..cogs import events as events76
from ..core import errors as answers76
from ..tests.simulate import Guild, Node


async def test(b):
    before = b.db, b.s, b.last
    old = logging.root.manager.disable
    with tempfile.TemporaryDirectory() as td:
        g = Guild()
        path = Path(td) / "state.db"
        b.db = db = b.Store(path)
        b.s = s = db.s
        try:
            await b.setup(g, db)
            s["ready"] = True
            rank = N(id=100, send=AsyncMock(), get_partial_message=Mock(return_value=N(edit=AsyncMock())))
            msg = N(author=g.me, components=[N(children=[N(custom_id="b7:stats9.7")])], delete=AsyncMock())
            legacy = N(fetch_message=AsyncMock(return_value=msg))
            s["panels"].update(week76={"id": 123, "sig": "weekly"}, статистика={"id": 456})
            with patch.object(b, "chan", side_effect=lambda g, k: rank if k == "рейтинг" else legacy), patch.object(b, "file", AsyncMock(return_value=object())):
                await events76.report(b, g)
                db.save()
                s["panels"] = json.loads(json.dumps(s["panels"]))
                await events76.report(b, g)
                rank.get_partial_message.assert_called_once_with(123)
                msg.delete.assert_awaited_once()
                rank.send.assert_not_awaited()
                view = rank.get_partial_message.return_value.edit.await_args.kwargs["view"]
                assert [v.label for v in view.children] == ["7 дней", "30 дней", "Сезон"]
            s["panels"].pop("week76")
            role = g.get_role(s["roles"]["Основа"])

            class Member(N):
                __hash__ = object.__hash__

            def player(uid, roles):
                return Member(
                    id=uid,
                    bot=False,
                    guild=g,
                    display_name=f"Игрок {uid}",
                    mention=f"<@{uid}>",
                    roles=roles,
                    guild_permissions=b.d.Permissions.none(),
                    voice=None,
                )

            leader, other, new = player(77, []), player(78, [role]), player(79, [])
            g.members = [leader, other, new]
            g.unavailable = False
            i = N(
                guild=g,
                user=leader,
                followup=N(send=AsyncMock()),
                response=N(defer=AsyncMock(), is_done=lambda: True),
            )
            b.roster(g)
            now = int(time.time())
            key = db.create("Рейд", now + 8000, 60, 1, True, now)
            e = s["events"][key]
            e.update(mid=11, posted=now, channel=s["channels"]["сборы"])
            await b.act(i, "vote", [key, "0"], [])
            await b.act(i, "vote", [key, "0"], [])
            assert len(e["history"]) == 1
            await b.act(i, "vote", [key, "1"], [])
            db.vote(key, "78", 0, now)
            assert e["votes"]["78"] == 3
            db.vote(key, "77", 2, now)
            assert e["votes"]["78"] == 0 and "78" in e["free"]
            await b.handle(i, "vote.99999.0")
            assert "нет" in i.followup.send.call_args.args[0]
            await b.handle(i, "stop." + key)
            assert "outcome" not in e
            e.update(start=now - 20, end=now + 180, posted=now - 8000)
            from copy import deepcopy
            probe = deepcopy(e)
            probe["invited"] = ["77", "78"]
            probe["free"] = []
            i.response.send_message = AsyncMock()
            i.response.edit_message = AsyncMock()
            with patch.dict(s["events"], {"999": probe}):
                for action in ("mark", "exempt"):
                    i.data = {}
                    await events76.picker(b, i, action, [])
                    assert i.response.send_message.await_args.kwargs["ephemeral"]
                    i.data = {"values": ["999"]}
                    await events76.picker(b, i, action, ["choose"])
                    menu = i.response.edit_message.await_args.kwargs["view"]
                    assert next(v for v in menu.children if hasattr(v, "options")).max_values == 2
                    count = len(probe["history"])
                    for repeat in range(2):
                        await b.act(i, action, ["save", "999"], ["999", "77,78"])
                    assert len(probe["history"]) == count + 2
            i.data = {}
            raid = b.chan(g, "Рейд")
            raid.members = [other]
            g.voice_channels = [raid]
            g.afk_channel = None
            other.voice = N(
                mute=False,
                deaf=False,
                self_mute=True,
                self_deaf=False,
                suppress=False,
                channel=raid,
            )
            b.last = now - 5
            b.account(g)
            assert not e["seconds"].get("78")
            other.voice.self_mute = False
            b.last = now - 5
            b.account(g)
            assert e["seconds"]["78"] >= 5
            assert not any(x.startswith("vote.") for x in b.eventcard(key, e)[1])
            e["seconds"]["78"] = 120
            db.finish(key, e["end"])
            assert "78" in events76.credited(e)
            c = b.chan(g, "сборы")
            logging.disable(logging.CRITICAL)
            with patch.object(b.journal, "emit", Mock()):
                c.delete.side_effect = RuntimeError("test")
                await events76.cleanup(b, g, key, e)
                assert e["purge"]
                saved = b.Store(path)
                assert (
                    saved.s["events"][key]["closed"]
                    and saved.s["events"][key]["history"] == e["history"]
                )
                saved.db.close()
                e["retry_delete"] = 0
                c.delete.side_effect = None
                await events76.cleanup(b, g, key, e)
                await events76.cleanup(b, g, key, e)
                assert c.delete.await_count == 2 and not e["purge"]
            assert key in s["events"]
            assert len(events76.week(s, 0, e["start"])[1]) == 1
            assert not events76.week(s, 1, e["start"])[1]
            assert events76.summary(s, 0, e["start"])[2][-2].endswith("1")
            await b.act(i, "evarchive", [], [])
            await b.act(i, "evfind", [], [key])
            assert "Зачтено" in i.followup.send.call_args.args[0]
            await b.act(i, "evexport", [key], [])
            assert (
                json.load(i.followup.send.call_args.kwargs["file"].fp)["history"]
                == e["history"]
            )
            i.user = other
            await b.handle(i, "evexport." + key)
            assert "штабу" in i.followup.send.call_args.args[0]
            await b.act(i, "mineweek", ["0"], [])
            i.user = new
            await b.handle(i, "apply", ["Ник", "abc", "роль", "текст"])
            assert "число" in i.followup.send.call_args.args[0]
            await b.handle(i, "apply", ["Ник", "1200", "роль", "текст"])
            assert len(s["cases"]) == 1, i.followup.send.call_args
            num, z = answers76.latest(s, "79", "apply")
            assert not z.get("delivery")
            g.get_channel(z["c"]).permissions_for = lambda m: b.d.Permissions.none()
            await b.handle(i, "apply")
            assert "Заявка" in i.followup.send.call_args.args[0]
            await b.handle(i, "apply", ["Ник", "1200", "роль", "текст"])
            assert len(s["cases"]) == 1
            g.get_channel(z["c"]).set_permissions = AsyncMock()
            await b.act(i, "withdraw", [num, "yes"], [])
            assert z["closed"]
            late = db.create("Рейд", now + 9000, 60, 1, True, now)
            le = s["events"][late]
            le.update(mid=999, posted=now + 8999)
            db.finish(late, le["end"])
            assert not le["result"]
            i.user = leader
            s["channels"].pop("сборы")
            await b.handle(i, "alarm")
            assert not any(v["type"] == "Антирейд" for v in s["events"].values())
            s["backup"] = b.day(time.time())
            s["queue"] = [{"u": "77"}]
            room = b.chan(g, "База")
            s["rooms"][str(room.id)] = {"owner": "77"}
            with (
                patch.object(b.bot, "is_ready", return_value=True),
                patch.object(b.bot, "get_guild", return_value=g),
                patch.object(b, "demo", AsyncMock()),
                patch.object(
                    b, "announce_level", AsyncMock(side_effect=RuntimeError())
                ),
                patch.object(b, "maintain", AsyncMock()) as maint,
                patch.object(b, "panels", return_value=[]) as panels,
                patch.object(events76, "report", AsyncMock()),
            ):
                await b.update.coro()
                assert (
                    maint.await_count == 1
                    and panels.called
                    and s["queue"][0]["retry"] > now
                )
            print(
                "OK · ответы, заявки, резерв, мут, архив, статистика, повтор удаления и изоляция очереди"
            )
        finally:
            logging.disable(old)
            db.db.close()
            b.db, b.s, b.last = before
