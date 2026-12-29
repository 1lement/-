"""Offline data, privacy, economy and Discord menu regressions for hud12-12."""
from copy import deepcopy
from datetime import datetime
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core import progress as pr, themes
from core.engine import Store, day, season, daily, MSK
from cogs import player_menu as menu


def ts(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=MSK).timestamp())


NOW = ts("2026-12-27 21:00")
USER = "101"


def event():
    return dict(type="Рейд", start=NOW-3700, end=NOW-100, finished=NOW-100,
                closed=True, cancel=False, votes={USER: 0, "102": 1, "103": 0, "104": 2},
                result={USER: 30, "102": 25, "103": -10, "104": -10},
                seconds={USER: 1800, "103": 1799, "104": 3600}, manual={"102": "private"})


def cup():
    return dict(id="23", name="Лучший дуэт", phase="done", teamSize=2, start=NOW-360,
                finished=NOW-30, teams={"t1": [USER, "102"], "t2": ["103", "104"]},
                rounds=[["t1", "t2"], ["t1"]], players={USER:"А", "105":"резерв"},
                info="private", actions=["private"])


class TestProfile(unittest.TestCase):
    def setUp(self):
        self.db = Store(":memory:")
        self.addCleanup(self.db.db.close)
        self.s = self.db.s
        self.s["season"] = season(NOW)
        self.p = self.db.user(USER)

    def act(self, op, choice, now=NOW, rev=None, roles=(), names=str):
        if rev is None:
            rev = self.p.get("revision12", 0)
        pr.apply(self.db, USER, op, choice, rev, day(now), now, roles, names)

    def view(self, now=NOW):
        return pr.snapshot(self.s, USER, now, member_name=str)

    def test_read_legacy_without_mutation(self):
        self.p.update(bp=305, xp=10000, sec=3900, scrap=125, rep=42,
                      skin=0, owned=[0,3], log=["07.12 операция"])
        self.s["cases"] = {"x":dict(type="apply", u=USER, signal="Принят в клан",
                                     closed=True, finished=NOW-100, note="secret")}
        original = deepcopy(self.s)
        a = self.view()
        self.assertEqual((a["skin"], a["rep"], a["tier"], a["joined"]), (0,42,3,NOW-100))
        self.assertNotIn("secret", json.dumps(a))
        self.assertEqual(a["legacy"], self.p["log"])
        self.assertFalse(pr.snapshot(self.s, "999", NOW)["joined"])
        self.assertEqual(original, self.s)

    def test_scratch_wallet_and_level_bonus(self):
        self.p["log"] = ["Старое начисление"]
        self.db.pay(USER, "Сбор", 5, 375, 30)
        self.assertEqual(self.p["scrap"], 80)
        self.assertEqual(self.view()["wallet"][0]["scrap"], 80)
        self.assertEqual(self.view()["legacy"], ["Старое начисление"])
        self.assertEqual(self.view()["floorXP"],375)
        for _ in range(305):
            self.db.pay(USER, "Награда", scrap=1)
        self.assertEqual(len(self.view()["wallet"]), 300)
        self.assertFalse(self.view()["legacy"])

    def test_latest_confirmed_admission_is_used(self):
        case = dict(u=USER, type="apply", closed=True, finished=NOW-100, signal="Принят")
        self.s["cases"] = {"1":case,"2":dict(case,signal="Отклонено",finished=NOW),
                           "3":dict(case,closed=False,finished=NOW)}
        self.assertEqual(self.view()["joined"],NOW-100)
        self.p["joined12"] = NOW-10
        self.assertEqual(self.view()["joined"],NOW-10)

    def test_skin_id_zero_price_and_reapply(self):
        self.p["scrap"] = 350
        self.act("skin", "0")
        themes.equip(self.db, USER, 35)
        self.act("skin", "0")
        self.assertEqual((self.p["skin"], self.p["scrap"]), (0,0))
        self.assertEqual(self.p["owned"], [3,0,35])
        self.assertEqual([x["scrap"] for x in self.view()["wallet"]], [-250,-100])
        saved = deepcopy(self.s)
        for key in ("1", "-1", "36", "00", "0.5", "", [], False):
            with self.assertRaises(ValueError):
                self.act("skin", key)
        self.assertEqual(saved, self.s)

    def test_baseline_and_exactly_once_after_restart(self):
        row = daily(self.p, NOW)
        row["msg"] = 11
        self.act("start", "msg")
        self.assertEqual(self.view()["mission"]["count"],0)
        row["msg"] += 4
        for op in ("start", "claim"):
            with self.assertRaises(ValueError):
                self.act(op,"msg")
        row["msg"] += 1
        self.act("claim","msg")
        with self.assertRaises(ValueError):
            self.act("claim","msg",rev=1)
        with tempfile.TemporaryDirectory() as td:
            name = Path(td)/"test.db"
            self.db.backup(name)
            restored = Store(name)
            try:
                self.assertEqual(restored.s, self.s)
                with self.assertRaises(ValueError):
                    pr.apply(restored,USER,"claim","msg",2,day(NOW),NOW)
                self.assertEqual(restored.user(USER)["scrap"],20)
                self.assertEqual(restored.user(USER)["missions12"],1)
            finally:
                restored.db.close()

    def test_impossible_goals_do_not_consume_daily_choice(self):
        self.s["web_xp"] = {"daily":8}
        self.s["voice"] = [3,1,2]
        row = daily(self.p,NOW)
        row.update(voice=2401,msg=4,done=[0,1,2])
        self.assertEqual([a["key"] for a in self.view()["choices"] if a["available"]],["event"])
        for key in ("voice","msg","done"):
            with self.assertRaises(ValueError):
                self.act("start",key)
        self.assertIsNone(self.view()["mission"])
        row["msg"] = 3
        self.act("start","msg")
        self.assertEqual(self.view()["mission"]["goal"],5)

    def test_moscow_midnight_expires(self):
        self.act("start","voice")
        daily(self.p,NOW)["voice"] = 1200
        self.assertTrue(self.view()["mission"]["ready"])
        t = ts("2026-12-28 00:00")
        self.assertIsNone(self.view(t)["mission"])
        with self.assertRaises(ValueError):
            pr.apply(self.db,USER,"claim","voice",1,day(NOW),t)
        with self.assertRaises(ValueError):
            self.act("claim","voice",now=t)
        self.act("start","done",now=t)
        daily(self.p,t)["done"].append(1)
        self.act("claim","done",now=t)
        self.assertEqual(self.p["scrap"],20)

    def test_failure_rolls_back_both_players_and_external_journal(self):
        self.db.journal = Mock()
        self.p["scrap"] = 250
        self.s["events"]["1"] = event()
        self.act("start","event")
        daily(self.p,NOW)["event"] += 1
        saved = deepcopy(self.s)
        with patch.object(self.db, "save", side_effect=sqlite3.OperationalError("disk full")):
            for op,k in [("skin","33"),("thanks","102"),("claim","event")]:
                with self.assertRaises(sqlite3.OperationalError):
                    self.act(op,k)
                self.assertEqual(self.s,saved)
                self.assertIs(self.p,self.db.user(USER))
        self.db.journal.money.assert_not_called()
        self.act("claim","event")
        self.db.journal.money.assert_called_once()
        self.assertEqual(self.p["scrap"],270)

    def test_permissions_for_earned_cosmetics(self):
        for op,key in (("title","champ"), ("frame","polar"), ("pin","ally"), ("title","arena3")):
            with self.assertRaises(ValueError):
                self.act(op,key)
        self.s["cup_tier_ids"] = {"3":123}
        self.act("title","arena3",roles={"123"})
        self.assertEqual(self.view()["title"],"auto")
        self.assertEqual(pr.snapshot(self.s,USER,NOW,roles={"123"})["title"],"arena3")
        self.p.update(sec=3600,events=10,raids=5,contracts=1)
        for name in ("radio","deal","veteran"):
            self.act("pin",name)
        with self.assertRaises(ValueError):
            self.act("pin","assault")
        self.act("pin","radio")
        self.act("pin","assault")
        self.act("frame","polar")
        self.act("title","deal")
        self.assertEqual(self.view()["pins"],["deal","veteran","assault"])
        self.db.rollover(ts("2027-01-08 10:00"))
        self.assertEqual(self.p["contracts"],0)
        self.assertEqual((self.view()["title"],self.view()["frame"]),("deal","polar"))
        self.assertEqual(len(self.view()["pins"]),3)

    def test_credited_history_no_reserve_cancellation_or_penalty(self):
        self.s["events"] = {"1":event(),"2":dict(event(),cancel=True)}
        self.s["cup"] = cup()
        self.s["cups"] = [dict(cup(),phase="cancel"),dict(cup(),phase="open")]
        v = self.view()
        self.assertEqual((len(v["cups"]), len(v["raids"]), v["wins"]), (1,1,1))
        self.assertNotIn("private",json.dumps(v))
        for key in ("103","104","105"):
            self.assertFalse(pr.snapshot(self.s,key,NOW)["raids"])
        self.assertFalse(pr.snapshot(self.s,"105",NOW)["cups"])
        self.assertEqual(pr.snapshot(self.s,"102",NOW)["cups"][0]["result"],"Победа")
        self.s["cup"]["bronzeWinner"]="t2"
        self.assertEqual(pr.snapshot(self.s,"103",NOW)["cups"][0]["result"],"Бронза")
        self.assertEqual(v["peers"],[{"id":"102","name":"102"}])
        self.s["cup"] = dict(cup(), teams={}, rounds=[[USER,"103"], ["103"]], teamSize=1)
        self.assertFalse(pr.snapshot(self.s, "105", NOW)["cups"])

    def test_reputation_cooldown_shared_group_and_expiry(self):
        self.s["cup"]=cup()
        self.db.user("102").update(rep=8,scrap=100)
        for invalid in (USER,"103","104","105","999"):
            with self.assertRaises(ValueError):
                self.act("thanks",invalid)
        with self.assertRaises(ValueError):
            self.act("thanks","102",names=lambda uid:None)
        self.act("thanks","102")
        self.assertEqual(self.db.user("102")["rep"],9)
        self.assertEqual(self.db.user("102")["scrap"],100)
        self.assertTrue(self.view()["thanked"])
        for t in (NOW, NOW+86400, NOW+604799, NOW+31*86400):
            with self.assertRaises(ValueError):
                self.act("thanks","102",now=t)
        self.act("thanks","102",now=NOW+604800)
        self.assertEqual(self.db.user("102")["rep"],10)

    def test_periods_and_split_day(self):
        for n in (0,6,7,29,30):
            daily(self.p,NOW-n*86400)["msg"]=10
        daily(self.p,NOW+86400)["msg"]=100
        self.s["season9"]=NOW-600
        self.assertTrue(self.view()["periods"][2]["approximate"])
        pr.capture_wipe(self.p,NOW-600)
        daily(self.p,NOW)["msg"] += 3
        self.assertEqual([r["msg"] for r in self.view()["periods"]],[23,43,3])
        self.assertFalse(self.view()["periods"][2]["approximate"])

    def test_automatic_season_boundary_without_bp_reset(self):
        boundary=ts("2027-01-07 22:00")
        self.s["plus"]={"reset":False}
        self.p["bp"]=239
        daily(self.p,boundary-1)["voice"]=2000
        self.db.rollover(boundary)
        daily(self.p,boundary)["voice"]+=50
        self.assertEqual(self.view(boundary)["periods"][-1]["voice"],50)
        self.assertEqual(self.p["bp"],239)

    def test_week_and_pass_auto_only_high_water_mark(self):
        self.db.online.add(USER)
        self.p.update(bp=305,paid_tier=2,paid_season=season(NOW),scrap=400)
        daily(self.p,NOW)["voice"]=10800
        self.assertEqual(self.view()["paidTier"],2)
        self.assertEqual(self.p["scrap"],400)
        for bp in (305,105,300):
            self.p["bp"]=bp
            pr.rewards(self.db,NOW)
        self.assertEqual((self.p["xp"],self.p["scrap"]),(50,475))
        self.p["bp"]=5000
        pr.rewards(self.db,NOW)
        self.assertEqual((self.view()["paidTier"], self.p["scrap"]),(10,650))
        self.assertTrue(self.view()["weeklyPaid"])
        self.assertFalse(self.view(NOW+86400)["weeklyPaid"])

    def test_discord_limits_and_pagination(self):
        self.p.update(badges12=list(pr.BADGES), log=["x"*200]*300)
        self.s["cups"]=[cup()]*41
        self.s["cup_tier_ids"]={str(k):k for k in (3,5,10,25)}
        d=pr.snapshot(self.s,USER,NOW,roles={"3","5","10","25"})
        d.update(log=True,peers=[dict(id=str(j),name="@name|test"*20) for j in range(33)])
        for k in ("look","badges","wallet","thanks","mission","season","activity","history","cups"):
            for n in (0,1,50):
                text,buttons=menu.menu(d,k,n)
                self.assertLessEqual(len(text),2000)
                self.assertLessEqual(len(buttons),25)
                ids=[]
                for item in buttons:
                    token,label=item.split("|")
                    self.assertLessEqual(len(token)+3,100)
                    self.assertLessEqual(len(label),80)
                    ids.append(token)
                self.assertEqual(len(ids),len(set(ids)))
        self.assertIn("me.cups.1|Далее →", menu.menu(d,"cups")[1])


if __name__ == "__main__":
    unittest.main()
