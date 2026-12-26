"""Owner console on loopback. Only server-issued actions can be submitted."""

import asyncio, json, secrets, logging, time, base64
from pathlib import Path
from types import SimpleNamespace as N
from aiohttp import web
import discord as d

ORIGIN = "http://127.0.0.1:8795"


class Output:
    def __init__(self, emit):
        self.emit = emit
        self.items = []

    async def defer(self, **kwargs):
        return None

    def is_done(self):
        return True

    async def send_modal(self, form):
        self.items.append(
            dict(
                text=form.title,
                controls=[self.emit(form.key, fields=[v.label for v in form.children])],
            )
        )

    async def send(self, text=None, **kw):
        embed = kw.get("embed")
        view = kw.get("view")
        if embed:
            text = (
                (embed.title or "")
                + "\n"
                + (embed.description or "")
                + "".join("\n" + f.name + " · " + f.value for f in embed.fields)
            )
        card = dict(text=str(text or ""), controls=[])
        if view:
            for c in view.children:
                cid = getattr(c, "custom_id", None)
                if not cid or not cid.startswith("b7:"):
                    continue
                opts = [(o.label, o.value) for o in getattr(c, "options", [])]
                kind = (
                    "roles"
                    if isinstance(c, d.ui.RoleSelect)
                    else "channels"
                    if isinstance(c, d.ui.ChannelSelect)
                    else "users"
                    if isinstance(c, d.ui.UserSelect)
                    else ""
                )
                card["controls"].append(
                    self.emit(
                        cid[3:],
                        label=getattr(c, "label", None)
                        or getattr(c, "placeholder", None),
                        kind=kind,
                        opts=opts,
                        multi=getattr(c, "max_values", 1) > 1,
                    )
                )
        file = kw.get("file")
        if file:
            data = file.fp.read()
            if file.filename.endswith(".gif"):
                card["image"] = (
                    "data:image/gif;base64," + base64.b64encode(data).decode()
                )
            elif file.filename.endswith(".txt"):
                card["text"] += "\n" + data.decode("utf-8-sig", "replace")[:12000]
        self.items.append(card)

    send_message = send


async def start(host):
    secret = secrets.token_urlsafe(32)
    actions = {}

    async def index(request):
        if request.host != "127.0.0.1:8795":
            raise web.HTTPForbidden()
        return web.Response(
            text=Path("core/panel.html").read_text(encoding="utf8"),
            content_type="text/html",
            headers={
                "Cache-Control": "no-store",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
            },
        )

    async def api(request):
        if (
            request.host != "127.0.0.1:8795"
            or request.headers.get("Origin") != ORIGIN
            or not secrets.compare_digest(
                request.headers.get("Authorization", ""), secret
            )
        ):
            raise web.HTTPForbidden()
        data = await request.json()
        gid = int(data.get("id", 0))
        if not gid:
            return web.json_response(
                [[str(gid), b.bot.guilds[0].name] for gid, b in host.apps.items()]
            )
        b = host.apps.get(gid)
        if not b:
            raise web.HTTPNotFound()
        g = b.bot.guilds[0]
        user = g.get_member(g.owner_id)
        if not user:
            return web.json_response(
                [
                    {
                        "text": "Владелец сервера недоступен. Проверьте Members Intent."
                    }
                ]
            )
        now = time.monotonic()
        for a, row in list(actions.items()):
            if row[0] < now or len(actions) > 2500:
                actions.pop(a, None)

        def emit(key, label=None, kind="", opts=None, multi=False, fields=None):
            token = secrets.token_urlsafe(15)
            if kind:
                opts = [
                    (str(item), str(item.id))
                    for item in getattr(
                        g,
                        {"roles": "roles", "channels": "channels", "users": "members"}[
                            kind
                        ],
                    )
                    if item != g.default_role
                ]
            actions[token] = (now + 900, gid, key, fields, opts, multi)
            return dict(
                token=token,
                label=label or "Отправить",
                fields=fields,
                options=opts,
                multi=multi,
            )

        ticket = data.get("token")
        if not ticket:
            groups = [
                dict(
                    text=f"{g.name}   /   {g.member_count} участников   /   {len(b.s['rooms'])} приватных комнат",
                    controls=[
                        emit(k, t)
                        for k, t in [
                            ("admin8", "Лидер"),
                            ("settings", "Привязки"),
                            ("diag", "Диагностика"),
                            ("extroles", "Штаб"),
                            ("handbook", "Справочник"),
                            ("review", "Заявки"),
                            ("maintenance", "Техработы"),
                            ("backup", "Копия"),
                            ("activity", "Активность"),
                            ("guides", "Памятка"),
                        ]
                    ],
                )
            ]
            if b.s.get("ready"):
                for name, card, buttons in (*b.panels(g), ("рейтинг", *b.bunker.stats_panel(b))):
                    if name in (
                        "управление",
                        "контракты",
                        "профиль",
                        "рейтинг",
                        "отпуск",
                        "терминал",
                        "тикеты",
                        "вступить-в-клан",
                    ):
                        groups.append(
                            dict(
                                text=card[1] + "\n" + "\n".join(map(str, card[2])),
                                controls=[emit(*p.split("|", 1)) for p in buttons],
                            )
                        )
                for key, e in list(b.s["events"].items()):
                    if not e["closed"]:
                        card, buttons = b.eventcard(key, e)
                        groups.append(
                            dict(
                                text=card[1] + "\n" + "\n".join(card[2]),
                                controls=[emit(*p.split("|", 1)) for p in buttons],
                            )
                        )
            else:
                groups[0]["controls"].extend(
                    [emit("full_setup", "Развернуть"), emit("repair", "Привязать")]
                )
            return web.json_response(groups)
        row = actions.pop(ticket, None)
        if not row or row[1] != gid:
            raise web.HTTPConflict()
        _, _, key, labels, opts, multi = row
        values = data.get("values", [])
        if not all(isinstance(v, str) and len(v) <= 500 for v in values):
            raise web.HTTPBadRequest()
        if labels:
            if len(values) != len(labels):
                raise web.HTTPBadRequest()
        elif len(values) > (25 if multi else 1) or any(
            v not in {str(o[1]) for o in opts or []} for v in values
        ):
            raise web.HTTPBadRequest()
        out = Output(emit)
        c = b.chan(g, "управление")
        i = N(
            user=user,
            guild=g,
            channel=c,
            channel_id=getattr(c, "id", 0),
            data=dict(values=values, custom_id="b7:" + key),
            extras={},
            response=out,
            followup=out,
            edit_original_response=out.send,
            message=None,
            id=d.utils.time_snowflake(d.utils.utcnow()),
        )
        await b.handle(i, key, values if labels else None)
        return web.json_response(
            out.items or [dict(text="Проверьте результат в Discord.")]
        )

    app = web.Application(client_max_size=64000)
    app.router.add_get("/", index)
    app.router.add_post("/api", api)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 8795).start()
    print("Закрытая панель • не пересылайте ссылку", ORIGIN + "/#" + secret)
    return runner
