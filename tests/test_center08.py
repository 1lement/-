"""Run against the real Discord command tree, guild store and temporary SQLite."""
import asyncio, contextlib, importlib, json, tempfile, time
from pathlib import Path
from unittest.mock import patch, AsyncMock
from types import SimpleNamespace as N
from aiohttp import web
from core.host import Gateway, package
import bunker_network as network
import bunker_access as access
import bunker_center as center


def reject(call):
    try:
        call()
    except web.HTTPException:
        return
    raise AssertionError("request should be denied")


async def run():
    package('center08')
    g=importlib.import_module('clan_center08.tests.simulate').Guild()
    g.roles,g.categories=[],[]
    with tempfile.TemporaryDirectory() as td, contextlib.chdir(td), patch.object(access,'DB',None), patch.object(access,'allowed',return_value=True):
        host=Gateway()
        b=host.mount(g,Path('data'))
        b.dispatch.delay=0
        await b.setup(g,b.db)
        b.s.update(guild=g.id,ready=True)
        owner=N(id=77,guild=g,roles=[],bot=False,display_name='Owner',voice=None,status='online')
        role=N(id=b.s['roles']['Основа'],name='Основа',is_default=lambda:False)
        user=N(id=88,guild=g,roles=[role],bot=False,display_name='Member',voice=None,status='offline')
        g.members=[owner,user]
        def call(op='read',actor=77,**kw):
            return network.readiness_for(g,b,actor,dict(op=op,**kw))
        now=int(time.time())
        date=now+7200
        b.s.setdefault('plus',{})['wipe']=date
        b.s['notes4']={'88':'private'}
        b.s['discipline']={'1':dict(uid='88',kind='warn',reason='private')}
        assert call()['plan']=={}
        reject(lambda:call('plan',88,wipe=date,revision=0,server='no'))
        reject(lambda:call('plan',wipe=date,revision=0,server='no',progress=101))
        i=N(guild=g,guild_id=g.id,user=owner,response=N(send_message=AsyncMock()))
        cmd=b.tree.get_command('wipe_plan')
        await cmd.callback(i,действие='план',сервер='Rust',задачи='Build',состав='A',прогресс=50)
        assert call()['plan']['server']=='Rust'
        reject(lambda:call('plan',wipe=date,revision=0,server='stale'))
        call('respond',88,wipe=date,status='yes',role='Универсал')
        assert center.dashboard(b,g,g.members)['ready']==1
        assert 'private' not in json.dumps(call('card',88))
        assert call('card',member='88')['internal']['discipline'][0]['kind']=='warn'
        reject(lambda:call('card',88,member='77'))
        reject(lambda:call('steam08',88,steam='not an id'))
        assert call('steam08',88,steam='76561198000000000')['verified'] is False
        reject(lambda:call('steam08',member='88',steam='76561198000000000'))
        other=N(id=8,get_member=g.get_member)
        reject(lambda:network.readiness_for(other,b,88,{}))
        reject(lambda:call('finish',88,wipe=date,revision=1,confirm=True))
        reject(lambda:call('finish',wipe=date,revision=1))
        channels=b.s['channels'].copy()
        done=call('finish',wipe=date,revision=1,confirm=True)
        assert done['history'][0]['counts']['yes']==1 and not done['wipe']
        assert b.s['channels']==channels and b.s['ready']
        reject(lambda:call('copy',wipe=0,date=date,revision=2))
        copied=call('copy',wipe=0,date=date+100,revision=2)
        assert copied['plan']['progress']==0 and not copied['plan']['lineup']
        assert copied['plan']['tasks']=='Build' and not copied['counts']['yes']
        persisted=json.loads(b.db.db.execute('select * from bunker7').fetchone()[1])
        assert persisted['plan08']==copied['plan']
        assert not center.history(dict(history08=[dict(finished=now-center.YEAR-1)]))
        with patch.object(b.db,'save',side_effect=RuntimeError):
            try:call('finish',wipe=date+100,revision=3,confirm=True)
            except RuntimeError:pass
            else:raise AssertionError
        assert call()['wipe']==date+100
        b.s.update(safe_install=True,installation_sections=['hq','wipe_center'],installation_disabled=['events'])
        task=dict(title='Камень',owner='88',target=5000,done=1000)
        opts=dict(wipe=date+100,revision=3)
        reject(lambda:call('plan',**opts,objectives=[dict(task,owner='9999')]))
        reject(lambda:call('plan',**opts,objectives=[dict(task,done=5100)]))
        saved=call('plan',**opts,objectives=[task])
        assert saved['plan']['progress']==20
        assert saved['plan']['objectives'][0]['name']=='Member'
        b.s['installation_sections']=['hq','events']
        reject(lambda:call())
        assert b.s['plan08']['objectives'][0]['done']==1000
        b.s['installation_sections']=['hq','wipe_center']
        assert call()['plan']['progress']==20
        access.DB.close()
        await host.close()
    print('OK · legacy date, Discord, permissions, isolation, archive, rollback')


if __name__=='__main__':
    asyncio.run(run())
