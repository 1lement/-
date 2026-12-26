from types import SimpleNamespace as N
from unittest.mock import AsyncMock, patch
from PIL import Image
import io, discord as d
from ..core.engine import Store
from ..core.journal import Journal


async def test(b):
    db = Store(":memory:")
    channels = {}
    g = N(
        id=987,
        member_count=30,
        owner_id=123,
        default_role=d.Object(id=987),
        me=N(id=112, guild_permissions=d.Permissions.all()),
        get_channel=channels.get,
        get_member=lambda x: None,
    )
    db.s.update(ready=True, guild=g.id)
    for id, key in enumerate(
        (
            "консоль",
            "логи",
            "устав",
            "вступить-в-клан",
            "справочник",
            "общение",
            "медиа",
        ),
        100,
    ):
        db.s["channels"][key] = id
        channels[id] = N(
            guild=g,
            id=id,
            mention="#" + key,
            send=AsyncMock(),
            overwrites={},
            overwrites_for=lambda role: d.PermissionOverwrite(),
            set_permissions=AsyncMock(),
            permissions_for=lambda m: (
                d.Permissions.all() if m == g.me else d.Permissions.none()
            ),
        )
    console, logs = channels[100], channels[101]
    j = Journal(
        N(get_guild=lambda i: g, is_ready=lambda: True), db, b.buttons, ":memory:"
    )
    db.journal = j
    user = N(id=123, guild=g, bot=False, display_name="NOVA", joined_at=None)
    i = N(user=user, guild=g)
    with patch.object(b, "journal", j):
        await b.bot.on_member_join(user)
        assert console.set_permissions.await_args.kwargs["overwrite"].view_channel
        first = console.send.await_args
        assert "<@123>" in first.args[0] and first.kwargs[
            "allowed_mentions"
        ].to_dict() == {"users": [123], "parse": []}
        assert len(first.kwargs["view"].children) == 3
        im = Image.open(first.kwargs["file"].fp)
        assert im.format == "GIF" and im.n_frames == 24 and im.info["loop"] == 0
        with patch.object(b.bot, "get_guild", return_value=g):
            await b.bot.on_raw_member_remove(N(guild_id=g.id, user=user))
        assert (
            console.send.await_count == 2
            and "<@123>" in console.send.await_args.args[0]
            and console.send.await_args.kwargs["allowed_mentions"].to_dict()
            == {"users": [123], "parse": []}
        )
        await j.worker()
        assert (
            logs.send.await_count == 1
            and logs.send.await_args.args[0] is None
            and "file" in logs.send.await_args.kwargs
        )
        j.voice(user, N(channel=None), N(channel=N(name="База")))
        await b.bot.on_audit_log_entry_create(
            N(
                guild=g,
                action=d.AuditLogAction.member_role_update,
                user_id=88,
                user="Boss",
                _target_id=123,
                after=N(roles=[N(name="Лидер", id=7)]),
                before=N(),
            )
        )
        j.remember(
            N(
                guild=g,
                author=user,
                id=444,
                channel=channels[105],
                content="до изменения",
            )
        )
        await b.bot.on_raw_message_edit(
            N(
                guild_id=g.id,
                channel_id=105,
                message_id=444,
                data={"content": "после изменения"},
                cached_message=None,
                message=N(author=user),
            )
        )
        j.changed(g.id, 105, 444, None)
        j.changed(g.id, 1234567, 11, None, "анонимный текст")
        db.pay("123", "Контракт", 12)
        rows = str(j.sql.execute("select * from queue").fetchall())
        assert all(
            k in rows
            for k in [
                "Вход в голосовой",
                "Лидер",
                "Boss",
                "до изменения",
                "после изменения",
                "Сообщение удалено",
                "Контракт",
            ]
        )
        assert "анонимный текст" not in rows
        logs.overwrites = {d.Object(id=999): d.PermissionOverwrite(view_channel=True)}
        assert not j.private(logs)
        logs.overwrites = {}
        for action in ("hello", "bye", "level"):
            await j.menu(i, [action], b.levelcard)
            call = console.send.await_args
            assert "**ТЕСТ**" in call.args[0] and f"<@{i.user.id}>" in call.args[0]
            assert call.kwargs["allowed_mentions"].to_dict() == {"users": [i.user.id], "parse": []}
        text, btns = await j.menu(i, ["check"], b.levelcard)
        assert len(b.buttons(*btns).to_components()) <= 5
        await j.menu(i, ["toggle", "join"], b.levelcard)
        await b.bot.on_member_join(user)
        assert console.send.await_count == 5
        assert b.tree.get_command("logcheck") is not None
    j.sql.close()
    db.db.close()
    print("OK · welcome, ping, exit, audit, edits, voice, privacy, settings")
