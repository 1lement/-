"""One private Discord message per component or modal navigation chain."""
import logging
import discord as d


def source(i):
    msg = getattr(i, "message", None)
    return (
        getattr(i, "type", None) in (d.InteractionType.component, d.InteractionType.modal_submit)
        and getattr(getattr(msg, "flags", None), "ephemeral", False) is True
        and getattr(getattr(msg, "author", None), "id", None) == getattr(i, "application_id", 0)
    )


async def defer(i, *, ephemeral=True, thinking=True):
    if getattr(i.response, "type", None) in (
        d.InteractionResponseType.deferred_channel_message,
        d.InteractionResponseType.deferred_message_update,
    ):
        return
    return await i.response.defer(ephemeral=ephemeral, thinking=False if source(i) else thinking)


async def _deliver(i, follow, *args, **kw):
    # Discord accepts view=None for edits, but Webhook.send requires omission.
    if kw.get("view") is None:
        kw.pop("view", None)
    if not source(i):
        method = i.followup.send if follow else i.response.send_message
        return await method(*args, **kw)
    content = args[0] if args else kw.pop("content", None)
    # A deferred channel message is a separate response. Only type 6 targets
    # the originating message. Never edit a public channel message.
    deferred = i.response.type == d.InteractionResponseType.deferred_message_update
    if i.extras.get("window_sent") or (i.response.is_done() and not deferred):
        kw["ephemeral"] = True
        return await i.followup.send(content, **kw)
    payload = dict(content=content, embed=kw.get("embed"), view=kw.get("view"),
                   attachments=[kw["file"]] if kw.get("file") else list(kw.get("files", [])),
                   allowed_mentions=kw.get("allowed_mentions") or d.AllowedMentions.none())
    try:
        method = i.edit_original_response if deferred else i.response.edit_message
        result = await method(**payload)
    except d.NotFound as exc:
        if exc.code != 10008:
            raise
        logging.info("Скрытое окно закрыто, отправляем ответ отдельно")
        for file in payload["attachments"]:
            file.reset()
        kw["ephemeral"] = True
        send = i.followup.send if i.response.is_done() else i.response.send_message
        result = await send(content, **kw)
    i.extras["window_sent"] = True
    return result


async def follow(i, *args, **kw):
    return await _deliver(i, True, *args, **kw)


async def respond(i, *args, **kw):
    return await _deliver(i, False, *args, **kw)
