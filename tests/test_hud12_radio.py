import asyncio,contextlib,tempfile,importlib,sys,time,json
from types import SimpleNamespace as N
import discord as d
from unittest.mock import patch,AsyncMock
from core.host import package
import bunker_installation as policy
async def run():
 with tempfile.TemporaryDirectory() as w,contextlib.chdir(w):
  b=package("checkradio")
  b.init("store")
  b.config={"commands":{"comms_lock":{"module":"voice","access":"OFFICER"}},"modules":{"voice":{"enabled":True}}}
  b.register()
  b.s.update(guild=10,safe_install=True,ready=True,installation_sections=["hq","voice"],roles={"Офицер":32},radio_settings={"minutes":12})
  g=N(id=10,owner_id=11,afk_channel=None,me=N(id=100,top_role=100))
  c=N(guild=g,id=45,name="Рейд",members=[],permissions_for=lambda _:d.Permissions(mute_members=True))
  def person(uid,role=0):
   m=N(guild=g,top_role=5,display_name=str(uid),roles=[N(id=role,managed=False)] if role else [],voice=N(channel=c,mute=False),guild_permissions=d.Permissions.none(),bot=False,id=uid)
   async def edit(**kw):m.voice.mute=kw['mute']
   m.edit=AsyncMock(side_effect=edit)
   c.members.append(m)
   return m
  owner=person(11); regular=person(21); officer=person(15,32)
  g.members=c.members
  g.get_member=lambda uid:next((m for m in g.members if m.id==uid),None)
  def event(user,button=False):
   i=N(guild=g,channel=c,user=user,channel_id=45,application_id=100,extras={},type=d.InteractionType.component if button else d.InteractionType.application_command,
       message=N(author=g.me,flags=N(ephemeral=True)) if button else None,data={"name":"comms_lock"},followup=N(send=AsyncMock()),edit_original_response=AsyncMock(),
       _state=N(http=N(proxy=None,proxy_auth=None)),id=234,token='local-fixture',_session=None)
   i.response=d.InteractionResponse(i)
   return i
  cmd=b.tree.get_command('comms_lock')
  async def step(title,user=owner,button=None):
   err.reset_mock();reply.reset_mock()
   i=event(user,bool(button))
   if button:await b.handle(i,button)
   else:await cmd.callback(i)
   error=err.await_args.args[-1] if err.await_count else ''
   print(title,'error:',type(error).__name__ if error else '-',str(error)[:110],'result:',str(reply.await_args.args[1] if reply.await_count else '')[:90],'radio:',bool(b.s.get("radio")),'muted:', regular.voice.mute)
   return i
  adapter=N(create_interaction_response=AsyncMock(return_value={}))
  token=d.interactions.async_context.set(adapter)
  with patch.object(d.interactions,'InteractionCallbackResponse'),patch.object(d,'VoiceChannel',N),patch.object(b.answers76,'error',AsyncMock()) as err,patch.object(b,'reply',AsyncMock()) as reply,patch.object(b.journal,'emit'):
   print('discord.py',d.__version__,'slash registered:',bool(cmd),'description:',cmd.description)
   await step('voice only')
   b.s["installation_sections"]=["hq","moderation"]
   b.s["installation_disabled"]=list(policy.disabled_modules({"hq","moderation"}))
   await step('moderation, slash start')
   assert regular.voice.mute
   await step('ephemeral unmute',button='comms_lock.unmute')
   assert not regular.voice.mute and not err.await_count
   await step('repeat slash')
   if b.s.get('radio'):await b.bunker.radio_off(b,g)
   i=await step("officer first slash",officer)
   print("confirmation:",i.followup.send.await_args.kwargs['embed'].description[:89])
   assert "12 мин" in i.followup.send.await_args.kwargs['embed'].description
   await step("officer Yes button",officer,'yes8.'+next(iter(b.console8.pending)))
   assert regular.voice.mute and not err.await_count
  d.interactions.async_context.reset(token)
  b.db.db.close();b.journal.sql.close()

def test_radio():
 asyncio.run(run())

def test_diagnostics():
 import bunker_diagnostics as diag
 b=package("checkdiag126")
 b.s=dict(guild=10,ready=True)
 b.bot=N(get_guild=lambda _:None)
 b.started_at=time.monotonic()-3600
 b.task_errors={}
 b.last_sync=None
 assert diag.runtime(b,N())["stale"]
 async def publish(name):
  if name=="failed":
   raise ValueError()
 async def check():
  with patch.object(b.logging,"exception"):
   await b.guard(publish,"failed",task_key="A")
   await b.guard(publish,"ok",task_key="B")
   assert len(b.task_errors)==1
   await b.guard(publish,"ok",task_key="A")
   assert not b.task_errors
 asyncio.run(check())

