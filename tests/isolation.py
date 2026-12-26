import tempfile, contextlib
from types import SimpleNamespace as N
from pathlib import Path
from core.host import Gateway, package, storage
import importlib


async def run():
    package("fixtures")
    Guild = importlib.import_module("clan_fixtures.tests.simulate").Guild
    event = importlib.import_module("clan_fixtures.tests.suite").event
    with tempfile.TemporaryDirectory() as td, contextlib.chdir(td):
        host = Gateway()
        try:
            for gid in (11, 12):
                g = Guild()
                g.id = gid
                g.owner_id = 77
                g.name = "Бункер" + str(gid)
                g.member_count = 2
                g.roles = []
                g.categories = []
                b = host.mount(g, Path("data") if gid == 11 else storage(gid))
                b.dispatch.delay = 0
                leader = N(id=77, roles=[], guild=g, bot=False, display_name="Лидер")
                g.members = [leader]
                first = event(g, leader)
                await b.handle(first,"setup")
                assert any(v.custom_id == "b7:setup.connect" for v in first.followup.send.call_args.kwargs["view"].children)
                await b.handle(first, "settings.clan", [g.name, "RUST", "16", "1000","Микрофон"])
                assert b.s["clan"]["name"] == g.name
                assert b.tree.get_command("notifications")
                g.owner_id = 88
                assert not b.access8.leader(leader,b.s)
                g.owner_id = 77
                await b.setup(g, b.db)
                b.s["ready"] = True
                b.db.save()
                assert storage(gid) == b.folder
                member = N(
                    id=9,
                    roles=[g.get_role(b.s["roles"]["Основа"])],
                    guild=g,
                    bot=False,
                    display_name="Игрок",
                )
                i = event(g, member)
                await b.handle(i, "apply")
                assert "уже в клане" in i.response.send_message.call_args.args[0]
                for _ in range(3):
                    i = event(g, leader)
                    await b.handle(i, "apply")
                    assert i.response.send_modal.called
                    await b.handle(i, "apply", ["тест", "1500", "Билдер", "тест"])
                    assert (
                        "Тестовая" in i.followup.send.call_args.args[0]
                        and not b.s["cases"]
                    )
                assert b.tree.get_command("setup") and b.tree.get_command("guide")
            one, two = host.apps.values()
            assert one.tree.get_command("setup") is not two.tree.get_command("setup")
            assert one.s["clan"]["name"] != two.s["clan"]["name"]
            one.s["black"] = {"9": True}
            one.s["maintenance9"] = 9999999999
            one.db.save()
            assert not two.s.get("black") and not two.bunker.maintenance(two.s)
            assert (
                one.access8.state is not two.access8.state
                and one.core74.memory is not two.core74.memory
            )
            assert (
                one.journal.sql.execute("pragma database_list").fetchone()[2]
                != two.journal.sql.execute("pragma database_list").fetchone()[2]
            )
            one.s["maintenance9"] = 0
            prev = two.db.db.execute("select value from bunker7").fetchone()
            await one.install74.reset(one, one.bot.guilds[0], [])
            assert (
                two.s["guild"] == 12
                and prev == two.db.db.execute("select value from bunker7").fetchone()
            )
            print("OK · два сервера, независимые команды, заявки, сброс, базы и журнал")
        finally:
            for gid in list(host.apps):
                await host.detach(gid)
