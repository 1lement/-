"""Discord resources owned by one tournament. Never claim objects by display name."""
import logging
import time
import discord as d
from bunker_roles import union
from . import cup_rules as rules
from .cup_delivery import deliver

TITLE = "🏆 Победитель турнира"
TEMP = "🏆 Турнир"
REASON = "BUNKER • турнир "
MANAGERS = ("Лидер", "Офицер")
PERMISSIONS = {
    "manage_roles": "Управлять ролями", "manage_channels": "Управлять каналами",
    "view_channel": "Просматривать каналы", "send_messages": "Отправлять сообщения",
    "read_message_history": "Читать историю", "connect": "Подключаться",
    "speak": "Говорить",
}


def preflight(g):
    perms = g.me.guild_permissions
    missing = [title for field, title in PERMISSIONS.items() if not getattr(perms, field, False)]
    if missing and not perms.administrator:
        raise ValueError("Для турнира боту нужны права «" + "», «".join(missing) + "».")


def active_entries(c):
    alive = set(filter(None, c["rounds"][0]))
    for a, row in enumerate(c["rounds"][1:]):
        for j, winner in enumerate(row):
            if winner:
                alive.difference_update(x for x in c["rounds"][a][2*j:2*j+2] if x != winner)
    # Keep semifinal losers in their rooms until the optional bronze match ends.
    rounds = c["rounds"]
    if (c.get("bronzeEnabled") and len(rounds)>=3 and not c.get("bronzeWinner")
            and sum(bool(k) for k in rounds[0])>=4):
        for j, winner in enumerate(rounds[-2]):
            pair=rounds[-3][j*2:j*2+2]
            if winner and all(pair):
                alive.update(k for k in pair if k!=winner)
    return alive


def active_players(c):
    return {uid for key in active_entries(c) for uid in rules.members(c,key)}


def note(db, c, step):
    c["step"] = step
    c["updated"] = int(time.time())
    db.save()


def validate_role(g, role):
    if (role.id == g.id or role.managed or role.permissions.value
            or not role.is_assignable()):
        raise ValueError("Проверьте роль «" + role.name + "». Она должна быть ниже роли бота и без общих прав.")


async def create_tracked(db, state, key, title, create, *args, **kwargs):
    # A transport timeout can hide a successfully created Discord object.
    # Require the operator to inspect the guild before retrying an ambiguous mutation.
    marker="creating10"
    cup=db.s.get("cup") or {}
    scope=cup if state is cup or state is cup.get("resources") else db.s
    if scope.get(marker):
        raise ValueError("Проверьте в Discord, создан ли объект «"+scope[marker]+"». "
                         "Устраните возможный дубликат и нажмите «Восстановить».")
    scope[marker]=title
    db.save()
    try:
        obj=await create(*args, **kwargs)
    except d.HTTPException as exc:
        if 400<=exc.status<500:
            scope.pop(marker,None)
            db.save()
        raise
    state[key]=obj.id
    scope.pop(marker,None)
    db.save()
    return obj


async def managed_role(g, db, state, key, title, reason, colour=None):
    rid = state.get(key)
    role = g.get_role(rid) if rid else None
    if rid and not role:
        role = next((r for r in await g.fetch_roles() if r.id == rid), None)
    if role is None:
        role = await create_tracked(db,state,key,title,g.create_role,name=title, permissions=d.Permissions.none(),
                                   colour=d.Colour(colour or (0xE7B44B if title == TITLE else 0xEE6941)),
                                   mentionable=False, reason=reason)
    bound = set(db.s.get("roles",{})) | set(db.s.get("role_links",{}))
    if role.id in union(db.s,bound) or role.id in db.s.get("external_roles",()):
        raise ValueError("Турнирная роль используется для другой функции. Проверьте привязки.")
    validate_role(g, role)
    return role


async def award(g, db):
    """The guild title is never a child of a cup or a cleanup target."""
    s = db.s
    pending = s.get("cup_awards", {})
    if not pending or s.get("cup_award_retry", 0) > time.time():
        return
    try:
        # Keep a pending award for an absent champion, including across new cups.
        present = [(u,g.get_member(int(u))) for u in pending]
        if not any(m for _,m in present):
            s["cup_award_error"] = "Победителя нет на сервере. Титул ожидает его возвращения."
            s["cup_award_retry"] = int(time.time()) + 60
            db.save()
            return
        role = await managed_role(g,db,s,"cup_title_id",TITLE,"BUNKER • титул чемпионов")
        board = rules.standings(s)
        earned = s.setdefault("cup_tier_ids", {})
        tiers = {}
        failure = None
        for u, m in present:
            if not m:
                continue
            try:
                if role not in m.roles:
                    await m.add_roles(role, reason=REASON + pending[u] + " • победитель")
                for number, threshold, title, colour in rules.tier_config(s):
                    if board.get(u, {}).get("managedWins", 0) < threshold:
                        break
                    if number not in tiers:
                        tiers[number] = await managed_role(g,db,earned,str(number),title,
                                                           "BUNKER • титул за победы",colour)
                    if tiers[number] not in m.roles:
                        await m.add_roles(tiers[number], reason=REASON + pending[u] + " • " + title)
            except (d.HTTPException,ValueError,OSError) as exc:
                # A single unavailable champion must not block their teammates.
                failure = exc
                continue
            s.setdefault("cup_honours", {})[u] = pending.pop(u)
            db.save()
        if failure is not None:
            raise failure
        s.pop("cup_award_error",None)
        s.pop("cup_award_retry",None)
    except (d.HTTPException, ValueError, OSError) as exc:
        logging.warning("Титул турнира %s: %s", g.id, exc)
        s["cup_award_error"] = str(exc) if isinstance(exc,ValueError) else "Не удалось выдать титул. Проверьте права бота и порядок ролей."
        s["cup_award_retry"] = int(time.time()) + 60
    db.save()


def access(g, s, c, role, users=(), *, common=False, readonly=False):
    """Every room gets its own explicit permissions before it becomes visible."""
    def allow(write=True):
        return d.PermissionOverwrite(view_channel=True, connect=True, speak=True,
                                     send_messages=write, read_message_history=True)
    perms = {g.default_role:d.PermissionOverwrite(view_channel=False,connect=False),
             g.me:allow()}
    for rid in union(s, MANAGERS):
        r = g.get_role(rid)
        if r and r.id != g.id and not r.managed:
            perms[r] = allow()
    for uid in [c["host"], *c.get("judges", [])]:
        member = g.get_member(int(uid))
        if member:
            perms[member] = allow()
    if common:
        perms[role] = allow(not readonly)
    for uid in users:
        member = g.get_member(int(uid))
        if member:
            perms[member] = allow()
    return perms


def signature(overwrites):
    return {item.id:(a.value,b.value) for item, ow in overwrites.items()
            for a,b in [ow.pair()]}


async def lookup(g, cid):
    if not cid:
        return None
    channel = g.get_channel(cid)
    if channel is None:
        try:
            channel = await g.fetch_channel(cid)
        except d.NotFound:
            return None
    if channel.guild.id != g.id:
        raise ValueError("Канал принадлежит другому серверу. Проверьте ID.")
    return channel


async def ensure(g, db, c, key, label, kind, perms, category=None):
    records = c.setdefault("resources", {})
    ch = await lookup(g,records.get(key))
    why = REASON + c["id"]
    if not ch:
        create = {"category":g.create_category,"text":g.create_text_channel,
                  "voice":g.create_voice_channel}[kind]
        kw = {"category":category} if category else {}
        ch = await create_tracked(db,records,key,label,create,label[:95],overwrites=perms,reason=why,**kw)
    else:
        if ch.type.name != kind:
            raise ValueError("Изменился тип канала «" + label + "». Проверьте его вручную.")
        changes = {}
        if category and ch.category_id != category.id:
            changes.update(category=category,sync_permissions=False)
        if signature(ch.overwrites) != signature(perms):
            changes["overwrites"] = perms
        if changes:
            await ch.edit(reason=why,**changes)
    return ch


async def drop(g, db, c, key):
    records = c["resources"]
    cid = records[key]
    if cid in db.s.get("channels",{}).values() or cid in db.s.get("cats",{}).values():
        raise ValueError("Временный канал привязан как постоянный. Сначала снимите привязку.")
    ch = await lookup(g,cid)
    if ch:
        if key == "category" and any(v.category_id == cid for v in g.channels):
            raise ValueError("В категории остались каналы. Проверьте их перед удалением категории.")
        try:
            await ch.delete(reason=REASON + c["id"])
        except d.NotFound:
            pass
    del records[key]
    db.save()


def room_plan(b,c):
    match_rooms = c.get("mode") == "pair" or (
        c.get("room_policy") == "match" and c.get("teamSize", 1) > 1
    )
    if match_rooms:
        for a, j, pair in b.arena.matches(c):
            group = [uid for key in pair for uid in rules.members(c, key)]
            labels = []
            for key in pair:
                roster = ", ".join(c.get("players", {}).get(uid, uid)
                                    for uid in rules.members(c, key))
                labels.append(b.arena.label(c, key) + (" · " + roster if roster else ""))
            title = f"Матч {a + 1}.{j + 1} · " + " vs ".join(labels)
            yield f"m{a}-{j}", title[:95], group
        return
    if c.get("teams"):
        for key in sorted(active_entries(c)):
            yield "u"+key, b.arena.label(c,key), rules.members(c,key)
        return
    alive = active_players(c)
    if c["mode"] == "personal":
        for u in sorted(alive):
            yield "u"+u, b.arena.label(c,u), [u]
    else:
        for a,j,pair in b.arena.matches(c):
            yield f"m{a}-{j}", f"Матч {a+1}.{j+1} · " + " vs ".join(c["players"][u] for u in pair), pair


def link(c, uid):
    key = c.get("room_map",{}).get(str(uid),"wait")
    return c.get("resources",{}).get(key)


async def announce(b,g,c,info):
    """One match notice per actual pairing, including after a restart."""
    sent = c.setdefault("notified",{})
    for a,j,pair in b.arena.matches(c):
        users = [uid for k in pair for uid in rules.members(c,k)]
        slots = [link(c,u) for u in users]
        stamp = str([a,j,pair,slots,info.id])
        key = f"{a}.{j}"
        if sent.get(key) == stamp:
            continue
        lines = ["🥉 **Матч за бронзу**" if (a,j)==rules.bronze_slot(c) else f"🏆 **Раунд {a+1} · Матч {j+1}**"]
        for k in pair:
            group = rules.members(c,k)
            lines.append(b.arena.label(c,k)+" · "+" ".join(f"<@{u}>" for u in group)+f" → <#{link(c,group[0])}>")
        await deliver(b.db,c,info,"match."+key,"\n".join(lines),allowed_mentions=d.AllowedMentions(
            users=[d.Object(id=int(u)) for u in users],roles=False,everyone=False))
        sent[key]=stamp
        b.db.save()


async def reconcile(b,g,c):
    db, s = b.db,b.s
    preflight(g)
    reason = REASON+c["id"]
    role = await managed_role(g,db,c,"temp_role",TEMP,reason)
    if role.id in (s.get("cup_title_id"), *s.get("cup_tier_ids", {}).values()):
        raise ValueError("У титула и временной роли совпали ID. Проверьте настройки.")
    def perms(*args, **kwargs):
        return access(g,s,c,role,*args,**kwargs)
    cat = await ensure(g,db,c,"category","🏆 "+c["name"]+" · №"+c["id"],"category",perms(common=True))
    alive = active_players(c)
    roster = {uid for k in c["rounds"][0] for uid in rules.members(c,k)}
    plan = list(room_plan(b,c))
    needed = {key for key,_,_ in plan}
    for key in list(c["resources"]):
        if key.startswith(("u","m")) and key not in needed:
            await drop(g,db,c,key)
    for u in sorted(roster):
        m = g.get_member(int(u))
        if not m:
            continue
        if u in alive and role not in m.roles:
            await m.add_roles(role,reason=reason)
        if u not in alive and role in m.roles:
            await m.remove_roles(role,reason=reason)
    info = await ensure(g,db,c,"info","информация","text",perms(common=True,readonly=True),cat)
    await ensure(g,db,c,"chat","чат-турнира","text",perms(common=True),cat)
    await ensure(g,db,c,"wait","Ожидание","voice",perms(common=True),cat)
    judges = await ensure(g,db,c,"judges","Судейская","voice",perms(),cat)
    c["room_map"] = {u:key for key,_,group in plan for u in group}
    for key,label,group in plan:
        await ensure(g,db,c,key,label,"voice",perms(group),cat)
    db.save()
    if c.get("brief") != info.id:
        await deliver(db,c,info,"rules",f"🏆 **{d.utils.escape_markdown(c['name'])}** · {rules.format_name(c)}\n"
                        f"{d.utils.escape_markdown(c['info'])}\n"
                        f"Ведущий <@{c['host']}> · Ожидание <#{c['resources']['wait']}>\n"
                        f"Сетка и результаты <#{s['channels']['турниры']}>",
                        allowed_mentions=d.AllowedMentions.none())
        c["brief"] = info.id
        db.save()
    if c.get("report_id") != judges.id:
        await deliver(db,c,judges,"judges",f"<@{c['host']}> Турнир №{c['id']} готов. Игроков — {len(alive)}, игровых комнат — {len(plan)}. "
                          "Используйте кнопки для перехода в комнаты и записи результатов.",
                          view=b.buttons(f"cup.{c['id']}.manage|Управление",f"cup.{c['id']}.links|Комнаты"),
                          allowed_mentions=d.AllowedMentions(
                              everyone=False,roles=False,users=[d.Object(id=int(c["host"]))]))
        c["report_id"] = judges.id
        db.save()
    missing = sorted(u for u in alive if not g.get_member(int(u)))
    if missing != c.get("absent",[]):
        if missing:
            names = ", ".join(c["players"][u] for u in missing)
            await deliver(db,c,judges,"absent","Покинули сервер — "+names[:1500]+". Проверьте матч и при необходимости выберите дисквалификацию.",
                              allowed_mentions=d.AllowedMentions.none())
        c["absent"]=missing
        db.save()
    if not c.get("paused"):
        await announce(b,g,c,info)


async def cleanup(g,db,c):
    """Remove only IDs recorded as created for this cup. A lost permission is retryable."""
    c.pop("creating10",None)
    for key in list(c.get("resources",{})):
        if key != "category":
            await drop(g,db,c,key)
    if c.get("temp_role"):
        rid = c["temp_role"]
        bound = set(db.s.get("roles",{})) | set(db.s.get("role_links",{}))
        if (rid in (db.s.get("cup_title_id"), *db.s.get("cup_tier_ids", {}).values()) or rid in union(db.s,bound)
                or rid in db.s.get("external_roles",())):
            raise ValueError("Временная роль стала постоянной. Проверьте привязки ролей.")
        role = g.get_role(rid) or next((r for r in await g.fetch_roles() if r.id==rid),None)
        if role:
            try:
                await role.delete(reason=REASON+c["id"])
            except d.NotFound:
                pass
        del c["temp_role"]
        db.save()
    if "category" in c.get("resources",{}):
        await drop(g,db,c,"category")
    c["cleaned"] = True
    c["room_map"] = {}
    note(db,c,"Очистка завершена")
