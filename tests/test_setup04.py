"""Isolated API with real guild store and structural Discord doubles."""
import asyncio, contextlib, os, tempfile, time
from pathlib import Path
from unittest.mock import patch, AsyncMock, Mock
from types import SimpleNamespace as N
import discord as d
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from cryptography.fernet import Fernet
import bunker_setup as wizard
import bunker_releases as releases
import bunker_web as panel
from core.host import Gateway
from tests.test_hub4 import guild
from tests.test_roles03 import Role


async def run():
    with tempfile.TemporaryDirectory() as work, contextlib.chdir(work), patch.dict(os.environ,BUNKER_KEY=Fernet.generate_key().decode()), patch.object(panel.access,"allowed",return_value=True), patch.object(panel.access,"plan",return_value=dict(name="Basic",disabled=["music"])):
        host=Gateway()
        g=guild()
        g.me=Role(g,80)
        g.default_role=Role(g,g.id)
        g.me.top_role=100
        g.me.guild_permissions=d.Permissions.all()
        g.get_role=lambda rid:None
        host.get_guild=lambda gid:g if gid==g.id else None
        b=host.mount(g,Path("data"))
        s=b.s
        b.bot.get_guild=host.get_guild
        objects={}
        g.get_channel=objects.get
        msgs={}
        async def history(limit):
            for m in msgs.values():
                yield m
        async def send(content,**opts):
            msgs[1]=N(id=1,author=g.me,content=content,delete=AsyncMock())
            return msgs[1]
        async def create(name,overwrites,category=None,**kw):
            cid=len(objects)+100
            c=N(id=cid,name=name,type=d.ChannelType.text if category else d.ChannelType.category,
                category_id=category.id if category else None,guild=g,position=1,overwrites=overwrites,
                history=history,send=send,channels=[],fetch_message=AsyncMock(side_effect=msgs.get),
                permissions_for=lambda r:d.Permissions.none() if r==g.default_role else d.Permissions.all())
            async def delete(**kw):
                objects.pop(cid)
                if category:
                    category.channels.remove(c)
            c.delete=delete
            objects[cid]=c
            if category:
                category.channels.append(c)
            return c
        g.create_category=g.create_text_channel=create
        await wizard.bootstrap(b,g)
        await wizard.bootstrap(b,g)
        assert len(objects)==2 and len(msgs)==1 and not s["ready"] and not s["roles"],s.get("guild")
        assert "JG4DFsv2eX" in msgs[1].content
        assert not objects[100].overwrites[g.default_role].view_channel
        app=web.Application()
        panel.mount(app,host,"bunker.test")
        panel.sessions["setup"]=(time.monotonic()+300,g,g.owner_id)
        headers={"Cookie":panel.cookie+"=setup","Origin":"https://bunker.test"}
        async def publish(c,key,*args):
            assert key=="управление"
            msgs[2]=N(id=2,author=g.me,content="",components=[N(children=[N(custom_id="b7:refresh")])])
            s["panels"][key]={"id":2,"sig":"ok"}
        b.publish=publish
        async with TestClient(TestServer(app)) as client:
            async def call(code=200,**opts):
                data=dict(op="preview",kind="install",selected=["hq"],gid=str(g.id),rev=s.get("rev8",0))
                data.update(opts)
                res=await client.post("/api/installation",headers=headers,json=data)
                assert res.status==code,(res.status,await res.text())
                if code==200:
                    return await res.json()
            await call(409,gid="10")
            await call(400,selected=["music"])
            first=await call(selected=["updates"])
            assert len(objects)==2
            s["rev8"]=s.get("rev8",0)+1
            await call(400,op="apply",token=first["token"])
            first=await call(selected=["updates"])
            b.publish=AsyncMock(side_effect=RuntimeError("simulated failure"))
            await call(409,op="apply",token=first["token"])
            assert len(objects)==3 and s["pending04"] and not b.busy
            b.publish=publish
            first=await call(selected=["updates"])
            await call(op="apply",token=first["token"])
            assert len(objects)==3 and not s.get("pending04") and not s.get("intro04")
            msgs[1].delete.assert_awaited_once()
            s["release_cursor"]=7
            async def click(key, uid=g.owner_id):
                i=N(guild=g,user=N(id=uid),channel_id=102,response=N(defer=AsyncMock()),followup=N(send=AsyncMock()))
                await releases.interact(b,i,key)
                result=i.followup.send.call_args
                assert result.kwargs["ephemeral"]
                assert "view" not in result.kwargs or isinstance(result.kwargs["view"],d.ui.View)
                return result.args[0],result.kwargs.get("view")
            with patch.object(releases,"history",return_value=[dict(seq=7,date="test")]):
                start="b7:release:7:preview"
                assert "старое" in (await click("b7:release:6:preview"))[0]
                assert "Только" in (await click(start,uid=999))[0]
                _,view=await click(start)
                confirm=view.children[0].custom_id
                rev=s["rev8"]
                g.owner_id=333
                assert "Только" in (await click(confirm))[0]
                g.owner_id=2
                s["disabled8"]["updates"]=True
                assert "отключены" in (await click(confirm))[0]
                s["disabled8"].pop("updates")
                token,_,gid,plan=b.release_plans[g.owner_id]
                b.release_plans[g.owner_id]=(token,0,gid,plan)
                assert "предпросмотр" in (await click(confirm))[0]
                _,view=await click(start)
                confirm=view.children[0].custom_id
                assert "предпросмотр" in (await click(confirm+"x"))[0]
                assert s["rev8"]==rev
                assert "завершено" in (await click(confirm))[0]
                assert "уже обновлены" in (await click(confirm))[0]
                assert s["rev8"]==rev+1 and len(objects)==3
            await call(400,op="apply",token=first["token"])
            await call(400,op="apply",token=(await call())["token"])
            s["cool04"]=0
            await call(op="apply",token=(await call())["token"])
            assert len(objects)==3 and "updates" not in s["installation_sections"]
            reg=s["owned04"].pop("102")
            await call(400,kind="remove",target="updates")
            s["owned04"]["102"]=reg
            plan=await call(kind="remove",target="updates")
            await call(op="apply",token=plan["token"])
            assert list(objects)==[100,101] and "обновления" not in s["channels"]
            assert list(Path("data").glob("snapshot-*/server.json"))
            s["cool04"]=0
            s["cats"]["КПП"]=9999
            g.features=[]
            s["channels"]["вступить-в-клан"]=8888
            s["roles"].update({name:200+i for i,name in enumerate(wizard.policy.REQUIRED["clan"]["roles"])})
            g.get_role=lambda rid:Role(g,rid) if rid else None
            b.publish=AsyncMock()
            plan=await call(selected=["clan"])
            assert "Создать • КПП" in plan["lines"] and s["cats"]["КПП"]==9999
            await call(op="apply",token=plan["token"])
            assert s["cats"]["КПП"] in objects and s["channels"]["вступить-в-клан"] in objects
            old=set(objects)
            b.deactivate_panel=AsyncMock()
            s["cool04"]=0
            plan=await call(kind="fresh",selected=["wipe_center"])
            assert old==set(objects)
            await call(op="apply",token=plan["token"])
            assert old<=objects.keys() and s["channels"]["управление"] not in old
            b.deactivate_panel.assert_any_await(g,"управление")
            assert s["channels"]["вайпы"] in objects and "сборы" not in s["channels"]
            assert "КПП" not in s["cats"] and "events" in s["installation_disabled"]
            s["cool04"]=0
            i=N(guild=g,user=N(id=g.owner_id),channel_id=101)
            with patch.object(b.console8,'ask',new_callable=AsyncMock) as ask, patch.object(b,'reply',new_callable=AsyncMock):
                await b.console8.setup_wizard(b,i,['minimal'],None,False)
                token=ask.await_args.args[3]
                await b.console8.setup_wizard(b,i,['minimal'],token,True)
                assert s['installation_sections']==['hq']
            await call(400,op="apply",token=plan["token"])
        await host.detach(g.id)
        print("OK • bootstrap, preview, scope, tariff, retry, cooldown, owned IDs, backup")


if __name__=="__main__":
    asyncio.run(run())
