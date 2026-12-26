"""Network-free regression tests for the directory, wipe center and panel studio."""
import asyncio
import base64
import contextlib
import io
import os
import tempfile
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
        network.player(MEMBER,{},dict(form,consent=True))
        public=network.players({'search':'TEAM'})['items'];assert len(public)==1 and 'uid' not in public[0]
        assert network.players({'region':'NA'})['items']==[]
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
            assert (await client.post('/api/system-health',json={},headers=dev)).status==200
            assert (await client.post('/api/player-moderate',json={'op':'remove','uid':str(MEMBER)},headers=dev)).status==200
        assert not network.players({})['items']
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