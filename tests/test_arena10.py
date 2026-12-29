"""Regression coverage for hud12-9/10. No live Discord API."""
import json
import time
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import web
import bunker_setup as wizard
import bunker_installation as policy
from tests.test_arena8 import launch, request, run


async def register(b,g,team=2,series=3,*,ready=False,reserve=0):
    count=team*2+reserve
    b.db.online={str(i) for i in range(1,count+1)}
    await request(b,g,"create",name="Штаб",info="Финал",size=2,teamSize=team,
                  bestOf=series,host="12",judges=["11","9"],start=int(time.time())+180,
                  reserve=reserve,checkin=ready,rewards=dict(bp=50,scrap=100,xp=1),cleanup=0)
    c=b.s["cup"]
    for i in range(1,count+1):
        for op in (["join","ready"] if ready and i!=1 else ["join"]):
            b.cup_control.operate(b,g,c,i,"Игрок "+str(i),[c["id"],op],False)
    c["start"]=1
    await b.cup_control.service(b,g)
    return c


def test_team_cup():
    async def teams(b,g):
        for n in (2,3,5):
            c=await register(b,g,n,ready=True,reserve=1)
            assert c["phase"]=="live",c.get("fault")
            assert set(c["room_map"])=={str(i) for i in range(2,2*n+2)}
            assert c["substitutes"]==[str(n*2+1)]
            a,j,(k,rival)=next(b.arena.matches(c))
            assert len(c["teams"][k])==n
            ch=g.get_channel(c["resources"]["u"+k])
            for i in c["teams"][k]:
                assert ch.overwrites[g.get_member(int(i))].connect
                msg,_=b.cup_control.operate(b,g,c,i,"",[c["id"],"mine"],False)
                assert str(ch.id) in msg and "Команда" in msg
            for i in c["teams"][rival]:
                if i not in c["judges"]:
                    assert g.get_member(int(i)) not in ch.overwrites
            for i in (9,11,12):
                assert ch.overwrites[g.get_member(i)].connect
            assert g.get_member(1) not in ch.overwrites
            assert b.cup_control.manager(b.s,g,g.get_member(9),c)
            with pytest.raises(ValueError):
                b.cup_control.operate(b,g,c,9,"",[c["id"],"cancel"],True)
            with pytest.raises(web.HTTPBadRequest):
                wizard.require_closed_cup(b.s)
            await request(b,g,"settings",judges=["11"])
            await b.cup_control.service(b,g)
            if "9" not in c["teams"][k]:
                assert g.get_member(9) not in ch.overwrites
            for player in (k,rival):
                await request(b,g,"win",round=a,slot=j,player=player)
                assert c["phase"]=="live"
            b.db.s=b.s=json.loads(json.dumps(b.s))
            c=b.s["cup"]
            await b.cup_control.service(b,g)
            assert c["scores"]["0.0"]=={k:1,rival:1}
            before={uid:b.db.user(uid)["bp"] for uid in b.db.online}
            await request(b,g,"win",round=a,slot=j,player=k)
            await b.cup_control.service(b,g)
            assert c["phase"]=="done" and c["cleaned"]
            assert set(c["paid"])==set(c["teams"][k])
            with pytest.raises(web.HTTPBadRequest):
                await request(b,g,"win",round=a,slot=j,player=k)
            await request(b,g,"repair")
            await b.cup_control.service(b,g)
            for uid,amount in before.items():
                assert b.db.user(uid)["bp"]==amount+(50 if uid in c["teams"][k] else 0)
            for uid in c["teams"][k]:
                assert g.get_role(b.s["cup_title_id"]) in g.get_member(int(uid)).roles
            assert len(g.channels)==2
            assert not b.s.get("cup_awards")
    run(teams)


def test_series_discord_race_and_independent_titles():
    async def race(b,g):
        c=await register(b,g,2,3)
        def click(action):
            return b.cup_control.operate(b,g,c,9,"Судья",[c["id"],*action.split(".")],True)[1][0].split("|")[0].split(".",2)[-1]
        choose=click("pair.0.0")
        win=click(choose)
        b.cup_control.operate(b,g,c,9,"Судья",[c["id"],*win.split(".")],True)
        with pytest.raises(ValueError):
            b.cup_control.operate(b,g,c,11,"Судья",[c["id"],*win.split(".")],True)
        with pytest.raises(ValueError):
            click(choose)
        assert len(c["history"])==1
        await request(b,g,"win",round=0,slot=0,player=c["history"][0][2])
        first,second=c["paid"]
        with patch.object(g.get_member(int(first)),"add_roles",AsyncMock(side_effect=OSError())):
            await b.cup_control.service(b,g)
        assert list(b.s["cup_awards"])==[first] and second in b.s["cup_honours"]
        assert c["cleaned"]
        await request(b,g,"repair")
        await b.cup_control.service(b,g)
        assert not b.s["cup_awards"] and b.db.user(first)["bp"]==50
    run(race)


def test_tiers_and_recovery():
    async def tiers(b,g):
        for n in range(1,26):
            c=await launch(b,g,2)
            await request(b,g,"win",round=0,slot=0,player="1")
            await b.cup_control.service(b,g)
            assert c["cleaned"]
            assert set(b.s.get("cup_tier_ids",{}))=={str(i) for i in (3,5,10,25) if n>=i}
        m=g.get_member(1)
        assert len(m.roles)==5 and all(not r.permissions.value for r in m.roles)
        assert not g.get_member(2).roles
        m.roles.clear()
        await request(b,g,"repair")
        await b.cup_control.service(b,g)
        assert len(m.roles)==5
        assert (await request(b,g,"view"))["winners"][0]["wins"]==25
    run(tiers)


def test_bo5_undo_and_technical_loss():
    async def series(b,g):
        c=await register(b,g,2,5)
        for _ in range(2):
            await request(b,g,"win",round=0,slot=0,player="t1")
        assert c["phase"]=="live"
        await request(b,g,"revert")
        assert c["scores"]["0.0"]["t1"]==1
        await request(b,g,"disqualify",round=0,slot=0,player="t1")
        assert c["phase"]=="done" and c["rounds"][-1]==["t2"]
        await b.cup_control.service(b,g)
        c=await register(b,g,2,5)
        for _ in range(3):
            await request(b,g,"win",round=0,slot=0,player="t2")
        assert c["phase"]=="done"
    run(series)


def test_incomplete_teams_and_discord_form():
    async def short(b,g):
        c=await register(b,g,3,ready=True)
        assert c["phase"]=="short" and not c.get("resources")
        c=b.cup_control.create(b,g,"12",["Турнир","21.12.2035 20:00","4х3","30","Приз"])
        assert c["teamSize"]==3 and c["size"]==4
        with pytest.raises(web.HTTPBadRequest):
            await request(b,g,"settings",rewards={"xp":-10})
        with pytest.raises(web.HTTPBadRequest):
            await request(b,g,"settings",judges=["1234567890"])
        assert not c["judges"] and c["rewards"]["xp"]==0
    run(short)


def test_message_recovery():
    async def recovered(b,g):
        await request(b,g,"create",name="A",info="B",start=int(time.time())+180,size=2)
        ch=g.get_channel(b.s["channels"]["турниры"])
        # Creation now attempts the first publication immediately. Reset the
        # delivery marker so this scenario still exercises a lost response
        # while the tournament state remains committed.
        b.s["cup"]["mid"] = 0
        b.s["cup"]["stamp"] = None
        b.db.save()
        messages=[]
        async def send(body,**kw):
            messages.append(N(author=g.me,id=9001,webhook_id=None,content=body))
            raise OSError("response lost")
        async def history(limit):
            for m in messages:
                yield m
        ch.history=history
        ch.send=AsyncMock(side_effect=send)
        await b.cup_control.service(b,g)
        b.db.s=b.s=json.loads(json.dumps(b.s))
        c=b.s["cup"]
        assert c.get("post_error") and c.get("sending")
        c["post_retry"]=0
        await b.cup_control.service(b,g)
        assert c["mid"]==9001 and not c.get("sending") and ch.send.await_count==1
    run(recovered)


def test_board_retry():
    async def retry(b,g):
        ch=g.get_channel(b.s["channels"]["турниры"])
        child=N(custom_id="b7:refresh",disabled=False,options=[])
        record=dict(id=14,sig="ok",controls=policy.components([child]))
        ch.fetch_message=AsyncMock(return_value=N(author=g.me,components=[N(children=[child])]))
        b.s["panels"]["управление"]=record
        b.s["channels"]["управление"]=ch.id
        b.s["pending04"]={"structure":True,"verified":{"управление":[ch.id,14,"ok"]}}
        plan=dict(kind="install",selected=["hq"],detach=[],actor=10)
        with patch.object(b,"setup",AsyncMock()) as setup,patch.object(b,"publish",AsyncMock()) as publish, \
                patch.object(b,"panels",return_value=[("управление",None,None)]):
            await wizard.apply(b,g,plan)
            setup.assert_not_awaited()
            publish.assert_not_awaited()
            assert b.s["panel_check10"]["skipped"]==1
            child.custom_id="b7:other"
            with pytest.raises(ValueError):
                await wizard.verify_panel(b,ch,"управление")
    run(retry)
