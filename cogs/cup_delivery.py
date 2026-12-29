"""Recover a Discord message accepted before the process saved its ID."""
import secrets
import discord as d


async def deliver(db, c, channel, slot, content, **kwargs):
    if not c.get("managed"):
        return await channel.send(content, **kwargs)
    ledger = c.setdefault("sending", {})
    key = f"{channel.id}/{slot}"
    tag = ledger.get(key)
    if tag:
        # Never use the title or channel name to infer ownership.
        async for message in channel.history(limit=100):
            if (message.author.id == channel.guild.me.id and not getattr(message,"webhook_id",None)
                    and message.content.endswith(tag)):
                ledger.pop(key, None)
                if c.get("uncertain")==key:
                    c.pop("uncertain",None)
                return message
        if key not in c.get("retry_sends", []):
            c["uncertain"] = key
            db.save()
            raise ValueError("Нет подтверждения публикации. Проверьте последние сообщения в канале "
                             + str(channel.id) + " и подтвердите повтор в панели.")
        c["retry_sends"].remove(key)
    else:
        tag = " · №" + c["id"] + "/" + secrets.token_hex(4)
        ledger[key] = tag
    db.save()
    try:
        msg = await channel.send(content[:2000-len(tag)] + tag, **kwargs)
    except d.HTTPException as exc:
        if 400 <= exc.status < 500:
            ledger.pop(key, None)
            db.save()
        raise
    ledger.pop(key, None)
    return msg
