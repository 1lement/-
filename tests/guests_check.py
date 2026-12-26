from types import SimpleNamespace as N
from unittest.mock import AsyncMock, Mock, patch
import discord as d
from ..cogs import guests as guests
from ..core import access as permissions73
from ..cogs import cards as cards73
import io
from PIL import Image
from ..core.engine import Store
from ..tests.simulate import Guild, Node


async def test(b):
    g = Guild()
    db = Store(":memory:")
    await b.setup(g, db)
    s = db.s
    s["ready"] = True
    role = g.get_role(s["roles"]["Гость"])
    role.is_assignable = lambda: True
    chat = b.channel(g, s, guests.CHAT)
    chat.mention = "#общение"
    chat.jump_url = "https://discord.com/channels/7/88"
    vc = b.channel(g, s, guests.VOICE)
    assert chat.id != b.channel(g, s, "общение").id
    assert vc.id != b.channel(g, s, "Создать").id
    assert role in chat.overwrites and chat.overwrites[role].view_channel
    g.channels = [vc, chat, b.channel(g, s, "логи")]

    def perms(m):
        return d.Permissions(view_channel=role.id in m._roles)

    chat.permissions_for = vc.permissions_for = perms
    user = N(
        id=987,
        bot=False,
        guild=g,
        roles=[],
        _roles=d.utils.SnowflakeList([]),
        guild_permissions=d.Permissions.none(),
        mention="<@987>",
        display_name="Nova",
        add_roles=AsyncMock(),
        remove_roles=AsyncMock(),
        voice=None,
    )
    g.members.append(user)
    i = N(
        user=user,
        guild=g,
        followup=N(send=AsyncMock()),
        message=N(flags=N(ephemeral=True)),
        edit_original_response=AsyncMock(),
    )
    j = Mock()

    async def run(k):
        await guests.run(i, k, [], [], db, j, b.buttons, b.reply)

    await run("guest")
    kw = i.followup.send.await_args.kwargs
    assert kw["ephemeral"] and [x.style.value for x in kw["view"].children[:2]] == [
        3,
        4,
    ]
    assert Image.open(kw["file"].fp).n_frames >= 20
    await run("guestno")
    assert not user.add_roles.called
    s["guestban"] = ["987"]
    for reason in ("заблокирован", "Другие права"):
        try:
            await run("guestyes")
        except ValueError as ex:
            assert reason in str(ex)
        else:
            raise AssertionError
        s["guestban"] = []
        g.channels[-1].permissions_for = perms
    g.channels[-1].permissions_for = lambda m: d.Permissions.none()
    await run("guestyes")
    user.roles.append(role)
    user._roles.add(role.id)
    await run("guestyes")
    user.add_roles.assert_awaited_once_with(role, reason="Bunker74:guest")
    assert "987" in s["guestaccepted"]
    room = dict(
        guest=True,
        owner="987",
        locked=True,
        hidden=True,
        talk=True,
        video=True,
        blocked=[],
        allowed=[],
    )
    s["rooms"]["555"] = room
    with patch.object(b, "s", s), patch.object(b, "db", db):
        b.roster(g)
        assert 555 not in b.eligible(g) and "987" not in db.online
        user2 = Node(988, "Bob")
        user2.roles = [role]
        user2.guild = g
        user2.bot = False
        user2.guild_permissions = d.Permissions.none()
        g.members.append(user2)
        room["owner"] = "988"
        ow = await b.roomrights(vc, room)
        assert ow[role].connect == False and ow[user2].connect
        c = N(id=555, voice_states={}, members=[], delete=AsyncMock())
        with patch.object(b.bot, "is_ready", return_value=True):
            await b.maintain(c, room, 10)
            await b.maintain(c, room, 20)
            assert c.delete.await_count == 1
    e = N(
        action=d.AuditLogAction.overwrite_update,
        before=N(allow=d.Permissions.none(), deny=d.Permissions(send_messages=True)),
        after=N(allow=d.Permissions(send_messages=True), deny=d.Permissions.none()),
    )
    assert permissions73.changes(e) == ["Отправка сообщений  Запрещено → Разрешено"]
    db.db.close()
    print(
        "OK · guest controls, accept, decline, conflicts, block, private voice, XP isolation, permissions"
    )
