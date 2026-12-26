import os, asyncio, tempfile, json
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, patch
from cryptography.fernet import Fernet
from core.host import package

async def run():
    b=package("safecheck")
    with tempfile.TemporaryDirectory() as td, patch.dict(os.environ,BUNKER_KEY=Fernet.generate_key().decode()):
        b.init(td)
        b.register()
        assert b.tree.get_command("codes")
        v=b.vault
        b.s.update(guild=101,roles={"Основа":11,"Офицер":12,"Лидер":13,"Рекрут":14})
        g=N(id=101,owner_id=1,get_role=lambda r:N(id=r,is_default=lambda:False,mention=f"<@&{r}>"))
        def interaction(uid):
            u=N(id=uid,bot=False,guild=g,roles=[N(id=uid)],display_name="Test")
            return N(guild=g,user=u,channel_id=99,channel=N(name="safe"),extras={},data={},
                     response=N(defer=AsyncMock(),send_modal=AsyncMock(),is_done=lambda:True),
                     followup=N(send=AsyncMock()))
        async def click(key,x=None,uid=1,vals=()):
            i=interaction(uid)
            i.data["values"]=vals
            await b.handle(i,key,x)
            return i
        async def approve(key,vals=()):
            i=await click(key,vals=vals)
            ref=i.followup.send.call_args.kwargs["view"].children[0].custom_id
            assert ref.startswith("b7:yes8.")
            await click(ref[3:])
            return ref
        i=await click("vault9.menu")
        assert i.followup.send.call_args.kwargs["ephemeral"]
        for uid in (1,11):
            empty=await click("vault9",uid=uid)
            sent=empty.followup.send.call_args
            assert "view" not in sent.kwargs and sent.kwargs["ephemeral"]
            assert not b.s.get("safe_history")
        import sqlite3
        before=b.s.copy()
        with patch.object(b.db,"save",side_effect=sqlite3.OperationalError("locked")):
            try:
                await v.route(b,interaction(1),["add","0","-"],["Test","0123"],False)
            except sqlite3.OperationalError:
                assert b.s==before
            else:
                raise AssertionError("Expected rollback")
        i=await click("vault9.add.0")
        assert i.response.send_modal.call_args.args[0].custom_id=="b8form:vault9.add.0.-"
        await click("vault9.add.0.-",["OuterTest","0123"],uid=13)
        rows=v.load(b.s,101)
        rid=next(iter(rows))
        assert rows[rid]==["OuterTest","0123"] and "OuterTest" not in json.dumps(b.s)
        assert not any("OuterTest" in str(row) for row in b.journal.sql.execute("SELECT * FROM ops8"))
        await click("vault9.add.0.-",["Conflict","0001"])
        assert v.load(b.s,101)==rows
        for uid in (12,11,14,100):
            await click("vault9.reset.1",uid=uid)
            assert not b.console8.pending
        i=await click("vault9",uid=11)
        assert "0123" in i.followup.send.call_args.args[0] and b.s["safe_history"][-1][0]==11
        await approve("vault9.access.1",["12"])
        assert not v.allowed(b.s,interaction(11).user)
        assert v.allowed(b.s,interaction(12).user)
        await click("vault9.edit.2."+rid,["Inner","1234"])
        assert v.load(b.s,101)[rid]==["Inner","1234"]
        await approve("vault9.generate.3."+rid)
        assert v.load(b.s,101)[rid][1]!="1234"
        channel=N(send=AsyncMock())
        with patch.object(b,"chan",return_value=channel):
            await approve("vault9.notify.4")
            assert "Inner" not in channel.send.call_args.args[0] and v.load(b.s,101)[rid][1] not in channel.send.call_args.args[0]
        try:
            v.load(dict(b.s,guild=202),202)
        except ValueError:
            print("OK • изоляция серверов")
        else:
            raise AssertionError
        await approve("vault9.delete.4."+rid)
        assert not v.load(b.s,101)
        await click("vault9.add.5.-",["Base","0010"])
        ref=await approve("vault9.reset.6")
        await click(ref[3:])
        assert b.s['safe_rev']==7 and not v.load(b.s,101)
        lost=interaction(1)
        lost.followup.send.side_effect=TimeoutError()
        try:
            await v.route(b,lost,["add","7","-"],["Test","0123"],False)
        except ValueError as exc:
            assert "уже сохранены" in str(exc)
        else:
            raise AssertionError("Expected missing Discord acknowledgement")
        assert b.s["safe_rev"]==8 and len(v.load(b.s,101))==1
        # Both interactions reach the Discord defer before either writes.
        barrier=asyncio.Barrier(2)
        async def edit_same_revision(uid):
            i=interaction(uid)
            async def defer(**kw):
                await barrier.wait()
            i.response.defer=defer
            await v.route(b,i,["add","8","-"],[f"Entry {uid}","0234"],False)
        results=await asyncio.wait_for(asyncio.gather(
            edit_same_revision(1),edit_same_revision(13),return_exceptions=True),timeout=3)
        assert results.count(None)==1 and sum(isinstance(r,ValueError) for r in results)==1
        assert b.s["safe_rev"]==9 and len(v.load(b.s,101))==2
        revoked=interaction(12)
        async def revoke(**kw):
            b.s["safe_roles"]=[]
        revoked.response.defer=revoke
        try:
            await v.route(b,revoked,[],None,False)
        except ValueError:
            revoked.followup.send.assert_not_awaited()
        else:
            raise AssertionError("Access was revoked during defer")
        assert v.parse("🏠 Дом — 0010\nБаза: 0020")
        print("OK • права, форма, выдача, журнал, генерация, оповещение, удаление, сброс, повтор")
if __name__=="__main__":
    asyncio.run(run())
