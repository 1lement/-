"""Offline release tests. Never connects to Discord."""
import asyncio, json, tempfile
import sys
from pathlib import Path
from types import SimpleNamespace as N
import discord as d
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bunker_releases as r


def changes(root):
    (root/'cogs').mkdir()
    p=root/'cogs/music.py'
    state=root/'data/releases.json'
    p.write_text("volume=1")
    first=r.detect(root,state)
    assert r.detect(root,state)==first
    p.write_text("volume = 1  # formatting")
    (root/'README.md').write_text('internal')
    assert r.detect(root,state)==first
    p.write_text("volume=2")
    second=r.detect(root,state)
    assert len(second)==2 and "Музыка" in str(second[0]) and "music.py" not in str(second)
    (root/'release.json').write_text(json.dumps(dict(title="Музыка",fixed=["Восстановлено воспроизведение."])))
    third=r.detect(root,state)
    assert "Восстановлено" in str(third[0]) and r.detect(root,state)==third
    return first,third


async def guild(gid,first,third):
    messages=[]
    cat=N(id=2,type=d.ChannelType.category,text_channels=[])
    async def history(limit):
        for m in messages:
            yield m
    async def send(embed,allowed_mentions,view=None):
        assert not allowed_mentions.everyone
        messages.append(N(author=N(id=3),embeds=[embed],view=view))
    c=N(id=4,type=d.ChannelType.text,category_id=2,history=history,send=send,
        permissions_for=lambda _:d.Permissions.all())
    async def create(name,**kw):
        assert kw['category'] is cat
        c.name=name
        cat.text_channels.append(c)
        return c
    async def dispatch(fn,*a,**kw):
        return await fn(*a,**kw)
    g=N(id=gid,me=N(id=3),get_channel={2:cat,4:c}.get,create_text_channel=create)
    s=dict(ready=True,guild=gid,cats={'ШТАБ':2},channels={})
    b=N(s=s,busy=False,db=N(save=lambda:None),journal=N(private=lambda x:True),dispatch=N(send=dispatch),
        console8=N(layout=N(channel_name=lambda key:'📣・'+key,channel_permissions=lambda *x:{})))
    assert not messages and not cat.text_channels
    s["installation_sections"]=["updates"]
    s["channels"][r.KEY]=c.id
    cat.text_channels.append(c)
    s["disabled8"]={"updates":True}
    await r.deliver(b,g,first)
    assert not messages
    s["disabled8"].clear()
    s["installation_sections"]=[]
    await r.deliver(b,g,first)
    assert not messages
    s["installation_sections"]=["updates"]
    await r.deliver(b,g,first)
    await r.deliver(b,g,first)
    await r.deliver(b,g,first)
    assert len(messages)==1 and len(cat.text_channels)==1
    s.pop('release_cursor')
    await r.deliver(b,g,first)
    assert len(messages)==1
    b.journal.private=lambda x:False
    await r.deliver(b,g,third)
    assert len(messages)==1
    b.journal.private=lambda x:True
    await r.deliver(b,g,third)
    await r.deliver(b,g,third)
    assert len(messages)==3 and s['release_cursor']==3
    assert messages[1].view is None
    assert messages[2].view.children[0].custom_id == "b7:release:3:preview"
    latest=[dict(third[0],seq=9),*third]
    c.permissions_for=lambda _:d.Permissions.none()
    await r.deliver(b,g,latest)
    assert len(messages)==3 and s["release_cursor"]==3
    c.permissions_for=lambda _:d.Permissions.all()
    def failed_save():
        raise OSError("test storage outage")
    b.db.save=failed_save
    try:
        await r.deliver(b,g,latest)
    except OSError:
        pass
    assert len(messages)==4 and s["release_cursor"]==3
    b.db.save=lambda:None
    await r.deliver(b,g,latest)
    assert len(messages)==4 and s["release_cursor"]==9


async def run():
    with tempfile.TemporaryDirectory() as tmp:
        first,third=changes(Path(tmp))
        await asyncio.gather(*(guild(i,first,third) for i in [11,12]))
        print('OK · auto detection, custom notes, private delivery, restart recovery, two guilds')


if __name__=='__main__':
    asyncio.run(run())
