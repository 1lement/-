"""Exercise the real layout creator against an isolated Discord double."""
import asyncio
import importlib
import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import bunker_installation as policy


class Entity:
    def __init__(self, uid, name):
        self.id, self.name = uid, name
        self.edit = AsyncMock(side_effect=AssertionError('existing object edited'))
        self.delete = AsyncMock(side_effect=AssertionError('existing object deleted'))


class Permissions(types.SimpleNamespace):
    @classmethod
    def none(cls):
        return cls(administrator=False)


async def run():
    root = Path(__file__).resolve().parents[1]
    packages = {}
    for name, folder in (('_setup_test', root), ('_setup_test.core', root/'core'), ('_setup_test.cogs', root/'cogs')):
        pkg = types.ModuleType(name)
        pkg.__path__ = [str(folder)]
        packages[name] = pkg
    guests = types.ModuleType('_setup_test.cogs.guests')
    guests.setup_zone = AsyncMock()
    discord = types.ModuleType('discord')
    discord.Permissions = Permissions
    discord.PermissionOverwrite = types.SimpleNamespace
    discord.Colour = lambda x:x
    discord.ForumTag = types.SimpleNamespace
    with patch.dict(sys.modules, {**packages, guests.__name__:guests, 'discord':discord}):
        layout = importlib.import_module('_setup_test.core.layout')
        async def send(fn,*args,**kwargs):
            return await fn(*args,**kwargs)
        layout.dispatch.send = send
        role = Entity(10,'Лидер')
        main = Entity(20,'мейн')
        category = Entity(21,'Существующая категория')
        roles, channels = {10:role}, {20:main,21:category}
        creations = []
        g = types.SimpleNamespace(id=1, features=[], default_role=Entity(1,'everyone'), me=Entity(2,'bot'))
        g.me.guild_permissions = Permissions(administrator=True)
        g.get_role = roles.get
        g.get_channel = channels.get
        g.text_channels = [main]
        async def create_role(**kwargs):
            item=Entity(100+len(creations),kwargs['name']); roles[item.id]=item; creations.append(('role',kwargs)); return item
        async def create_channel(name, **kwargs):
            item=Entity(100+len(creations),name); channels[item.id]=item; creations.append(('channel',name)); return item
        g.create_role=create_role
        g.create_category=g.create_text_channel=g.create_voice_channel=create_channel
        g.create_forum=AsyncMock(side_effect=AssertionError('community disabled'))
        s={'guild':0,'roles':{},'cats':{'УВЕДОМЛЕНИЯ':21},'channels':{},'safe_install':True,'installation_sections':['events']}
        db=types.SimpleNamespace(s=s,save=Mock())
        await layout.setup(g,db,selected={'events'})
        assert s['channels']['мейн'] != main.id
        assert s['cats']['УВЕДОМЛЕНИЯ']==category.id
        assert set(s['channels'])=={'мейн','сборы'}
        assert not next(x[1]['permissions'] for x in creations if x[0]=='role' and x[1]['name']==layout.title_role('Лидер')).administrator
        n=len(creations)
        await layout.setup(g,db,selected={'events'})
        assert len(creations)==n
        for obj in (role,main,category):
            obj.edit.assert_not_awaited(); obj.delete.assert_not_awaited()
        guests.setup_zone.assert_not_awaited()
        assert policy.panel_active(s,'сборы') and not policy.panel_active(s,'вступить-в-клан')
        assert not policy.active(s,'clan')
        assert 'heal9' in policy.disabled_modules({'events'})
        assert 'core' not in policy.available({'core','music','cups','automation'})
        try:
            policy.selection(['core'],{'core'})
        except ValueError:
            pass
        else:
            raise AssertionError('Pro selection accepted on Basic')
    print('OK · scoped safe creation, existing objects untouched, repeat setup, tariff restriction')


if __name__=='__main__':
    asyncio.run(run())