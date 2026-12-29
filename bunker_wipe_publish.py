"""Explicit, guild-scoped WIPE CENTER publication through a bot-owned webhook."""
import io
import logging
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

from aiohttp import web
from bunker_access import check, field
from bunker_roles import admin

LABELS = dict(description="Описание", lineup="Стартовый состав", duties="Обязанности",
              plan="План развития", farm="Цели фарма", priority="Приоритеты", tasks="Задачи")
HOOK_NAME = "BUNKER • WIPE CENTER"
ROOT = Path(__file__).resolve().parent


def channel_for(b, guild):
    """Only the currently bound text channel on this guild is eligible."""
    import discord
    ident = b.s.get("channels", {}).get("вайпы")
    channel = guild.get_channel(int(ident)) if ident and str(ident).isdigit() else None
    if not channel or getattr(channel, "type", None) != discord.ChannelType.text or channel.guild.id != guild.id:
        return None
    return channel


def receipt_db():
    from bunker_access import db
    c = db()
    c.execute("""CREATE TABLE IF NOT EXISTS wipe_publications(
        gid TEXT NOT NULL, wipe INTEGER NOT NULL, channel TEXT NOT NULL,
        webhook TEXT NOT NULL, message TEXT NOT NULL, revision INTEGER NOT NULL,
        published INTEGER NOT NULL,
        PRIMARY KEY(gid,wipe,channel))""")
    return c


def publication_status(b, guild, wipe):
    channel = channel_for(b, guild)
    if not channel:
        return {"channel": None, "ready": False}
    perm = channel.permissions_for(guild.me)
    ready = all(getattr(perm, key, False) for key in
                ("view_channel", "manage_webhooks", "send_messages", "embed_links", "attach_files"))
    row = receipt_db().execute(
        "SELECT message,revision,published FROM wipe_publications WHERE gid=? AND wipe=? AND channel=?",
        (str(guild.id), wipe, str(channel.id))).fetchone()
    return dict(channel=str(channel.id), name=channel.name, ready=ready,
                last=dict(row) if row else None)


def gif_card(server, wipe, counts):
    """Compose the project's existing animated wipe asset with live snapshot data."""
    from PIL import Image, ImageDraw, ImageFont, ImageSequence
    path = ROOT / "branding/Discord/01_Discord/Animated/bnkr_wipe.gif"
    stamp = datetime.fromtimestamp(wipe, timezone(timedelta(hours=3))).strftime("%d.%m.%Y  %H:%M МСК")
    font_path = ROOT / "assets/font.ttf"
    def font(n):
        return ImageFont.truetype(str(font_path), n)
    def write(draw, x, y, value, size, color, width=485):
        value = str(value).replace("\n", " ")
        while value and draw.textlength(value, font=font(size)) > width:
            value = value[:-1]
        draw.text((x, y), value, font=font(size), fill=color)
    out = io.BytesIO()
    frames = []
    with Image.open(path) as source:
        durations = []
        for frame in ImageSequence.Iterator(source):
            image = Image.new("RGB", (760, 284), "#171b21")
            draw = ImageDraw.Draw(image)
            for x in range(0, 760, 24):
                draw.line((x, 0, x, 284), "#20262d")
            for y in range(0, 284, 24):
                draw.line((0, y, 760, y), "#20262d")
            draw.rectangle((0, 0, 7, 284), fill="#ff743e")
            write(draw, 28, 20, "BUNKER  /  WIPE CENTER", 18, "#ff9567")
            write(draw, 28, 57, "ВАЙП", 46, "#ffffff")
            write(draw, 28, 121, server or "Сервер не указан", 28, "#ffffff")
            write(draw, 28, 165, stamp, 22, "#ff9567")
            write(draw, 28, 219, "Готовы: {}   /   Под вопросом: {}".format(
                counts["yes"], counts["maybe"]), 18, "#dee5eb")
            graphic = frame.convert("RGBA")
            graphic.thumbnail((210, 210))
            image.paste(graphic, (535+(210-graphic.width)//2, 37+(210-graphic.height)//2), graphic)
            frames.append(image.quantize(128))
            durations.append(max(70, int(frame.info.get("duration", 125))))
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:],
                   duration=durations, loop=0, optimize=True)
    return out.getvalue()


async def publish(b, guild, uid, data):
    import discord
    from bunker_network import readiness_for
    from render_budget import render
    if not admin(b, guild, uid):
        raise web.HTTPForbidden()
    info = readiness_for(guild, b, uid, {})
    check(data.get("confirm") is True and info["wipe"] and
          data.get("wipe") == info["wipe"] and data.get("revision") == info["revision"],
          "Сначала сохраните актуальный план и подтвердите публикацию.")
    channel = channel_for(b, guild)
    status = publication_status(b, guild, info["wipe"])
    check(channel and status["ready"] and data.get("channel") == str(channel.id),
          "Проверьте привязку канала «вайпы» и права бота: просмотр, отправка, ссылки, вложения, управление вебхуками.")
    note = field(data, "note", 500)
    check(not getattr(b, "_wipe_publishing", False) and
          not getattr(b, "busy", False) and not b.s.get("rebuild") and
          not (getattr(b, "lock", None) and b.lock.locked()),
          "Сервер занят. Повторите позже.")
    b._wipe_publishing = True
    try:
        plan = info["plan"]
        counts = info["counts"]
        wipe = info["wipe"]
        server = plan.get("server") or "Сервер не указан"
        card = await render(gif_card, server, wipe, counts)
        embed = discord.Embed(title="☢ WIPE CENTER", colour=0xFF743E,
                              description=f"**{server}**\nНачало: <t:{wipe}:F> · <t:{wipe}:R>\n"
                              f"Готовы: {counts['yes']} · Под вопросом: {counts['maybe']} · Не смогут: {counts['no']}")
        if note:
            embed.add_field(name="Сообщение штаба", value=note, inline=False)
        for key, label in LABELS.items():
            value = plan.get(key, "")
            for i in range(0, len(value), 1024):
                embed.add_field(name=label if not i else label+" (продолжение)",
                                value=value[i:i+1024], inline=False)
        embed.set_footer(text="BUNKER • Готовность: /wipe_ready")
        embed.set_image(url="attachment://wipe.gif")
        if len(embed) > 6000:
            raise web.HTTPBadRequest(text="Слишком много текста для Discord. Сократите план.")
        file = discord.File(io.BytesIO(card), filename="wipe.gif")
        c = receipt_db()
        key = (str(guild.id), wipe, str(channel.id))
        existing = c.execute("SELECT webhook,message FROM wipe_publications WHERE gid=? AND wipe=? AND channel=?", key).fetchone()
        def verify_current():
            from bunker_center import enabled
            # Recheck after slow Discord/GIF work. Never publish another guild's or stale plan.
            check(admin(b, guild, uid) and enabled(b) and b.s.get("plus", {}).get("wipe") == wipe
                  and b.s.get("revision08", 0) == info["revision"]
                  and channel_for(b, guild) == channel and not getattr(b, "busy", False)
                  and not b.s.get("rebuild") and publication_status(b, guild, wipe)["ready"],
                  "План, канал или права изменились. Откройте WIPE CENTER заново.")
        verify_current()
        hooks = [h for h in await channel.webhooks() if h.name == HOOK_NAME
                 and getattr(h.user, "id", None) == guild.me.id]
        hook = next((h for h in hooks if existing and str(h.id) == existing["webhook"]), None)
        if not hook:
            hook = next(iter(hooks), None)
        if not hook:
            verify_current()
            hook = await channel.create_webhook(name=HOOK_NAME, reason="BUNKER • ручная публикация вайпа")
        verify_current()
        if existing and str(hook.id) == existing["webhook"]:
            try:
                message = await hook.edit_message(int(existing["message"]), embed=embed,
                                                  attachments=[file], allowed_mentions=discord.AllowedMentions.none())
            except discord.NotFound:
                verify_current()
                file = discord.File(io.BytesIO(card), filename="wipe.gif")
                message = await hook.send(embed=embed, file=file, wait=True,
                                          allowed_mentions=discord.AllowedMentions.none())
        else:
            message = await hook.send(embed=embed, file=file, wait=True,
                                      allowed_mentions=discord.AllowedMentions.none())
        try:
            c.execute("""INSERT OR REPLACE INTO wipe_publications
                (gid,wipe,channel,webhook,message,revision,published) VALUES(?,?,?,?,?,?,?)""",
                      (*key, str(hook.id), str(message.id), info["revision"], int(time.time())))
        except Exception:
            logging.exception("WIPE CENTER: Discord confirmed but receipt could not be saved")
            return dict(ok=True, message=str(message.id), channel=str(channel.id), tracked=False)
        b.health8.log(b, guild, uid, "Публикация WIPE CENTER", str(message.id))
        return dict(ok=True, message=str(message.id), channel=str(channel.id), tracked=True)
    except discord.HTTPException:
        raise web.HTTPBadRequest(text="Discord не подтвердил публикацию. Проверьте канал и права; перед повтором проверьте, не появилось ли сообщение.")
    finally:
        b._wipe_publishing = False
