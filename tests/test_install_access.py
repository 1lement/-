"""Network-free tests with isolated storage."""
import sys,contextlib,tempfile,asyncio
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch,AsyncMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bunker_access as a
from aiohttp import web

async def run():
    with tempfile.TemporaryDirectory() as tmp,contextlib.chdir(tmp),patch.dict(a.os.environ,BUNKER_DEVELOPER_ID="111111111111111111"):
        old=N(id=123456789012345678,name="Old")
        new=234567890123456789
        sender=AsyncMock()
        host=N(guilds=[old],apps={},get_guild=lambda i:old if i==old.id else None,get_user=lambda i:N(send=sender))
        a.initialize(host)
        assert a.allowed(old.id) and not a.allowed(new)
        data=dict(gid=str(new),description="Rust clan recruitment",count=4,
                  invite="https://discord.gg/example",contact="Player")
        user=dict(name="Player",guilds=[(new,"Test",False)])
        try:
            await a.apply(host,2,user,data,"localhost")
        except web.HTTPBadRequest:
            pass
        else:
            raise AssertionError("no permissions")
        user["guilds"][0]=(new,"Test",True)
        await a.apply(host,2,user,data,"localhost")
        sender.assert_awaited_once()
        assert a.grant(new)["status"]=="pending" and not a.allowed(new)
        def decide(status):
            a.admin(host,dict(op="decide",gid=str(new),status=status,updated=a.grant(new)["updated"],days=1,reason="Test"),{}, {})
        decide("active")
        assert a.allowed(new)
        a.db().execute("UPDATE grants SET expires=1 WHERE gid=?",(str(new),))
        assert not a.allowed(new)
        decide("paused")
        assert not a.allowed(new) and a.allowed(old.id)
        host.guilds.append(N(id=new,name="Test"))
        a.initialize(host)
        assert not a.allowed(new)
        a.persist("temporary",2,user)
        sessions,accounts={},{}
        a.restore("temporary",sessions,accounts)
        assert sessions["temporary"][2]==2
        a.forget("temporary")
        a.restore("temporary",sessions,accounts)
        assert not sessions and not accounts
        a.db().close()
        a.DB=None
        print("OK · grants, permissions, notifications, expiry, suspension, session revocation")

if __name__=="__main__":
    asyncio.run(run())
