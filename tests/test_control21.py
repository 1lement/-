"""Network-free 2.1 checks; a small explicit transport double, not Discord API."""
import asyncio
import contextlib
import importlib
import io
import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace as N
from unittest.mock import AsyncMock, patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from PIL import Image
import bunker_access as a
import bunker_config as config
import bunker_web as panel

ROOT=Path(__file__).resolve().parents[1]
DEV='111111111111111111'
UID='222222222222222222'
GID='333333333333333333'
SECOND='444444444444444444'


class Embed:
    def __init__(self,**kwargs): self.data=kwargs; self.fields=[]
    def add_field(self,**kwargs): self.fields.append(kwargs)
    def set_footer(self,**kwargs): self.footer=kwargs


class View:
    def __init__(self,timeout=None): self.children=[]
    def add_item(self,item): self.children.append(item)
    def stop(self): pass


def transport_double():
    return N(Embed=Embed,ui=N(View=View,Button=lambda **kwargs:N(**kwargs)),
        ButtonStyle=N(danger=4,primary=1),AllowedMentions=N(none=lambda:None))


async def access_checks():
    with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), patch.dict(os.environ,
        BUNKER_DEVELOPER_ID=DEV, DISCORD_CLIENT_ID='555555555555555555'), patch.dict(sys.modules,discord=transport_double()):
        developer=AsyncMock(side_effect=RuntimeError('transport unavailable'))
        recipient=AsyncMock(return_value=N(id=987))
        guild=N(id=int(GID),name='Redoubt',owner_id=int(UID),members=[],member_count=0,unavailable=False)
        host=N(guilds=[],apps={},latency=0.1, intents=N(presences=False),
               get_guild=lambda i:guild if i==guild.id else None,
               get_user=lambda i:N(send=developer if i==int(DEV) else recipient),is_ready=lambda:True)
        account=dict(name='Candidate',guilds=[(int(GID),'Redoubt',True),(int(SECOND),'Second',True)])
        form=dict(gid=GID,count=15,description='Rust clan application',invite='discord.gg/example',contact='Candidate')
        a.initialize(host)
        result=await a.apply(host,int(UID),account,form,'bunker.test')
        assert result['ok'] and not result['delivered']
        row=a.db().execute('SELECT * FROM applications WHERE gid=?',(GID,)).fetchone()
        assert row['dm_attempts']==1 and row['dm_error']=='RuntimeError' and not row['dm_message_id']
        developer.side_effect=None; developer.return_value=N(id=123)
        a.db().execute('UPDATE applications SET dm_next_retry=0 WHERE gid=?',(GID,))
        await a.retry_dev_requests(host,GID)
        assert a.db().execute('SELECT dm_message_id FROM applications WHERE gid=?',(GID,)).fetchone()[0]=='123'
        await a.retry_dev_requests(host,GID)
        assert developer.await_count==2
        try: a.dm_decide(host,UID,GID,'30',123)
        except web.HTTPForbidden: pass
        else: raise AssertionError('unauthorized approval')
        # Developer-only endpoint, including approve-and-send and hidden profiles.
        app=web.Application();panel.mount(app,host,'bunker.test')
        a.persist('dev',DEV,dict(name='Developer',guilds=[]))
        headers={'Origin':'https://bunker.test','Cookie':panel.cookie+'=dev'}
        async with TestClient(TestServer(app)) as client:
            assert (await client.get('/developer')).status==403
            assert (await client.get('/developer',headers=headers)).status==200
            cms=dict(op='home_content',**a.HOME_DEFAULTS)
            assert (await (await client.get('/api/home-content')).json())['winter']
            assert (await client.post('/api/developer',headers=headers,json=dict(cms,winter=False))).status==200
            assert not (await (await client.get('/api/home-content')).json())['winter']
            assert (await client.post('/api/developer',headers=headers,json=cms)).status==200
            assert not a.home_content()['winter']
            assert (await client.post('/api/developer',headers=headers,json=dict(cms,winter='false'))).status==400
            response=await client.post('/api/developer',headers=headers,json=dict(op='approve_send',gid=GID,days=30,updated=a.grant(GID)['updated']))
            assert response.status==200,await response.text()
            payload=await response.json();assert payload['delivery_ok']
            assert a.grant(GID)['status']=='active'
            assert 'guild_id='+GID in recipient.call_args.args[0]
            assert a.db().execute('SELECT install_sent FROM applications WHERE gid=?',(GID,)).fetchone()[0]=='987'
            await a.apply(host,int(UID),account,dict(form,gid=SECOND),'bunker.test')
            response=await client.post('/api/developer',headers=headers,json=dict(op='decide',gid=SECOND,status='rejected',updated=a.grant(SECOND)['updated'],days=0))
            assert response.status==200,await response.text()
            assert a.grant(SECOND)['status']=='none'
            assert not a.db().execute('SELECT 1 FROM applications WHERE gid=?',(SECOND,)).fetchone()
            try: await a.apply(host,int(UID),account,dict(form,gid=SECOND),'bunker.test')
            except web.HTTPBadRequest as exc: assert 'Повторная заявка' in exc.text
            else: raise AssertionError('missing cooldown')
            a.db().execute("UPDATE application_archive SET decided=decided-3601 WHERE gid=?",(SECOND,))
            assert (await a.apply(host,int(UID),account,dict(form,gid=SECOND),'bunker.test'))['ok']
            assert a.db().execute("SELECT count(*) FROM application_archive WHERE gid=?",(SECOND,)).fetchone()[0]==1
            host.guilds=[guild]
            a.clan_auto_add(host,GID,guild.name)
            assert a.clan_top_active(host)==[]
            a.clan_profile_save(GID,UID,dict(name='Redoubt',tag='RD',description='Clan',is_public=True,recruiting=True),host)
            a.set_recruitment(GID,'Redoubt',True,dict(tag='RD',age=18,hours=800,note='Микрофон'))
            assert a.clan_top_active(host,search='rd')[0]['min_age']==18
            assert a.clan_top_active(host,sort='name')[0]['min_hours']==800
            a.set_recruitment(GID,'Redoubt',False)
            assert not a.clan_top_active(host,recruiting=True)
            try: await a.clan_apply(host,GID,UID,'Candidate','Test application')
            except web.HTTPBadRequest as exc: assert 'закрыт' in exc.text
            else: raise AssertionError('closed recruitment accepted')
            a.set_recruitment(GID,'Redoubt',True)
            await a.clan_apply(host,GID,'666666666666666666','Candidate','Test application')
            assert len(a.clan_applications_list(GID,UID,host))==1
            try: await a.clan_apply(host,GID,'666666666666666666','Candidate','Duplicate')
            except web.HTTPBadRequest: pass
            else: raise AssertionError('duplicate recruitment accepted')
            row=a.clan_applications_list(GID,UID,host)[0]
            a.clan_ticket_decide(row['id'],UID,'approved','Welcome',host)
            await client.post('/api/developer',headers=headers,json=dict(op='hide_clan',gid=GID))
            assert not a.clan_top_active(host)
            a.clan_profile_save(GID,UID,dict(name='Redoubt',description='Updated'),host)
            assert not a.clan_profile_get(GID)['is_public']
        assert a.db().execute('PRAGMA quick_check').fetchone()[0]=='ok'
        a.db().close();a.DB=None
        panel.sessions.clear();panel.accounts.accounts.clear()
    print('OK · persistent DM retry, authorization, approve + invite, rejection + resubmission, clan settings and privacy')


def motion_checks():
    pkg=ModuleType('bunker_control_test');pkg.__path__=[str(ROOT)];sys.modules[pkg.__name__]=pkg
    art=importlib.import_module(pkg.__name__+'.cogs.art')
    motion=art.motion
    for kind in set(motion.MODELS)|{'gate_closed','chart','vault','support','journal','music','cup','medal','shield','blueprint'}:
        f=motion.frames(kind)
        assert len(f)==24 and f[0].size==(350,350)
        assert any(p.tobytes()!=f[0].tobytes() for p in f[1:]),kind
    sizes=[]
    for label,lines in [('open',['НАБОР ОТКРЫТ','Redoubt']),('closed',['НАБОР ЗАКРЫТ','Redoubt'])]:
        data=art.render(0,'Свой заголовок',lines)
        with Image.open(io.BytesIO(data)) as im:
            assert im.format=='GIF' and im.n_frames==24 and im.info.get('loop')==0
            for frame in range(im.n_frames):im.seek(frame);im.load()
        sizes.append(data)
    assert sizes[0]!=sizes[1]
    for name in ('recruit-open.gif','recruit-closed.gif'):
        with Image.open(ROOT/'bunker_ui'/name) as im:assert im.n_frames==24
    cards=importlib.import_module(pkg.__name__+'.cogs.cards')
    greeting=importlib.import_module(pkg.__name__+'.cogs.greeting')
    for data in (cards.gate(True),cards.gate(False),greeting.greeting(False,'TEST','Дата','Привет'),greeting.greeting(True,'TEST','Дата','До встречи')):
        with Image.open(io.BytesIO(data)) as im:assert im.n_frames>1;im.seek(im.n_frames-1);im.load()
    print('OK · 20 motion families, both recruitment GIFs, guest gate, greetings and farewells')


if __name__=='__main__':
    asyncio.run(access_checks())
    motion_checks()
