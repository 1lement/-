"""Discord double integration scenarios. Requires project dependencies + pytest."""
import json
import time
import pytest
from aiohttp import web
from tests.test_arena8 import request,run
import bunker_spectator


def test_captain_bronze_rewards_and_recovery():
    async def scenario(b,g):
        await request(b,g,"create",name="Hud11",info="Тест",size=4,teamSize=2,
                      bestOf=3,captainTeams=True,bronzeEnabled=True,cleanup=0,
                      start=int(time.time())+180,rewards={"bp":50})
        c=b.s["cup"]
        def click(uid,*args):
            return b.cup_control.operate(b,g,c,uid,"Игрок "+str(uid),[c["id"],*args],False)
        for uid in range(1,9):
            click(uid,"join")
        for a,z in ((1,8),(2,7)):
            click(a,"teamcreate")
            click(a,"teaminvite",str(z))
            click(z,"teamaccept",str(a))
        c["start"]=1
        await b.cup_control.service(b,g)
        assert c["phase"]=="live",c.get("fault")
        assert ["1","8"] in c["teams"].values()
        assert ["2","7"] in c["teams"].values()
        for a,j,pair in list(b.arena.matches(c)):
            for _ in range(2):
                await request(b,g,"win",round=a,slot=j,player=pair[0])
        a,j,final=next((x for x in b.arena.matches(c) if x[0]==len(c["rounds"])-2))
        bronze=next(x for x in b.arena.matches(c) if x[0]==len(c["rounds"])-1)
        await b.cup_control.service(b,g)
        for key in bronze[2]:
            assert "u"+key in c["resources"]
        for _ in range(2):
            await request(b,g,"win",round=a,slot=j,player=final[0])
        assert c["phase"]=="live" and not c.get("paid")
        b.s=b.db.s=json.loads(json.dumps(b.s))
        c=b.s["cup"]
        await b.cup_control.service(b,g)
        for _ in range(2):
            await request(b,g,"win",round=bronze[0],slot=bronze[1],player=bronze[2][0])
        assert c["phase"]=="done"
        assert set(c["paid"])==set(c["teams"][final[0]])
        await b.cup_control.service(b,g)
        assert c["cleaned"]
        for uid in c["teams"][final[0]]:
            assert b.db.user(uid)["bp"]==50
        await request(b,g,"repair")
        await b.cup_control.service(b,g)
        for uid in c["teams"][final[0]]:
            assert b.db.user(uid)["bp"]==50
        # Manager-gated creation of a share token; revocation invalidates it.
        await request(b,g,"spectator",cup=c["id"],enabled=True)
        key=c["spectatorKey"]
        assert bunker_spectator.find(b.s,c["id"],key) is c
        with pytest.raises(web.HTTPForbidden):
            await b.cup_control.web_action(b,g,1,dict(op="spectator",id=c["id"],
                  revision=c["revision"],value={"cup":c["id"],"enabled":False}))
        await request(b,g,"spectator",cup=c["id"],enabled=False)
        assert bunker_spectator.find(b.s,c["id"],key) is None
    run(scenario)
