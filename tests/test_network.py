"""Network-free regression tests for the directory, wipe center and panel studio."""
import asyncio
import base64
import contextlib
import io
import os
import tempfile
import sqlite3
import time
from types import SimpleNamespace as N
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from PIL import Image
import bunker_access as a
import bunker_network as network
import bunker_panel_studio as studio
import bunker_web as panel
import bunker_installation as install

GID=333333333333333333
OTHER=444444444444444444
OWNER=222222222222222222
MEMBER=555555555555555555
DEV=111111111111111111

def reject(fn):
    try:fn()
    except (web.HTTPException,ValueError):return
    raise AssertionError('Expected validation failure')

async def run():
    with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), patch.dict(os.environ,BUNKER_DEVELOPER_ID=str(DEV)):
        a.DB=None
        os.mkdir('data')
        legacy=sqlite3.connect('data/bunker-access.db')
        legacy.execute('CREATE TABLE network_players(uid TEXT PRIMARY KEY,name TEXT,region TEXT,playstyle TEXT,hours INTEGER,bio TEXT,contact TEXT,updated INTEGER)')
        legacy.execute('INSERT INTO network_players VALUES(?,?,?,?,?,?,?,?)',(str(OWNER),'Before','EU','Vanilla',2,'','old',int(time.time())))
        legacy.commit()
        legacy.close()
        previous=network.players({})['items'][0]
        assert previous['name']=='Before' and previous['ref'] and previous['revision'] and not previous['profession']
        a.DB.close()
        a.DB=None
        assert previous==network.players({})['items'][0]
        network.player(OWNER,{},dict(op='delete',revision=previous['revision']))
        c=a.db()
        for gid in (GID,OTHER):
            c.execute('INSERT INTO grants VALUES(?,?,?,?,?,?,?,?)',(str(gid),'Clan','active',0,'','','',int(time.time())))
        members={uid:N(id=uid,bot=False,display_name=str(uid),level=1) for uid in (OWNER,MEMBER)}
        guild=N(id=GID,owner_id=OWNER,get_member=members.get,members=list(members.values()))
        wipe=int(time.time())+3600
        s=dict(guild=GID,ready=True,plus=dict(wipe=wipe,servers='123 456'),rev8=0)
        b=N(s=s,access8=N(level=lambda s,m:m.level,enabled=lambda s,k:True))
        host=N(guilds=[guild],apps={GID:b},get_guild=lambda i:guild if i==GID else None,is_ready=lambda:True)
        form=dict(op='save',name='Player',bio='Looking for a team',contact='player_test',region='EU',playstyle='Vanilla',hours=1000)
        reject(lambda:network.player(MEMBER,{},form))
        network.player(MEMBER,{},dict(form,consent=True,profession='Билдер'))
        public=network.players({'search':'TEAM'})['items'];assert len(public)==1 and 'uid' not in public[0]
        assert network.players({'region':'NA'})['items']==[]
        assert network.players({'profession':'Пилот'})['items']==[]
        assert network.players({'profession':'Билдер'})['items']==public
        post=dict(kind='player',target=public[0]['ref'],revision=public[0]['revision'])
        assert network.directory(MEMBER,dict(post,op='view'))['views']==0
        for _ in range(2):
            assert network.directory(OWNER,dict(post,op='view'))['views']==1
        reject(lambda:network.player(MEMBER,{},dict(op='delete',revision='stale')))
        reject(lambda:network.directory(MEMBER,dict(post,op='report',reason='example')))
        reject(lambda:network.player(MEMBER,{},dict(form,consent=True,contact='https://invalid')))
        response=dict(gid=str(GID),op='respond',wipe=wipe,status='yes',role='Билдер')
        reject(lambda:network.readiness(host,MEMBER,dict(response,gid=str(OTHER))))
        reject(lambda:network.readiness(host,MEMBER,dict(response,wipe=wipe-1)))
        assert network.readiness(host,MEMBER,response)['counts']['yes']==1
        assert network.readiness(host,MEMBER,dict(response,status='maybe'))['counts']==dict(yes=0,maybe=1,no=0)
        assert 'roster' not in network.readiness(host,MEMBER,dict(gid=str(GID)))
        assert len(network.readiness(host,OWNER,dict(gid=str(GID)))['roster'])==1
        reject(lambda:network.readiness(host,MEMBER,dict(response,op='vote',server='999')))
        assert network.readiness(host,MEMBER,dict(response,op='vote',server='123'))['my_vote']=='123'
        members[MEMBER].level=0
        assert network.readiness(host,OWNER,dict(gid=str(GID)))['counts']['maybe']==0
        reject(lambda:network.readiness(host,MEMBER,response))
        members[MEMBER].level=1
        assert network.health(host)['database']
        app=web.Application();panel.mount(app,host,'bunker.test')
        a.persist('member',MEMBER,dict(name='Member',guilds=[]));a.persist('developer',DEV,dict(name='Developer',guilds=[]))
        headers={'Origin':'https://bunker.test','Cookie':panel.cookie+'=member'}
        async with TestClient(TestServer(app)) as client:
            assert (await client.post('/api/players',json={},headers={'Origin':'https://bunker.test'})).status==200
            assert (await client.post('/api/player-ad',json={'op':'read'})).status==403
            assert (await client.post('/api/system-health',json={},headers=headers)).status==403
            assert (await client.post('/api/player-moderate',json={},headers=headers)).status==403
            assert (await client.post('/api/wipe-ready',json={'gid':str(OTHER)},headers=headers)).status==403
            assert (await client.post('/api/wipe-ready',json={'gid':str(GID)},headers=headers)).status==200
            dev=dict(headers,Cookie=panel.cookie+'=developer')
            report=dict(post,op='report',reason='Spam example')
            assert (await client.post('/api/directory',json=report,headers=dev)).status==200
            assert (await client.post('/api/directory',json=report,headers=dev)).status==400
            assert (await client.post('/api/directory-reports',json={},headers=headers)).status==403
            queue=await (await client.post('/api/directory-reports',json={},headers=dev)).json()
            assert len(queue['items'])==1 and 'uid' not in queue['items'][0]['snapshot']
            c.execute('UPDATE network_players SET updated=updated-60')
            network.player(MEMBER,{},dict(form,revision=post['revision'],consent=True))
            assert network.players({})['items'][0]['views']==1
            decision=dict(id=queue['items'][0]['id'],decision='hide')
            assert (await client.post('/api/directory-reports',json=decision,headers=dev)).status==400
            assert (await client.post('/api/directory-reports',json=dict(decision,decision='dismiss'),headers=dev)).status==200
            a.clan_profile_save(GID,OWNER,dict(name='Test',is_public=True))
            clan=await (await client.post('/api/clan-profile',json=dict(gid=str(GID),op='get'),headers=headers)).json()
            report=dict(report,kind='clan',target=str(GID),revision=clan['report_revision'])
            assert (await client.post('/api/directory',json=report,headers=headers)).status==200
            entry=network.reports(DEV,{})['items'][0]
            assert 'contact_name' not in entry['snapshot']
            network.reports(DEV,dict(id=entry['id'],decision='hide'))
            assert not a.clan_profile_get(GID)['is_public']
            a.persist('owner',OWNER,dict(name='Owner',guilds=[]))
            auth=dict(headers,Cookie=panel.cookie+'=owner')
            old=dict(gid=str(GID),op='save',edit_revision=clan['report_revision'],is_public=True)
            assert (await client.post('/api/clan-profile',json=old,headers=auth)).status==400
            assert not a.clan_profile_get(GID)['is_public']
            assert len(network.reports(DEV,dict(closed=True))['items'])==2
            assert (await client.post('/api/system-health',json={},headers=dev)).status==200
            assert (await client.post('/api/player-moderate',json={'op':'remove','uid':str(MEMBER)},headers=dev)).status==200
        assert not network.players({})['items']
        assert not c.execute('SELECT 1 FROM directory_views').fetchone()
        network.player(MEMBER,{},dict(form,consent=True))
        c.execute('UPDATE network_players SET updated=0');network.clean();assert not network.players({})['items']
        png=io.BytesIO();Image.new('RGB',(128,128),'red').save(png,format='PNG');media=base64.b64encode(png.getvalue()).decode()
        settings=studio.validate(dict(title='Custom',description='My text',color='#CD412B',motion='gif',labels={'me':'My profile'},order=['log','me'],media=media),'профиль',{})
        assert studio.load_media(media)[0].size==(350,350)
        card,buttons=studio.apply_style((3,'Original',['Stats']),['me|Profile','log|Log'],settings)
        assert card[1]=='Custom' and card[2][0]=='Stats' and buttons==['log|Log','me|My profile']
        reject(lambda:studio.validate(dict(labels={'fake':'test'}),'профиль',{}))
        reject(lambda:studio.load_media('invalid'))
        reject(lambda:studio.validate(dict(color='red'),'профиль',{}))
        assert studio.effective({'panel_studio':{'профиль':settings}},'профиль',False)=={}
        assert not install.INVITE_PERMISSIONS & 8
        assert not install.missing_creation_permissions(N(**dict.fromkeys(install.CREATE_PERMISSIONS,True)))
        c.close();a.DB=None
    print('OK · public consent, directory validation, guild isolation, readiness, voting, developer-only API, media and action IDs, safe permissions')

if __name__=='__main__':asyncio.run(run())
