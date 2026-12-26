"""Offline Windows/Linux full test runner. No Discord login and no user data writes."""

import asyncio, os, tempfile, sqlite3, time, zipfile, subprocess, sys
from pathlib import Path
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace as N
import discord as d
from ..cogs import runtime as b
from ..core import access as ac
from ..core import health as h
from ..cogs import settings as ui
from ..cogs import mod as mod74
from ..tests.simulate import Guild, Node


class Person(N):
    __hash__ = object.__hash__


def event(g, user):
    return N(
        guild=g,
        user=user,
        channel_id=45,
        channel=N(name="управление"),
        data={},
        response=N(
            is_done=lambda: True,
            defer=AsyncMock(),
            send_modal=AsyncMock(),
            send_message=AsyncMock(),
        ),
        followup=N(send=AsyncMock()),
    )


async def run():
    from ..core import dispatch as dispatch

    dispatch.delay = 0
    root = Path.cwd()
    with tempfile.TemporaryDirectory() as td:
        try:
            os.chdir(td)
            b.init()
            b.register()
            ac.owner = 0
            g = Guild()
            g.unavailable = False
            g.categories = []
            g.roles = []
            g.owner = None
            s = b.s
            db = b.db

            def player(uid, roles):
                return Person(
                    id=uid,
                    bot=False,
                    guild=g,
                    display_name=f"Игрок {uid}",
                    roles=roles,
                    top_role=4,
                    voice=None,
                    mention=f"<@{uid}>",
                    send=AsyncMock(),
                    move_to=AsyncMock(),
                    guild_permissions=d.Permissions.none(),
                )

            owner = player(g.owner_id, [])
            g.owner = owner
            i = event(g, owner)
            await b.handle(i, "mystatus")
            assert "не привязана" in i.followup.send.call_args.args[0]
            entrance = Node(89, "Создать")
            await b.voice_entry(owner, N(channel=None), N(channel=entrance))
            assert owner.send.called
            await b.setup(g, db)
            assert "обновления" not in db.s["channels"]
            await b.setup(g, db, selected={"updates"})
            s["ready"] = True
            role = lambda n: g.get_role(s["roles"][n])
            people = [
                player(1, []),
                player(2, [role("Основа")]),
                player(3, [role("Офицер")]),
                player(4, [role("Лидер")]),
            ]
            g.members = people + [owner]
            leader = people[3]
            from ..tests import check_ops as check_ops

            await check_ops.run(b, g, people, event)
            officer = people[2]
            assert [ac.level(s, m) for m in g.members] == [0, 1, 2, 3, 3]
            keys = (
                set(ac.LEAD)
                | b.bunker.keys
                | ac.STAFF
                | ac.BASIC
                | set(b.forms)
                | set(b.mod74.commands)
            )
            for lvl, user in enumerate(people):
                for key in keys:
                    allowed = True
                    try:
                        ac.authorize(s, event(g, user), key)
                    except ValueError:
                        allowed = False
                    assert allowed == (lvl >= ac.required(key)), (lvl, key)
                for k, need in [
                    ("diag", 3),
                    ("settings", 3),
                    ("backup", 3),
                    ("repair", 3),
                    ("wipe", 3),
                    ("adjust", 3),
                    ("formats", 2),
                    ("clear", 2),
                    ("profile", 1),
                    ("play", 1),
                    ("status", 0),
                ]:
                    assert ac.required(k) == need
                e = event(g, user)
                await b.handle(e, "help")
                assert len(
                    e.followup.send.call_args.kwargs["view"].children[0].options
                ) == len(ui.instructions(lvl))
                await b.handle(e, "settings")
                if lvl < 3:
                    assert "Лидер" in e.followup.send.call_args.args[0]
                else:
                    assert "view" in e.followup.send.call_args.kwargs
            print(
                f"OK · {len(keys)} политик × четыре уровня, /help, /settings, владелец без привязки"
            )
            for n in (
                "diag",
                "diagnostic",
                "settings",
                "backup",
                "repair",
                "status",
                "help",
            ):
                assert b.tree.get_command(n)
            g.me.top_role = 100
            assert not mod74.allowed(s, officer, "kick", leader)
            assert not mod74.allowed(s, officer, "kick", player(33, [role("Офицер")]))
            assert not mod74.allowed(s, leader, "mute", leader)
            assert not mod74.allowed(
                s, leader, "mute", Person(id=18, bot=True, guild=g, roles=[])
            )
            for group, options in h.index().items():
                assert len(set(options)) == len(options)
                for n in range((len(options) + 19) // 20):
                    await b.handle(i, f"cfg8.{group}.{n}")
                    view = i.followup.send.call_args.kwargs["view"]
                    assert all(
                        len(getattr(ch, "options", [])) <= 25 for ch in view.children
                    )
            for k in ("roles", "channels", "cats"):
                i.data = {"values": ["0"]}
                await b.handle(i, f"choose8.{k}.0.0")
                assert "view" in i.followup.send.call_args.kwargs
            i.data = {}
            ref = ui.ticket(i, "rates", ["1", "2", "3"])
            assert ui.consume(i, ref)[0] == "rates"
            for testref in [ref, ui.ticket(i, "wipe", [])]:
                with patch.object(
                    ui.time, "monotonic", return_value=time.monotonic() + 31
                ):
                    try:
                        ui.consume(i, testref)
                    except ValueError:
                        continue
                    raise AssertionError("Просроченная кнопка")
            print("OK · подтверждение, сроки, меню и ограничения Embed")
            for z in range(10):
                out = h.embed("Я" * 300, "Ж" * 8000)
                assert (
                    len(out.description) <= 4096
                    and len(out.title) <= 256
                    and len(out) <= 6000
                )
            table = b.db
            db.save()
            with sqlite3.connect("data/bunker7.db") as locked:
                locked.execute("BEGIN IMMEDIATE")
                assert not h.writable(table.db)
                locked.rollback()
            locked.close()
            assert h.writable(table.db)
            assert not db.db.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE name='_probe8'"
            ).fetchone()[0]
            await h.backup(b, g, owner)
            path = next(Path("data/exports8").glob("*.zip"))
            with zipfile.ZipFile(path) as z:
                assert (
                    set(z.namelist()) == {"bunker7.db", "journal.db"}
                    and z.testzip() is None
                )
            b.roster(g)
            voters = [player(x, [role("Основа")]) for x in range(21, 26)]
            g.members.extend(voters)
            b.roster(g)
            now = int(time.time())
            key = db.create("Рейд", now + 3600, 60, 1, False, now)
            e = s["events"][key]
            e["mid"] = 875
            await asyncio.gather(
                *(b.handle(event(g, v), "vote." + key + ".0") for v in voters)
            )
            assert list(e["votes"].values()).count(0) == 1 and len(e["waiting"]) == 4
            await asyncio.gather(
                *(
                    b.handle(event(g, voters[0]), "vote." + key + ".0")
                    for _ in range(10)
                )
            )
            assert len(e["history"]) == 5
            new = people[0]
            invalid = event(g, new)
            await b.handle(invalid, "apply", ["Иван", "много", "Строитель", "Тест"])
            assert (
                "число часов" in invalid.followup.send.call_args.args[0]
                and not s["cases"]
            )
            await asyncio.gather(
                *(
                    b.handle(
                        event(g, new), "apply", ["Иван", "1200", "Строитель", "Тест"]
                    )
                    for _ in range(10)
                )
            )
            assert len(s["cases"]) == 1
            case_id = next(iter(s["cases"]))
            departed = event(g, owner)
            departed.channel_id = s["cases"][case_id]["c"]
            with patch.object(g, "get_member", return_value=None):
                await b.handle(departed, "interview." + case_id, [])
            assert "покинул сервер" in departed.followup.send.call_args.args[0]
            print("OK · неверный ввод и уход кандидата")
            reopened = b.Store("data/bunker7.db")
            assert (
                len(reopened.s["cases"]) == 1
                and len(reopened.s["events"][key]["votes"]) == 5
            )
            reopened.db.close()
            print(
                "OK · SQLite, снимок двух баз, пять участников, десять повторов, повторное открытие"
            )
            for key, rows in h.index().items():
                for name in rows:
                    obj = h.get(g, key, s[key][name])
                    if key == "roles":
                        obj.managed = False
                        g.roles.append(obj)
                    else:
                        obj.type = h.channeltype(key, name)
                        if key == "cats":
                            g.categories.append(obj)
                        else:
                            g.channels.append(obj)
            empty = b.Store(":memory:")
            changes, issues = h.candidates(g, empty.s)
            assert not issues and len(changes) == sum(map(len, h.index().values())), (
                issues
            )
            with (
                patch.object(b, "s", empty.s),
                patch.object(b, "db", empty),
                patch.object(b.install74, "backup"),
            ):
                g.name = "Bunker"
                # Fresh servers must go through the wizard before legacy repair.
                await ui.repair(b, event(g, owner), [changes, issues, 0])
                assert not empty.s.get("ready") and not empty.s["roles"]
                empty.s["ready"] = True
                await ui.repair(b, event(g, owner), [changes, issues, 0])
                assert empty.s["ready"] and empty.s["guild"] == g.id
                assert b.chan(g, "Создать") is not None
            empty.db.close()
            entry = b.chan(g, "Создать")
            entry.name = "Создать"
            voice = N(channel=entry)
            owner.voice = voice
            g.me.guild_permissions = d.Permissions.none()
            with (
                patch.object(
                    h,
                    "get",
                    side_effect=lambda guild, group, uid: (
                        None if group == "roles" else guild.get_channel(uid)
                    ),
                ),
                patch.object(g, "get_role", return_value=None),
            ):
                report = h.inspect(b, g)
                assert any("❌ Управлять каналами" in m for m in report)
            with (
                patch.object(b, "roomview", AsyncMock()),
                patch.object(b.live74, "room"),
                patch.object(b.live74, "voice"),
                patch.object(b, "roomrights", AsyncMock(return_value={})),
            ):
                await asyncio.gather(
                    *(b.voice_entry(owner, N(channel=None), voice) for _ in range(10))
                )
                assert len(s["rooms"]) == 1
                cid = s["cats"].pop("ПРИВАТЫ")
                await b.voice_entry(owner, N(channel=None), voice)
                assert "Категория" in owner.send.call_args.kwargs["embed"].description
                s["cats"]["ПРИВАТЫ"] = cid
            b.db.save()
            print("OK · сопоставление структуры, нет прав, приват, удалена категория")
        finally:
            os.chdir(root)
            if getattr(b, "db", None):
                b.db.db.close()
            if getattr(b, "journal", None):
                b.journal.sql.close()


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    asyncio.run(run())
    print("OK")
