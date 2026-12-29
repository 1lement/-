"""Run real tournament workflow on an in-memory Discord guild. No network."""
import asyncio
import json
import time
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, patch
import discord as d
import pytest
from aiohttp import web
from core.host import package


class Item:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class Guild:
    unavailable = False
    id, owner_id = 777, 10

    def __init__(self):
        self.seq = 90
        self.default_role=Item(id=self.id)
        self.roles={}
        self.objs={}
        self.members=[Item(id=i,display_name="Игрок "+str(i),guild=self,bot=False,roles=[],
                           guild_permissions=d.Permissions.none()) for i in range(1,13)]
        self.me=Item(id=99,guild=self,bot=True,guild_permissions=d.Permissions.all())
        for m in self.members:
            async def add(r,reason,m=m):
                if r not in m.roles:
                    m.roles.append(r)
            async def remove(r,reason,m=m):
                m.roles.remove(r)
            m.add_roles=AsyncMock(side_effect=add)
            m.remove_roles=AsyncMock(side_effect=remove)
        self.get_channel=self.objs.get
        self.get_role=self.roles.get

    @property
    def channels(self):
        return list(self.objs.values())

    def get_member(self,uid):
        return next((m for m in self.members if m.id==uid),None)

    async def create_role(self,name,**kwargs):
        self.seq+=1
        role=Item(id=self.seq,guild=self,name=name,managed=False,permissions=kwargs["permissions"],is_assignable=lambda:True)
        async def delete_role(**kw):
            self.roles.pop(role.id)
            for m in self.members:
                if role in m.roles:
                    m.roles.remove(role)
        role.delete=AsyncMock(side_effect=delete_role)
        self.roles[role.id]=role
        return role

    async def create(self,kind,name,category=None,overwrites=None,**kw):
        self.seq+=1
        ch=Item(name=name,id=self.seq,type=kind,guild=self,category_id=category.id if category else None,
                overwrites=overwrites or {},permissions_for=lambda m:m.guild_permissions,
                fetch_message=AsyncMock(),purge=AsyncMock(),send=AsyncMock(return_value=N(id=self.seq+1000)))
        ch.get_partial_message=lambda mid:ch
        ch.delete=AsyncMock(side_effect=lambda **kw:self.objs.pop(ch.id))
        async def edit(**changes):
            if "overwrites" in changes:
                ch.overwrites=changes["overwrites"]
            if "category" in changes:
                ch.category_id=changes["category"].id
        ch.edit=AsyncMock(side_effect=edit)
        self.objs[ch.id]=ch
        return ch

    async def create_category(self,*a,**kw):
        return await self.create(d.ChannelType.category,*a,**kw)

    async def create_text_channel(self,*a,**kw):
        return await self.create(d.ChannelType.text,*a,**kw)

    async def create_voice_channel(self,*a,**kw):
        return await self.create(d.ChannelType.voice,*a,**kw)

    async def fetch_channel(self,cid):
        if cid not in self.objs:
            raise d.NotFound(N(status=404,reason="Missing"),"Missing")
        return self.objs[cid]

    async def fetch_roles(self):
        return list(self.roles.values())


async def fixture(name):
    b=package("cup8"+name)
    b.db=b.Store(":memory:")
    b.s=b.db.s
    g=Guild()
    cat=await g.create_category("УВЕДОМЛЕНИЯ")
    ch=await g.create_text_channel("турниры",category=cat)
    ceo=await g.create_role("CEO Лидер",permissions=d.Permissions.none())
    g.get_member(11).roles.append(ceo)
    b.s.update(guild=g.id,ready=True,safe_install=True,installation_sections=["hq","cups"],
               channels={"турниры":ch.id},cats={"УВЕДОМЛЕНИЯ":cat.id},roles={"Офицер":ceo.id})
    b.db.online={str(i) for i in range(1,10)}
    b.lock=asyncio.Lock()
    return b,g


async def request(b,g,op,**kw):
    c=b.s.get("cup",{})
    return await b.cup_control.web_action(b,g,g.owner_id,dict(op=op,id=c.get("id"),revision=c.get("revision",0),value=kw))


async def launch(b,g,num=4,mode="personal",cleanup=0):
    await request(b,g,"create",name="Bunker Cup",info="Финал",size=num,delay=30,host="12",
                  start=int(time.time())+180,mode=mode,cleanup=cleanup)
    c=b.s["cup"]
    for uid in range(1,num+1):
        for op in ("join","ready"):
            b.cup_control.operate(b,g,c,uid,"Player "+str(uid),[c["id"],op],False)
    await b.cup_control.service(b,g)
    c["start"]=int(time.time())-1
    await b.cup_control.service(b,g)
    return c


def play(b,g,c,winner):
    a,j,p=next(b.arena.matches(c))
    pick=str(winner) if str(winner) in p else p[0]
    host=g.get_member(12)
    opts=[f"cup.{c['id']}.confirm.{a}.{j}.{pick}|choose"]
    for _ in range(2):
        args=opts[0].split("|")[0].split(".")[1:]
        _,opts=b.cup_control.operate(b,g,c,host.id,host.display_name,args,True)
    with pytest.raises(ValueError):
        b.cup_control.operate(b,g,c,host.id,host.display_name,args,True)


def run(fn):
    async def scenario():
        b,g=await fixture(fn.__name__)
        try:
            with patch.object(b.arena.render_budget,"render",AsyncMock(return_value=b"gif")):
                await fn(b,g)
        finally:
            b.db.db.close()
    asyncio.run(scenario())


def test_title_persists_across_cups():
    async def titles(b,g):
        other=await g.create_role("🏆 Победитель турнира",permissions=d.Permissions.none())
        previous=None
        for winner in (1,2,1):
            c=await launch(b,g)
            assert c["phase"]=="live" and not c.get("fault")
            assert len(c["resources"])==9
            priv=g.get_channel(c["resources"]["u1"])
            assert priv.overwrites[g.get_member(1)].connect
            assert g.get_member(2) not in priv.overwrites
            assert g.get_member(12) in priv.overwrites
            assert g.get_role(b.s["roles"]["Офицер"]) in priv.overwrites
            assert g.get_role(c["temp_role"]) not in priv.overwrites
            assert g.default_role in priv.overwrites and not priv.overwrites[g.default_role].view_channel
            assert b.cup_control.manager(b.s,g,g.get_member(12),c)
            assert not b.cup_control.manager(b.s,g,g.get_member(5),c)
            if previous:
                assert previous not in priv.overwrites
            while c["phase"]=="live":
                play(b,g,c,winner)
                await b.cup_control.service(b,g)
            assert c["cleaned"] and not c["resources"] and len(g.channels)==2
            role=g.get_role(b.s["cup_title_id"])
            assert role and not role.permissions.value and role is not other
            if previous:
                assert role is previous and role in g.get_member(1).roles and role in g.get_member(2).roles
            previous=role
            assert role in g.get_member(winner).roles
            assert len(g.roles)==3 and other in g.roles.values()
        assert len(b.s["cups"])==2 and (await request(b,g,"view"))["winners"][0]["wins"]==2
    run(titles)


def test_tournament_restart_and_controls():
    async def restart(b,g):
        create=g.create_voice_channel
        with patch.object(g,"create_voice_channel",AsyncMock(side_effect=OSError("interrupted"))):
            c=await launch(b,g,5,"pair",5)
        assert c["fault"] and c["phase"]=="preparing"
        saved=c["resources"].copy()
        b.s=b.db.s=json.loads(json.dumps(b.s))
        c=b.s["cup"]
        await request(b,g,"repair")
        await b.cup_control.service(b,g)
        assert not c.get("fault") and saved.items()<=c["resources"].items()
        assert len([k for k in c["resources"] if k.startswith("m")])==len(list(b.arena.matches(c)))
        assert len(g.roles)==2 and len(c["ready"])==5
        lost=c["resources"]["wait"]
        g.objs.pop(lost)
        await b.cup_control.service(b,g)
        assert lost!=c["resources"]["wait"]
        a,j,p=next(b.arena.matches(c))
        await request(b,g,"pause")
        with pytest.raises(web.HTTPBadRequest):
            await request(b,g,"win",round=a,slot=j,player=p[0])
        await request(b,g,"resume")
        await request(b,g,"disqualify",round=a,slot=j,player=p[0])
        await b.cup_control.service(b,g)
        assert p[0] not in b.cup_control.rooms.active_players(c)
        await request(b,g,"revert")
        await b.cup_control.service(b,g)
        assert p[0] in b.cup_control.rooms.active_players(c)
        with pytest.raises(web.HTTPConflict):
            await b.cup_control.web_action(b,g,g.owner_id,dict(op="abort",id=c["id"],revision=0))
        with pytest.raises(web.HTTPForbidden):
            await b.cup_control.web_action(b,g,2,dict(op="view"))
        foreign=await create("Свой канал")
        b.s["installation_sections"]=["hq"]
        await b.cup_control.service(b,g)
        assert c["phase"]=="live" and c["resources"] and c["fault"]
        await request(b,g,"abort")
        await b.cup_control.service(b,g)
        assert c["phase"]=="cancelled" and c["cleaned"] and g.get_channel(foreign.id)
        assert not b.s.get("cup_title_id")
    run(restart)


def test_title_failure_does_not_block_cleanup():
    async def award(b,g):
        c=await launch(b,g,2,cleanup=5)
        play(b,g,c,1)
        with patch.object(g.get_member(1),"add_roles",AsyncMock(side_effect=OSError())):
            await b.cup_control.service(b,g)
            assert c["resources"] and b.s.get("cup_awards")
            c["cleanup_at"]=1
            await b.cup_control.service(b,g)
            assert c["cleaned"] and b.s.get("cup_award_error")
        await request(b,g,"repair")
        await b.cup_control.service(b,g)
        assert not b.s.get("cup_awards") and g.get_role(b.s["cup_title_id"]) in g.get_member(1).roles
        c=await launch(b,g,3)
        await request(b,g,"abort")
        await b.cup_control.service(b,g)
        assert c["cleaned"] and len(g.channels)==2 and len(g.roles)==2
    run(award)


def test_discord_host_without_staff_role_and_cleanup_retry():
    async def buttons(b,g):
        c=await launch(b,g,2,cleanup=0)
        async def interact(uid,key):
            user=g.get_member(uid)
            i=N(guild=g,user=user,channel=g.get_channel(b.s["channels"]["турниры"]),channel_id=92,
                type=d.InteractionType.component,data={},extras={},application_id=99,
                message=N(author=g.me,flags=N(ephemeral=True)),response=N(type=None,defer=AsyncMock()))
            with patch.object(b,"reply",AsyncMock()) as reply,patch.object(b.answers76,"error",AsyncMock()) as err, \
                    patch.object(b,"journal",N(action=lambda *_:None),create=True):
                await b.handle(i,"cup."+c["id"]+"."+key)
                if err.await_count:
                    raise err.await_args.args[-1]
                return reply.await_args.args
        with pytest.raises(ValueError):
            await interact(2,"manage")
        menu=await interact(12,"manage")
        assert any(".result|" in btn for btn in menu[-1])
        match=await interact(12,"result")
        for _ in range(3):
            key=match[-1][0].split("|")[0].split(".",2)[-1]
            match=await interact(12,key)
        assert c["phase"]=="done"
        ch=g.get_channel(c["resources"]["chat"])
        with patch.object(ch,"delete",AsyncMock(side_effect=OSError("interrupted"))):
            await b.cup_control.service(b,g)
        assert c["fault"] and b.s.get("cup_honours") and "chat" in c["resources"]
        c["retry"]=0
        await b.cup_control.service(b,g)
        assert c["cleaned"] and len(g.channels)==2
    run(buttons)


def test_too_few_players_and_recovery_of_deleted_title():
    async def recover(b,g):
        c=await launch(b,g,2,cleanup=0)
        play(b,g,c,1)
        await b.cup_control.service(b,g)
        deleted=g.roles.pop(b.s["cup_title_id"])
        g.get_member(1).roles.remove(deleted)
        await request(b,g,"repair")
        await b.cup_control.service(b,g)
        assert b.s["cup_title_id"]!=deleted.id
        assert g.get_role(b.s["cup_title_id"]) in g.get_member(1).roles
        await request(b,g,"create",name="Short",info="Финал",size=8,delay=30,host="12",start=int(time.time())+180)
        c=b.s["cup"]
        c["start"]=int(time.time())-1
        await b.cup_control.service(b,g)
        assert c["phase"]=="short" and c["cleaned"] and not c.get("resources")
        assert len(g.roles)==2 and len(g.channels)==2
    run(recover)
