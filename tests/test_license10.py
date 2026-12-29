"""Isolated access storage, simulated deadlines and live module gates."""
import contextlib
import os
import tempfile
from types import SimpleNamespace as N
from unittest.mock import patch
from aiohttp import web
import bunker_access as a


def main():
    gid='222222222222222222'
    other='333333333333333333'
    developer='111111111111111111'
    guild=N(id=int(gid),name='Test')
    app=N(s={},access8=N(blocked=set()))
    host=N(apps={int(gid):app},guilds=[])
    def command(op,**kwargs):
        return a.admin(host,dict(op=op,gid=gid,updated=a.grant(gid).get('updated'),**kwargs),{}, {})
    def history():
        return a.license_history(dict(gid=gid))['items']
    with tempfile.TemporaryDirectory() as td, contextlib.chdir(td), patch.object(a,'DB',None), patch.dict(os.environ,BUNKER_DEVELOPER_ID=developer), patch.object(a.time,'time',return_value=1800000000) as clock:
        assert a.activate_basic(guild)
        a.mark_connections([guild])
        record=command('list')['records'][0]
        assert record['connected_at']==record['issued_at']==clock.return_value
        command('decide',status='active',days=10)
        first=a.grant(gid)['expires']
        command('decide',status='active',days=2)
        assert a.grant(gid)['expires']==first+2*86400
        rev=a.grant(gid)['updated']
        command('plan',plan='Pro',pro_days=2,deny=['wipe_center'],allow=['music'])
        assert app.access8.blocked=={'wipe_center'}
        assert a.grant(gid)['expires']==first+2*86400
        try:
            a.admin(host,dict(op='plan',gid=gid,updated=rev,plan='Basic'),{}, {})
        except web.HTTPBadRequest:
            pass
        else:
            raise AssertionError('stale change accepted')
        command('decide',status='paused')
        assert not a.allowed(gid)
        clock.return_value+=3600
        command('decide',status='active',resume=True)
        assert a.allowed(gid) and a.grant(gid)['expires']==first+2*86400
        assert a.plan(gid)['pro_until']==1800000000+2*86400
        clock.return_value+=2*86400
        assert a.plan(gid)['name']=='Basic'
        assert {'wipe_center','music'}<=set(a.plan(gid)['disabled'])
        a.refresh_expired(app,gid)
        assert {'wipe_center','music'}<=app.access8.blocked
        assert history()[0]['event']=='pro_end'
        assert sum(r['event']=='pro_end' for r in history())==1
        clock.return_value+=12*86400
        assert not a.allowed(gid)
        command('decide',status='active',days=1)
        assert a.grant(gid)['expires']==clock.return_value+86400
        assert history()[1]['event']=='license_end'
        assert history()[0]['actor']==developer
        command('decide',status='active',days=0)
        assert a.grant(gid)['expires']==0
        command('plan',plan='Basic',deny=['voice'],allow=['music'])
        assert 'music' not in app.access8.blocked and 'voice' in app.access8.blocked
        before=history()
        try:
            command('plan',plan='Pro',deny=['music'],allow=['music'])
        except web.HTTPBadRequest:
            pass
        else:
            raise AssertionError('conflicting overrides accepted')
        assert history()==before
        a.db().execute("INSERT INTO grants VALUES(?,?,'active',0,'','','',1)",(other,'Legacy'))
        assert a.plan(other)['legacy'] and not a.plan(other)['disabled']
        assert not a.license_history(dict(gid=other))['items']
        a.DB.close()
        a.DB=None
        assert history()==before and a.plan(gid)['deny']==['voice']
        a.DB.close()
    print('OK · independent dates, automatic expiry, manual rules, pause/resume, stale updates, audit and isolation')


if __name__=='__main__':
    main()
