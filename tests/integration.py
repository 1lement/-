import os, tempfile, asyncio, io, time, sqlite3
from pathlib import Path
from types import SimpleNamespace
from ..cogs import runtime as b
from PIL import Image
from ..migrate import migrate


async def run():
    from ..core import dispatch as dispatch

    from ..core.errors import explanation

    for reason in (
        "Операция отменена.",
        "Операция отменена",
        "Вы уже в клане. Откройте профиль.",
    ):
        body = explanation(reason, "#ERR-12345678")
        tip = body.split("**2. Как исправить**\n")[1].split("\n\n")[0]
        assert len(tip) > 10 and "#ERR" not in tip and body.count("#ERR") == 1
    dispatch.delay = 0
    if os.name == "nt":
        import nacl, davey, miniaudio
        import yt_dlp, yt_dlp_ejs, subprocess

        import shutil
        node = "tools/node.exe" if Path("tools/node.exe").is_file() else shutil.which("node")
        for exe in (b.music.ffmpeg(), node):
            if not exe:
                print("SKIP • Node.js не установлен, часть музыкальных источников недоступна")
                continue
            subprocess.run(
                [exe, "-version" if "ffmpeg" in exe else "--version"],
                check=True,
                stdout=subprocess.DEVNULL,
            )
    from ..tests import simulate as simulate

    with tempfile.TemporaryDirectory() as td:
        orig = Path.cwd()
        try:
            os.chdir(td)
            b.init()
            b.register()
        finally:
            os.chdir(orig)
        await simulate.simulation()
        from ..tests import check_cup as check_cup

        await check_cup.test(b)
        from ..tests import check_journal as check_journal

        await check_journal.test(b)
        from ..tests import check_mail

        await check_mail.test()
        from ..tests import support_check

        await support_check.run(b)
        from ..tests import guests_check as check73

        await check73.test(b)
        from ..tests import admin_check as check74

        await check74.test(b)
        from ..tests import flows_check as check76

        await check76.test(b)
        db = b.db
        s = b.s
        t = int(time.time())
        db.online = {"1", "2", "3", "4", "5"}
        for k in b.forms:
            b.Form(k).to_dict()
        g = SimpleNamespace(
            id=7, name="Test guild",
            get_member=lambda u: SimpleNamespace(display_name="Участник " + str(u))
        )
        for name, card, btn in b.panels(g):
            assert name != "мейн"
            b.buttons(*btn).to_components()
        db.voice({"1"}, 600, t)
        assert db.user("1")["sec"] == 0
        db.voice({"1", "2"}, 420, t)
        db.voice({"1", "2"}, 180, t)
        assert db.user("1")["bp"] == 3
        db.voice({"1", "2"}, 40000, t)
        assert db.user("1")["sec"] == 28800
        assert db.user("1")["xp"] >= 960
        old = db.user("1")["bp"]
        db.award("1", t)
        assert db.user("1")["bp"] == old
        key = db.create("Рейд", t + 8000, 60, 2, True, t)
        for u, v in [("1", 0), ("2", 0), ("3", 2), ("4", 0)]:
            db.vote(key, u, v, t)
        assert db.vote(key, "1", 1, t)
        assert not db.vote(key, "1", 1, t)
        assert db.vote(key, "1", 0, t)
        e = s["events"][key]
        e["mid"] = 7
        e["posted"] = t
        e["seconds"]["1"] = 1800
        db.finish(key, e["end"])
        assert e["result"] == {"1": 60, "2": -25, "3": -10, "5": -15}
        old = db.user("2")["bp"]
        db.finish(key, e["end"])
        assert db.user("2")["bp"] == old
        key = db.create("Антирейд", t, 60, 99, False, t)
        db.vote(key, "1", 0, t)
        db.vote(key, "1", 1, t)
        e = s["events"][key]
        assert not e["must"]
        card, btn = b.eventcard(key, e)
        b.buttons(*btn).to_components()
        cards = [card, b.board(g)]
        for i in [24, 25, 26]:
            cards.append(b.levelcard(g, dict(n=i, u="1", rank=1, xp=1, prize=100)))
        for card in cards:
            data = b.art.render(*card)
            im = Image.open(io.BytesIO(data))
            assert len(data) < 8000000 and im.n_frames >= 20 and im.info["loop"] == 0
            if os.getenv("B7_SAMPLE"):
                Path(
                    os.environ["B7_SAMPLE"],
                    str(len(card) == 4 and card[3] or card[0]) + ".gif",
                ).write_bytes(data)
        db.save()
        writes = db.db.total_changes
        for _ in range(100):
            db.save()
        assert db.db.total_changes == writes
        db.s["probe75"] = [1]
        db.save()
        db.s["probe75"].append(2)
        db.save()
        assert db.db.total_changes == writes + 2
        snapshot = Path(td, "snapshot.db")
        db.backup(snapshot)
        restored = b.Store(snapshot)
        assert restored.s["probe75"] == [1, 2]
        restored.db.close()
        assert b.journal.sql.execute("pragma integrity_check").fetchone()[0] == "ok"
        print("OK · сохранение, 100 повторов, вложенные изменения, копия, SQLite")
        b.journal.sql.close()
        db.db.close()
        db = b.Store(Path(td, "data/bunker7.db"))
        assert db.s["events"][key]["votes"]["1"] == 1
        assert db.top() == []
        db.db.close()
        src = Path(td, "old.db")
        new = Path(td, "new.db")
        with sqlite3.connect(src) as con:
            con.execute("create table config(k text,v text)")
            con.executemany(
                "insert into config values(?,?)",
                [("guild", "7"), ("p:" + s["season"] + ":45", "[10,0,5,2,10,5,1]")],
            )
        con.close()
        migrate(src, new)
        db = b.Store(new)
        assert db.user("45")["bp"] == 14
        db.db.close()
    print("OK · Discord UI, voice, BP, events, awards, persistence, GIF, import")
