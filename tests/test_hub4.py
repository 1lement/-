import os,sys,asyncio,time,tempfile,contextlib
from pathlib import Path
from unittest.mock import AsyncMock
from types import SimpleNamespace as N
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core.host import Gateway
import bunker_hub as hub
import bunker_access as a
import bunker_guard
from cryptography.fernet import Fernet
from aiohttp import web

def guild():
    g=N(id=123456789012345678,owner_id=2,roles=[],categories=[],channels=[],member_count=1,name="Rust",features=["COMMUNITY"],unavailable=False)
    m=N(id=2,guild=g,display_name="Лидер",bot=False,roles=[],display_avatar=N(url=""),joined_at=None,voice=None)
    g.members=[m]
    g.get_member=lambda uid:m if uid==2 else None
    g.get_channel=lambda cid:None
    g.me=N(id=7,top_role=100,guild_permissions=N(administrator=True))
    g.default_role=None
    return g

async def run():
    with tempfile.TemporaryDirectory() as td,contextlib.chdir(td):
        os.environ["BUNKER_KEY"]=Fernet.generate_key().decode()
        host=Gateway()
        g=guild()
        b=host.mount(g,Path("data"))
        s=b.s
        s.update(guild=g.id,ready=True)
        a.initialize(N(guilds=[g]))
        bunker_guard.backup(Path("data"))
        assert list(Path("data/backups/panel").glob("*.db"))
        a.db().close()
        a.DB=None
        Path("data/bunker-access.db").rename("saved.db")
        a.initialize(N(guilds=[g]))
        assert not a.allowed(g.id)
        a.db().close()
        a.DB=None
        async def edit(op,**v):
            return await hub.handle(b,g,2,dict(op=op,rev=s.get("rev8",0),safeRev=s.get("safe_rev",0),value=v))
        try:
            cfg=hub.view(b,g)["config"]
            cfg.update(blockvac=True,trial=3)
            await edit("config",**cfg)
            assert s["plus"]["trial"]==3
            s["channels"].update({"сборы":501,"Рейд":502})
            g.get_channel={501:N(id=501),502:N(id=502)}.get
            await edit("calendar",name="Проверка",kind="Рейд",next=int(time.time())+10800,duration=60,size=24,must=True,room="Рейд",repeat=7)
            b.db.online.add("2")
            b.plus.schedule(b,int(time.time()))
            b.plus.schedule(b,int(time.time()))
            assert len(s["events"])==1
            key=next(iter(s["events"]))
            await edit("team",key=key,user="2",team="Лидер")
            assert hub.view(b,g)["events"][0]["people"][0]["team"]=="Лидер"
            s["cases"]["1"]=dict(type="apply",u="2",c=42,closed=False,signal="Заявка")
            await edit("interview",key="1",when=int(time.time())+1000)
            await edit("note",key="2",note="Тест")
            assert hub.details(b,g,"2")["note"]=="Тест"
            s["safe_box"]=b.vault.seal(g.id,{"a":["База","5921"]})
            await edit("object",key="a",base="База",until=0,users=["2"])
            assert "5921" not in str(hub.view(b,g))
            p=b.db.user("2")
            p["bp"]=300
            p["days"][b.plus.day(time.time())]=dict(voice=10800)
            b.plus.rewards(b)
            amount=p["scrap"]
            b.plus.rewards(b)
            assert p["scrap"]==amount and amount>=125
            try:
                await edit("config",**dict(cfg,servers="https://invalid"))
            except web.HTTPBadRequest:
                pass
            else:
                raise AssertionError
            print("OK • recovery, settings, schedule, roster, interview, vault, rewards")
        finally:
            await host.detach(g.id)

if __name__=="__main__":
    asyncio.run(run())
