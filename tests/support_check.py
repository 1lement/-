from types import SimpleNamespace as N
from unittest.mock import AsyncMock, patch
from .suite import Person, event
from .simulate import Guild
from ..cogs import support as sp
from ..core import access as ac, layout
import discord as d
import tempfile, io
from pathlib import Path
from PIL import Image


async def run(b):
    previous = b.db, b.s
    g = Guild()
    with tempfile.TemporaryDirectory() as td:
        db = b.Store(Path(td) / "test.db")
        b.db = db
        b.s = s = db.s
        ac.bind(s)
        try:
            await b.setup(g, db)
            s["ready"] = True
            s["roles"]["Гость"] = (await g.create_role("Гость")).id

            def player(uid, role=None):
                m = Person(
                    id=uid,
                    mention=f"<@{uid}>",
                    roles=[g.get_role(s["roles"][role])] if role else [],
                    bot=False,
                    guild=g,
                    display_name="User" + str(uid),
                    send=AsyncMock(),
                    guild_permissions=d.Permissions.none(),
                )
                g.members.append(m)
                return m

            owner = player(g.owner_id)
            tech = player(1045, ac.TECH)
            officer = player(1046, "Офицер")
            main = player(1047, "Основа")
            guest = player(1048, "Гость")
            trial = player(1049, "Рекрут")
            visitor = player(1050)
            leader = player(1051, "Лидер")
            raid = player(1052, "Рейд-лидер")
            g.owner = owner
            for k in ("сборы", "турниры", "мейн"):
                assert b.chan(g, k).overwrites[trial.roles[0]].view_channel
            assert b.chan(g, "тикеты").overwrites[g.default_role].view_channel
            assert b.guests.exempt(s, b.chan(g, "тикеты"))
            for obj in g.objs.values():
                obj.overwrites_for = lambda role: d.PermissionOverwrite()
                obj.set_permissions = AsyncMock()
            await sp.migrate(b, g)
            await sp.migrate(b, g)
            for name in ("сборы", "мейн", "турниры"):
                updates = b.chan(g, name).set_permissions.await_args_list
                assert (
                    len(
                        [
                            item
                            for item in updates
                            if item.args[0] == trial.roles[0]
                            and item.kwargs["overwrite"].view_channel
                        ]
                    )
                    == 1
                )
            assert any(
                item.args[0] == g.default_role
                for item in b.chan(g, "тикеты").set_permissions.await_args_list
            )
            assert ac.level(s, tech) == 3 and not ac.leader(tech, s)
            assert not layout.role_perms(ac.TECH).administrator
            tech.roles[0].is_assignable = lambda: True
            tech.roles[0].permissions = d.Permissions.none()
            main.add_roles = AsyncMock()
            req = event(g, owner)
            req.data = {"values": [str(main.id)]}
            await b.handle(req, "support.techpick")
            key = (
                req.response.send_message.await_args.kwargs["view"]
                .children[0]
                .custom_id[3:]
            )
            await b.handle(req, key)
            await b.handle(req, key)
            main.add_roles.assert_awaited_once()
            assert b.tree.get_command("support")
            assert len(b.buttons(*sp.panel(b, g)[2]).to_components()) == 2
            for m in g.members:
                i = event(g, m)
                await b.handle(i, "anon")
                assert i.response.send_modal.called, m.id
                await b.handle(i, "support.new.anon.0", ["Сбой в канале", ""])
                assert "зарегистрировано" in i.followup.send.call_args.args[0]
                await b.handle(i, "support.new.anon.0", ["Сбой в канале", ""])
            assert len(sp.tickets(b)) == len(g.members)
            key, z = next(
                (k, z) for k, z in sp.tickets(b).items() if z["author"] == guest.id
            )
            assert not sp.allowed(b, guest, z) and sp.allowed(b, officer, z)
            assert str(guest.id) not in str(sp.format_card(key, z).to_dict())
            i = event(g, officer)
            await b.handle(i, "support.claim." + key)
            assert z["agent"] == officer.id
            i.data = {"values": ["1"]}
            await b.handle(i, "support.quick." + key)
            commit = i.followup.send.call_args.kwargs["view"].children[0].custom_id[3:]
            await b.handle(i, commit)
            assert z["log"][-1][2] == sp.defaults[1]
            n = len(z["log"])
            await b.handle(i, commit)
            assert len(z["log"]) == n
            data = await sp.graphic(b, key, z)
            assert Image.open(io.BytesIO(data)).n_frames > 1
            ch = await g.create_text_channel(
                "тикет", category=g.get_channel(s["cats"]["ТИКЕТЫ"])
            )
            ch.topic = "БУНКЕР • Обращение №" + key
            z.update(channel=ch.id, owned=ch.id)
            ch.permissions_for = lambda r: d.Permissions.all()
            hook = N(
                id=987,
                token=True,
                user=g.me,
                name="БУНКЕР • Поддержка",
                send=AsyncMock(return_value=N(id=123)),
                edit_message=AsyncMock(),
            )
            ch.webhooks = AsyncMock(return_value=[hook])
            await sp.store_card(b, g, key, z, data)
            await sp.store_card(b, g, key, z, data)
            hook.send.assert_awaited_once()
            hook.edit_message.assert_awaited_once()
            assert z["mid"] == 123
            z.update(mid=0, hook=0)
            ch.permissions_for = lambda r: d.Permissions.none()
            await sp.store_card(b, g, key, z, data)
            assert not z["hook"]
            for row in sp.tickets(b).values():
                row["created"] -= 901
            target = sp.new_case(b, trial, "report", ["Игрок нарушает правила"], leader)[1]
            assert (
                target["owner_only"]
                and not sp.allowed(b, leader, target)
                and not sp.allowed(b, tech, target)
                and sp.allowed(b, owner, target)
            )
            await b.handle(i, "support.stateask." + key + ".5")
            await b.handle(
                i, i.followup.send.call_args.kwargs["view"].children[0].custom_id[3:]
            )
            assert z["state"] == 5
            dm = event(None, guest)
            dm.data = {"values": ["5"]}
            with patch.object(b.bot, "get_guild", return_value=g):
                await b.handle(dm, f"supportdm.{g.id}.score.{key}")
                assert z["score"] == 5
            await b.handle(event(g, guest), "support.reopen." + key)
            assert z["state"] == 0 and z["reopens"] == 1
            print(
                "OK • поддержка, 9 аккаунтов, анонимность, вебхук, статусы, повторное открытие, резервная публикация"
            )
        finally:
            db.db.close()
            b.db, b.s = previous
            ac.bind(b.s)
