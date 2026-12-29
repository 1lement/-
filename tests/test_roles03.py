"""HTTP session revocation and Discord role binding tests in an isolated guild."""
import asyncio
import contextlib
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, patch
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
import discord
import bunker_web as panel
import bunker_roles as roles
import bunker_studio
from core.host import Gateway
from tests.test_hub4 import guild


class Role:
    def __init__(self,g,rid):
        self.id,self.guild,self.name,self.managed=rid,g,f"Role {rid}",False
        self.permissions=discord.Permissions.none()

    def __lt__(self,other):
        return True


def rejected(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Unexpected permission")


async def run():
    with tempfile.TemporaryDirectory() as work, contextlib.chdir(work):
        host=Gateway()
        g=guild()
        role={i:Role(g,i) for i in range(10,20)}
        g.roles=list(role.values())
        g.default_role=Role(g,g.id)
        g.me=Role(g,80)
        g.me.guild_permissions=discord.Permissions.all()
        g.me.top_role=100
        g.get_role=role.get
        member=N(id=4,display_name="Test",guild=g,bot=False,roles=[role[13],role[14]],
                 guild_permissions=discord.Permissions.none())
        g.members.append(member)
        g.get_member=lambda uid:next((m for m in g.members if m.id==uid),None)
        host.get_guild=lambda gid:g if gid==g.id else None
        bot=host.mount(g,Path("data"))
        host.apps[g.id]=bot
        s=bot.s
        s.update(guild=g.id,ready=True,roles={"Основа":10})
        ac=bot.access8
        ac.blocked={"music"}
        app=web.Application()
        panel.mount(app,host,"bunker.test")
        panel.sessions["owner"]=(time.monotonic()+300,g,g.owner_id)
        panel.sessions["tech"]=(time.monotonic()+300,None,member.id)
        panel.accounts.accounts["tech"]=dict(name="Test",guilds=[(g.id,g.name,False)])
        def headers(sid):
            return {"Cookie":panel.cookie+"="+sid,"Origin":"https://bunker.test"}
        with patch.object(panel.access,"allowed",return_value=True),patch.object(panel.access,"restore"):
            async with TestClient(TestServer(app)) as client:
                async def post(sid,action,body,code):
                    res=await client.post("/api/"+action,json=body,headers=headers(sid))
                    assert res.status==code,(action,res.status,await res.text())
                    return await res.json() if code==200 else None
                async def state(sid,code=200):
                    res=await client.get("/api/state",headers=headers(sid))
                    assert res.status==code,(res.status,await res.text())
                    return await res.json() if code==200 else None
                old=await state("owner")
                assert old["config"]["bindings"]["Основа"]==dict(primary="10",extra=[])
                body=dict(gid=str(g.id),version=old["version"],rev=old["rev"])
                def link(value,*more):
                    return dict(primary=str(value),extra=list(map(str,more)))
                for bad in (link(12,12),link(12,10),link(12,999),link(12,g.id)):
                    await post("owner","save",dict(body,sections=dict(bindings={"Комбатер":bad})),400)
                await post("owner","save",dict(body,sections=dict(matrix={"unknown":[]})),400)
                bindings={"Комбатер":link(11,12,15),roles.TECH:link(13,14),"Офицер":link(16,17)}
                rules={"alarm":["Комбатер"],"play":["Комбатер"],"wipe":[],"web.analytics":["Комбатер"]}
                saved=await post("owner","save",dict(body,sections=dict(bindings=bindings,matrix=rules)),200)
                assert saved["config"]["bindings"]["Комбатер"]==bindings["Комбатер"]
                assert s["roles"]["Комбатер"]==11 and s["permission_history"][-1]["actor"]=="2"
                await post("owner","save",dict(body,sections=dict(matrix={})),409)
                await post("tech","choose",dict(gid=str(g.id+1)),403)
                await post("tech","choose",dict(gid=str(g.id)),200)
                await state("tech")
                await post("tech","developer",dict(op="plan",gid=str(g.id),plan="Pro"),403)
                await post("tech","developer",dict(op="license_history",gid=str(g.id)),403)
                interaction=N(guild=g,user=member)
                ac.authorize(s,interaction,"wipe")
                rejected(lambda:ac.authorize(s,interaction,"play"))
                member.roles=[role[14]]
                await state("tech")
                assert roles.admin(bot,g,4)
                member.roles=[role[15]]
                await state("tech",403)
                assert not roles.admin(bot,g,4)
                assert bunker_studio.grants(bot,g,4)=={"analytics"}
                ac.authorize(s,interaction,"alarm")
                rejected(lambda:ac.authorize(s,interaction,"play"))
                member.roles=[]
                assert not bunker_studio.grants(bot,g,4)
                rejected(lambda:ac.authorize(s,interaction,"alarm"))
                member.roles=[role[17]]
                assert ac.level(s,member)==2
                rejected(lambda:ac.authorize(s,interaction,"alarm"))
                assert not roles.admin(bot,N(id=g.id+1,owner_id=4),4)
                member.roles=[role[12]]
                roles.refresh(bot,g,11)
                assert "Комбатер" not in s["roles"] and ac.role_ids(s,"Комбатер")=={12,15}
                assert "Комбатер" in s["role_attention"]
                assert ac.matches({"roles":{"Фармила":12}},member,["Фермер / Крафтер"])
                # Only a bot-created object with a matching last-written snapshot is reconciled.
                ch=N(id=201,overwrites_for=lambda r:discord.PermissionOverwrite(),
                     set_permissions=AsyncMock(),permissions_for=lambda m:discord.Permissions.all())
                g.get_channel=lambda cid:ch if cid==201 else None
                s["channels"]["управление"]=201
                await bot.sync_access(bot,g)
                ch.set_permissions.assert_not_awaited()
                bot.track_access(s,ch,"ШТАБ","управление",False,{},g)
                await bot.sync_access(bot,g)
                assert {call.args[0].id for call in ch.set_permissions.await_args_list}=={13,14,16,17}
                ch.set_permissions.reset_mock()
                s["role_links"]["Офицер"]=[]
                ch.overwrites_for=lambda r:discord.PermissionOverwrite(view_channel=False)
                await bot.sync_access(bot,g)
                ch.set_permissions.assert_not_awaited()
                assert s["access_warnings"]
                panel.sessions.clear()
                panel.accounts.accounts.clear()
        bot.journal.sql.close()
        bot.db.db.close()
        panel.access.db().close()
        panel.access.DB=None
        print("OK • multiple bindings, matrix, guild isolation, revocation, tiers, channel ownership")


if __name__=="__main__":
    asyncio.run(run())
