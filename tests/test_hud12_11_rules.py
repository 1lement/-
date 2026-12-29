"""Pure-rule regressions; runnable without discord.py or a real network."""
import json
import ast
import hashlib
import re
from pathlib import Path
import unittest
from cogs import cup_rules as rules, cup_teams as teams
import bunker_spectator as spectator


def fixture(n=8, team=2):
    players={str(100+i):f"Игрок {i}" for i in range(n)}
    return dict(id="test",name="Проверка",size=4,teamSize=team,players=players,
                order=list(players),phase="open",rounds=[],start=1234,bestOf=3,
                captainTeams=True,ready=list(players),checkin=True)


class CaptainTests(unittest.TestCase):
    def test_confirm_leave_and_draw(self):
        c=fixture()
        teams.create(c,"100")
        teams.invite(c,"100","105")
        with self.assertRaises(ValueError):
            teams.respond(c,"105","104",True)
        with self.assertRaises(ValueError):
            teams.invite(c,"100","106")
        teams.respond(c,"105","100",True)
        teams.create(c,"101")
        with self.assertRaises(ValueError):
            teams.invite(c,"101","105")
        teams.invite(c,"101","106")
        teams.respond(c,"106","101",False)
        teams.invite(c,"101","107")
        teams.respond(c,"107","101",True)
        # A restart must not lose consent.
        c=json.loads(json.dumps(c))
        ids=rules.draw(c,set(c["players"]))
        self.assertEqual(len(ids),4)
        self.assertIn(["100","105"],c["teams"].values())
        self.assertIn(["101","107"],c["teams"].values())
        chosen=[u for group in c["teams"].values() for u in group]
        self.assertEqual(len(set(chosen)),8)

    def test_incomplete_group_and_revocation(self):
        c=fixture()
        teams.create(c,"100")
        teams.invite(c,"100","101")
        teams.withdraw(c,"100","101")
        with self.assertRaises(ValueError):
            teams.respond(c,"101","100",True)
        teams.invite(c,"100","101")
        teams.respond(c,"101","100",True)
        teams.leave(c,"100")
        self.assertIsNone(teams.group_of(c,"101"))
        teams.create(c,"102")
        teams.invite(c,"102","103")
        teams.respond(c,"103","102",True)
        c["ready"].remove("103")
        rules.draw(c,set(c["players"]))
        self.assertFalse(any("103" in g for g in c["teams"].values()))
        self.assertEqual(len(c["teams"]),3)


class BronzeTests(unittest.TestCase):
    def bracket(self, enabled=True):
        c=fixture(4,1)
        c.update(phase="live",bronzeEnabled=enabled,rounds=[
            ["100","101","102","103"],[None,None],[None]])
        return c

    def win(self,c,a,j,u,technical=False):
        rules.record(c,a,j,u,"judge",123,technical)

    def test_final_first_then_bronze(self):
        c=self.bracket()
        self.win(c,0,0,"100",True)
        self.win(c,0,1,"102",True)
        self.assertEqual(rules.bronze_pair(c),["101","103"])
        self.win(c,1,0,"100")
        self.win(c,1,0,"100")
        self.assertEqual(c["phase"],"live")
        self.assertEqual(rules.champions(c),[])
        c=json.loads(json.dumps(c))
        a,j=rules.bronze_slot(c)
        self.win(c,a,j,"103")
        rules.undo(c)
        self.assertEqual(rules.scores(c,a,j)["103"],0)
        self.win(c,a,j,"101",True)
        self.assertEqual(c["phase"],"done")
        self.assertEqual(c["bronzeWinner"],"101")
        self.assertEqual(rules.champions(c),["100"])

    def test_bronze_first_and_undo(self):
        c=self.bracket()
        self.win(c,0,0,"100",True)
        self.win(c,0,1,"102",True)
        a,j=rules.bronze_slot(c)
        self.win(c,a,j,"103",True)
        self.assertEqual(c["phase"],"live")
        rules.undo(c)
        self.assertNotIn("bronzeWinner",c)
        self.win(c,a,j,"101",True)
        self.win(c,1,0,"102",True)
        self.assertEqual(c["phase"],"done")

    def test_legacy_and_bye(self):
        c=self.bracket(False)
        self.win(c,0,0,"100",True)
        self.win(c,0,1,"102",True)
        self.win(c,1,0,"100",True)
        self.assertEqual(c["phase"],"done")
        c=self.bracket()
        c["rounds"][0][1]=None
        c["rounds"][1][0]="100"
        self.win(c,0,1,"102",True)
        self.win(c,1,0,"100",True)
        self.assertEqual(c["phase"],"done")
        self.assertFalse(rules.bronze_pair(c))


class SettingsAndShareTests(unittest.TestCase):
    def test_release_hashes_without_discord(self):
        root=Path(__file__).resolve().parents[1]
        tree=ast.parse((root/"bunker_web.py").read_text())
        values={a.targets[0].id:ast.literal_eval(a.value) for a in tree.body
                if isinstance(a,ast.Assign) and isinstance(a.targets[0],ast.Name)
                and a.targets[0].id in ("UI_SHA256","BUILD_ID")}
        self.assertEqual(values["BUILD_ID"],"hud12-12")
        for name,digest in values["UI_SHA256"].items():
            self.assertEqual(hashlib.sha256((root/"bunker_ui"/name).read_bytes()).hexdigest(),digest,name)
        index=(root/"bunker_ui"/"index.html").read_text()
        self.assertEqual(set(re.findall(r"\?v=([^\"]+)",index)),{"hud12-12"})

    def test_thresholds_keep_ids_and_awards(self):
        s=dict(cup_honours={"100":"old"},cup_tier_ids={"3":123})
        rules.set_thresholds(s,{"3":2,"5":4,"10":6,"25":8})
        self.assertEqual(s["cup_tier_ids"],{"3":123})
        self.assertEqual(s["cup_awards"],{"100":"old"})
        self.assertEqual([x[1] for x in rules.tier_config(s)],[2,4,6,8])
        before=json.dumps(s)
        with self.assertRaises(ValueError):
            rules.set_thresholds(s,{"3":2,"5":2,"10":6,"25":8})
        self.assertEqual(json.dumps(s),before)

    def test_spectator_privacy_and_revocation(self):
        c=fixture(4,1)
        c.update(spectatorKey="key_123",resources={"category":999999},
                 host="999888",judges=["999777"],info="Private rules",
                 actions=[{"actor":"999666"}],rounds=[["100","101"],["100"]],
                 scores={"0.0":{"100":2}},dq={"0.0":"101"})
        state={"cup":c}
        self.assertIsNone(spectator.find(state,"wrong","key_123"))
        self.assertIsNone(spectator.find(state,"test","неверный"))
        self.assertIs(spectator.find(state,"test","key_123"),c)
        snap=spectator.projection(c)
        self.assertEqual(snap["rounds"],[["p1","p2"],["p1"]])
        self.assertEqual(snap["scores"],{"0.0":{"p1":2}})
        output=json.dumps(snap,ensure_ascii=False)
        for secret in ("key_123","999999","999888","999777","999666","Private rules",'"100"','"101"'):
            self.assertNotIn(secret,output)
        del c["spectatorKey"]
        self.assertIsNone(spectator.find(state,"test","key_123"))


if __name__=="__main__":
    unittest.main()
