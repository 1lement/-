import asyncio, time, tempfile, contextlib
from types import SimpleNamespace as N
from unittest.mock import Mock,AsyncMock
from aiohttp import web
import bunker_studio as x
import discord

async def run():
    now=int(time.time())
    lock=asyncio.Lock()
    s=dict(guild=11,users={'3':{'bp':10}},channels={},events={'1':dict(start=now+120,closed=False,free=[])},
        cases={'1':dict(u='3',type='leave',days=2,signal='Новая',closed=False),'2':dict(u='3',type='apply',closed=False,signal='Новая')})
    b=N(s=s,health8=Mock(),db=Mock(),busy=False,lock=lock,answers76=N(cases=lock),nick=lambda g,u:u)
    m=N(id=2,display_name='Mod',bot=False,roles=[N(id=12)])
    chan=Mock(spec=discord.TextChannel)
    chan.id=101
    chan.send=AsyncMock()
    g=N(id=11,name='Test',member_count=3,owner_id=1,get_member=lambda u:m if u in [1,2,3] else None,members=[],roles=[],get_channel=lambda k:chan if k==101 else None,get_role=lambda k:k==12,me=m,text_channels=[chan])
    async def call(section,uid=1,op='read',**v):
        return await x.studio(b,g,uid,dict(section=section,rev=s.get('rev8',0),op=op,value=v))
    async def denied(fn):
        try:await fn
        except web.HTTPForbidden:return
        assert False
    await denied(call('map',2))
    await call('rights',1,'save',key='r12',scopes=['map','leave'])
    await denied(call('rights',2))
    await denied(call('interviews',2))
    p=dict(x=1,y=55,kind='route',name='A')
    await call('map',2,'save',size=4500,seed='test',points=[p])
    assert (await call('map',2,'archive'))['archives'][0]['points']==[p]
    await call('leave',2,'approve',key='1')
    assert s['events']['1']['free']==['3'] and s['users']['3']['leave']>now
    await call('interviews',1,'save',key='2',when=now+600)
    assert s['cases']['2']['interview']==now+600
    await call('rights',1,'save',key='r12',scopes=[])
    await denied(call('map',2))
    s['ready']=True
    x.access.activate_basic(g)
    await denied(call('rules',1,'save',channel='101',kind='applications',limit=1,body='@everyone'))
    x.access.set_plan(str(g.id),{'plan':'Pro'})
    await call('rules',1,'save',channel='101',kind='applications',limit=1,body='@everyone')
    await x.tick(b,g);await x.tick(b,g)
    assert chan.send.await_count==1 and not chan.send.call_args.kwargs['allowed_mentions'].everyone
    first=s['rules57'][0].copy()
    await call('rules',1,'save',id=first['id'],channel='101',kind='applications',limit=2,body='updated')
    assert len(s['rules57'])==1 and s['rules57'][0]['body']=='updated'
    assert s['rules57'][0]['id']==first['id'] and s['rules57'][0]['last']==first['last']
    try:await call('rules',1,'save',id='unknown',channel='101',kind='applications',limit=2,body='no')
    except web.HTTPBadRequest:pass
    else:assert False
    try:await x.studio(b,g,1,dict(section='rules',rev=-1,op='delete'))
    except web.HTTPConflict:pass
    else:assert False
    g.name='Test'
    del b.health8
    copies=await call('copies',1,'save')
    s['logmode']='debug'
    changed=await call('copies')
    assert changed['copies'][0]['changed']==['logmode']
    await call('copies',1,'save',restore=copies['copies'][0]['id'],group='logmode',version=changed['version'])
    assert s['logmode']=='normal' and len(s['copies57'])==2
    x.ideas(1,dict(op='suggest',text='Test'),False)
    assert not x.ideas(None,{},False)['items']
    x.ideas(2,dict(op='review',state='open',key=1),True)
    assert x.ideas(3,dict(op='vote',key=1),False)['items'][0]['score']==1
    assert x.ideas(3,dict(op='vote',key=1),False)['items'][0]['score']==0
    print('OK · ACL, map, leave, interview, thresholds, stale revision, ideas')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as work,contextlib.chdir(work):
        asyncio.run(run())
