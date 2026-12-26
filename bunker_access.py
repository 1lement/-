"""Private installation requests, guild grants and revocable browser sessions."""
import asyncio, hashlib, json, logging, os, re, sqlite3, time
from pathlib import Path
from aiohttp import web

import bunker_guard
import bunker_roles
DB=None
WEEK=7*86400
def db():
    global DB
    if DB is None:
        Path("data").mkdir(exist_ok=True)
        conn=sqlite3.connect("data/bunker-access.db",isolation_level=None)
        conn.row_factory=sqlite3.Row
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS grants(gid TEXT PRIMARY KEY,name TEXT,status TEXT,expires INT,reason TEXT,applicant TEXT,details TEXT,updated INT);
        CREATE TABLE IF NOT EXISTS prefs(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS browsers(key TEXT PRIMARY KEY,uid TEXT,expiry INT,profile TEXT);
        CREATE TABLE IF NOT EXISTS usage(day TEXT PRIMARY KEY,commands INT);
        CREATE TABLE IF NOT EXISTS letters(uid TEXT,sender TEXT,ts INT,body TEXT);
        CREATE TABLE IF NOT EXISTS planned(id INTEGER PRIMARY KEY,due INT,title TEXT,body TEXT);
        CREATE TABLE IF NOT EXISTS audit(ts INT,event TEXT);
        CREATE TABLE IF NOT EXISTS applications(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            gid TEXT, name TEXT, applicant_uid TEXT, applicant_name TEXT,
            member_count INT, description TEXT, comment TEXT,
            status TEXT DEFAULT 'pending',
            ticket_channel_id TEXT,
            created INT, updated INT
        );
        CREATE TABLE IF NOT EXISTS request_attempts(uid TEXT, ts INT);
        CREATE INDEX IF NOT EXISTS request_attempts_uid ON request_attempts(uid,ts);
        CREATE TABLE IF NOT EXISTS clan_profiles(
            gid TEXT PRIMARY KEY,
            name TEXT,
            tag TEXT,
            description TEXT,
            invite_link TEXT,
            contact_discord TEXT,
            contact_name TEXT,
            specialization TEXT,
            member_count INT DEFAULT 0,
            avg_online INT DEFAULT 0,
            wipe_schedule TEXT,
            requirements TEXT,
            social_links TEXT,
            logo_url TEXT,
            banner_url TEXT,
            is_public INT DEFAULT 1,
            created INT,
            updated INT
        );
        CREATE TABLE IF NOT EXISTS clan_applications(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            clan_gid TEXT,
            applicant_uid TEXT,
            applicant_name TEXT,
            message TEXT,
            status TEXT DEFAULT 'pending',
            ticket_channel_id TEXT,
            created INT,
            updated INT
        );
        CREATE TABLE IF NOT EXISTS dev_requests_channel(
            guild_id TEXT PRIMARY KEY,
            channel_id TEXT,
            created INT
        );
        CREATE TABLE IF NOT EXISTS web_metrics(
            day TEXT PRIMARY KEY, views INTEGER NOT NULL DEFAULT 0,
            oauth INTEGER NOT NULL DEFAULT 0
        );
        """)
        # Existing installations retain data, including explicit publication choices.
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            for table, columns in {
                "clan_profiles": {
                    "voice_hours": "REAL NOT NULL DEFAULT 0",
                    "recruiting": "INTEGER NOT NULL DEFAULT 1",
                    "min_age": "INTEGER",
                    "min_hours": "INTEGER",
                    "panel_note": "TEXT NOT NULL DEFAULT ''",
                    "roster_summary": "TEXT NOT NULL DEFAULT '{}'",
                    "online_count": "INTEGER",
                    "telemetry_at": "INTEGER NOT NULL DEFAULT 0",
                    "region": "TEXT NOT NULL DEFAULT ''",
                    "server_type": "TEXT NOT NULL DEFAULT ''",
                    "achievements": "TEXT NOT NULL DEFAULT ''",
                },
                "applications": {
                    "requested_plan": "TEXT NOT NULL DEFAULT 'Basic'",
                    "invite_link": "TEXT NOT NULL DEFAULT ''",
                    "contact_discord": "TEXT NOT NULL DEFAULT ''",
                    "clan_info": "TEXT NOT NULL DEFAULT ''",
                    "dm_message_id": "TEXT",
                    "dm_attempts": "INTEGER NOT NULL DEFAULT 0",
                    "dm_next_retry": "INTEGER NOT NULL DEFAULT 0",
                    "dm_error": "TEXT NOT NULL DEFAULT ''",
                    "install_url": "TEXT NOT NULL DEFAULT ''",
                    "install_sent": "TEXT NOT NULL DEFAULT ''",
                    "install_error": "TEXT NOT NULL DEFAULT ''",
                },
                "clan_applications": {"reason": "TEXT NOT NULL DEFAULT ''"},
            }.items():
                existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
                for column, definition in columns.items():
                    if column not in existing:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            conn.execute("CREATE INDEX IF NOT EXISTS applications_delivery ON applications(status,dm_next_retry)")
            conn.execute("CREATE INDEX IF NOT EXISTS clan_applications_lookup ON clan_applications(clan_gid,applicant_uid,status)")
            conn.execute("CREATE INDEX IF NOT EXISTS clan_public_voice ON clan_profiles(is_public,voice_hours DESC,gid)")
            conn.execute("CREATE INDEX IF NOT EXISTS clan_public_name ON clan_profiles(is_public,name COLLATE NOCASE,gid)")
            conn.execute("CREATE INDEX IF NOT EXISTS clan_applicant_history ON clan_applications(applicant_uid,updated DESC)")
        DB=conn
    return DB

def dev():
    value=os.getenv("BUNKER_DEVELOPER_ID","").strip()
    return value if re.fullmatch("[0-9]{15,20}",value) else ""

def pref(k):
    row=db().execute("SELECT value FROM prefs WHERE key=?",(k,)).fetchone()
    return row[0] if row else ""

HOME_DEFAULTS={"headline":"Выживи в игре.\nУправляй за её пределами.",
    "intro":"Единая система для кланов Rust. Набор, операции, состав и безопасность — в Discord и веб-панели BUNKER.",
    "world":"Найди клан по требованиям, региону и активности. Изучи состав, статус набора и отправь заявку — без лишних переходов.",
    "connect":"Установи BASIC бесплатно и запусти /setup в Discord."}

def home_content():
    try:
        value=json.loads(pref('home_content') or '{}')
        return {k:value.get(k,default) for k,default in HOME_DEFAULTS.items()}
    except (ValueError,TypeError,AttributeError):
        return HOME_DEFAULTS.copy()

def log(text):
    db().execute("INSERT INTO audit VALUES(?,?)",(int(time.time()),text))
    db().execute("DELETE FROM audit WHERE rowid <= (SELECT max(rowid)-200 FROM audit)")

def command():
    try:
        db().execute("INSERT INTO usage VALUES(date('now'),1) ON CONFLICT(day) DO UPDATE SET commands=commands+1")
    except sqlite3.Error:
        logging.warning("Не удалось записать статистику")

def web_metric(kind):
    if kind not in ("views", "oauth"):
        raise ValueError("Unknown web metric")
    try:
        db().execute(f"INSERT INTO web_metrics(day,{kind}) VALUES(date('now'),1) "
                     f"ON CONFLICT(day) DO UPDATE SET {kind}={kind}+1")
    except sqlite3.Error:
        logging.exception("Не удалось записать веб-метрику")

def web_stats():
    return dict(db().execute("""SELECT
        coalesce(sum(views),0) AS views_total, coalesce(sum(oauth),0) AS oauth_total,
        coalesce(sum(CASE WHEN day>=date('now','-6 days') THEN views ELSE 0 END),0) AS views_week,
        coalesce(sum(CASE WHEN day>=date('now','-6 days') THEN oauth ELSE 0 END),0) AS oauth_week
        FROM web_metrics""").fetchone())

def activate_basic(guild):
    """Only Discord membership events may provision a new guild."""
    conn = db()
    gid = str(guild.id)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if pref("recovery_required") or grant(gid)["status"] != "none":
            return False
        conn.execute("INSERT INTO grants VALUES(?,?,'active',0,'','','',?)",
                     (gid, guild.name, int(time.time())))
        set_plan(gid, {"plan": "Basic"})
    return True


def initialize(host):
    db().execute("DELETE FROM browsers WHERE expiry<=?",(time.time(),))
    db().execute("""DELETE FROM grants WHERE status='rejected'
        AND EXISTS(SELECT 1 FROM applications a WHERE a.gid=grants.gid AND a.status='rejected')
        AND NOT EXISTS(SELECT 1 FROM applications a WHERE a.gid=grants.gid AND a.status='active')""")
    db().execute("DELETE FROM applications WHERE status='rejected'")
    marker=Path("data/.bunker-access-initialized")
    if not pref("initialized"):
        migrated=marker.exists() or bool(list(Path("data/backups/panel").glob("*.db")))
        if migrated:
            db().execute("INSERT OR REPLACE INTO prefs VALUES('recovery_required','1')")
            log("База доступа отсутствует. Восстановите резервную копию. Доступ временно закрыт.")
        for g in ([] if migrated else host.guilds):
            activate_basic(g)
        db().execute("INSERT INTO prefs VALUES('initialized','1')")

    marker.touch(exist_ok=True)

def grant(gid):
    row=db().execute("SELECT * FROM grants WHERE gid=?",(str(gid),)).fetchone()
    if not row:
        return dict(status="none",expires=0,reason="")
    result=dict(row)
    if row["status"]=="active" and 0<row["expires"]<=time.time():
        result["status"]="expired"
    return result

def allowed(gid):
    return not pref("maintenance") and grant(gid)["status"]=="active"

async def reconcile(host):
    previous_cleanup=0
    next_expiry=0
    while not host.is_closed():
        if time.monotonic() >= next_expiry:
            next_expiry = time.monotonic() + 60
            try:
                import bunker_network
                bunker_network.expire_ads()
            except Exception:
                logging.exception("Удаление истёкших анкет")
        try:
            due(host)
        except Exception:
            logging.exception("Публикация выпуска")
        try:
            await retry_dev_requests(host)
        except Exception:
            logging.exception("Очередь заявок разработчика")
        if time.monotonic()-previous_cleanup>3600:
            db().execute("DELETE FROM browsers WHERE expiry<=?",(time.time(),))
            db().execute("DELETE FROM request_attempts WHERE ts<=?",(int(time.time())-3600,))
            previous_cleanup=time.monotonic()
            try:
                import bunker_network
                bunker_network.clean()
            except Exception:
                logging.exception('Очистка каталога игроков')
            try:
                await asyncio.to_thread(bunker_guard.backup,Path("data"))
            except Exception:
                logging.exception("Копия веб-панели")
                log("Ошибка резервного копирования панели")
        for g in list(host.guilds):
            try:
                if g.id in host.apps:
                    host.apps[g.id].access8.blocked=set(plan(g.id)["disabled"])
                if not allowed(g.id) and g.id in host.apps:
                    async with host.gates.setdefault(g.id,asyncio.Lock()):
                        if not allowed(g.id):
                            await host.detach(g.id)
                elif allowed(g.id) and g.id not in host.apps and not g.unavailable:
                    await host.load(g)
                if not g.unavailable and allowed(g.id):
                    if clan_profile_get(g.id) is None:
                        clan_auto_add(host,g.id,g.name,getattr(g,"member_count",0))
                    clan_sync_profile(host,g.id)
                else:
                    _voice_samples.pop(str(g.id),None)
            except Exception:
                logging.exception("Проверка доступа %s",g.id)
                log("Ошибка изменения доступа · "+str(g.id))
        await asyncio.sleep(15)

def digest(sid):
    return hashlib.sha256(sid.encode()).hexdigest()

def persist(sid,uid,account):
    db().execute("DELETE FROM browsers WHERE expiry<=?",(time.time(),))
    db().execute("INSERT INTO browsers VALUES(?,?,?,?)",(digest(sid),str(uid),int(time.time())+WEEK,json.dumps(account)))

def restore(sid,sessions,accounts):
    if not sid or sid in sessions and sid not in accounts:
        return
    row=db().execute("SELECT * FROM browsers WHERE key=? AND expiry>?",(digest(sid),time.time())).fetchone()
    if row is None:
        sessions.pop(sid,None)
        accounts.pop(sid,None)
    elif sid not in sessions:
        accounts[sid]=json.loads(row["profile"])
        sessions[sid]=(time.monotonic()+row["expiry"]-time.time(),None,int(row["uid"]))

def forget(sid):
    if sid:
        db().execute("DELETE FROM browsers WHERE key=?",(digest(sid),))

def validate_discord_invite(invite):
    """Проверяет, что invite — ссылка Discord (discord.gg или discord.com/invite)."""
    pattern = r'(?:https?://)?(?:discord\.gg|discord\.com/invite)/[A-Za-z0-9-]+/?'
    return isinstance(invite,str) and bool(re.fullmatch(pattern, invite, re.ASCII | re.IGNORECASE))

def validate_discord_contact(contact):
    """Проверяет, что contact — ник Discord (буквы, цифры, _, -) или ID пользователя (цифры)."""
    return isinstance(contact,str) and 2<=len(contact.strip())<=100

def check(ok,text="Проверьте поля формы."):
    if not ok:
        raise web.HTTPBadRequest(text=text)

def field(data,key,size):
    v=data.get(key,"")
    check(isinstance(v,str) and len(v)<=size)
    return v.strip()

async def apply(host,uid,account,data,domain):
    def value(key,limit):
        v=data.get(key,"")
        check(isinstance(v,str) and len(v)<=limit,f"{key}: Допустимо до {limit} символов.")
        return v.strip()
    gid=value("gid",20)
    check(re.fullmatch(r"[0-9]{15,20}",gid),"gid: Выберите сервер Discord.")
    name=next((name for n,name,manage in account["guilds"] if str(n)==gid and manage),None)
    check(name,"gid: Выберите сервер, которым вы управляете в Discord.")
    count=data.get("count")
    check(type(count) is int and 1<=count<=5000,"count: Укажите целое число от 1 до 5000.")
    desc=value("description",400)
    check(len(desc)>=10,"description: Опишите клан или цель подключения (от 10 символов).")
    invite=value("invite",200)
    check(validate_discord_invite(invite),"invite: Введите ссылку discord.gg/… или discord.com/invite/…")
    if not invite.lower().startswith(("http://","https://")):
        invite="https://"+invite
    contact=value("contact",100)
    check(validate_discord_contact(contact),"contact: Укажите контакт Discord (от 2 символов).")
    clan_info=value("clan_info",500)
    requested_plan=data.get('plan','Basic')
    check(requested_plan in ('Basic','Pro'), 'plan: Выберите BUNKER Basic или Pro.')
    check(grant(gid)["status"] in ("none","rejected","expired"),"gid: Заявка или доступ уже существует.")
    db().execute("DELETE FROM request_attempts WHERE ts<=?",(int(time.time())-3600,))
    check(db().execute("SELECT count(*) FROM request_attempts WHERE uid=?",(str(uid),)).fetchone()[0]<5,"Повторите через час.")
    comment=value("comment",300)
    details=f'{account["name"]} · {count} участников\nИнвайт: {invite or "не указан"}\nКонтакт: {contact or "не указан"}\nО клане: {clan_info or "не указано"}\nОписание: {desc}\nКомментарий: {comment or "—"}'
    conn=db()
    now=max(int(time.time()),grant(gid).get("updated",0)+1)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("INSERT OR REPLACE INTO grants VALUES(?,?,'pending',0,'',?,?,?)",
                     (gid,name,str(uid),details,now))
        cur=conn.execute("""INSERT INTO applications
            (gid,name,applicant_uid,applicant_name,member_count,description,comment,status,created,updated,invite_link,contact_discord,clan_info)
            VALUES(?,?,?,?,?,?,?,'pending',?,?,?,?,?)""",
            (gid,name,str(uid),account["name"],count,desc,comment,now,now,invite,contact,clan_info))
        application_id=cur.lastrowid
        conn.execute('UPDATE applications SET requested_plan=? WHERE id=?',(requested_plan,application_id))
        conn.execute("INSERT INTO request_attempts VALUES(?,?)",(str(uid),now))
    log("Заявка · "+gid)
    delivered=await notify_dev_request(host,gid,name,uid,account,invite,contact,clan_info,desc,domain,comment,count,application_id)
    return {"ok":True,"delivered":delivered,"id":application_id}
ACCESS_PRESETS = {"30":"1 мес", "60":"2 мес", "90":"3 мес", "180":"6 мес", "365":"1 год", "0":"Навсегда"}
DM_PRESETS = ("30","60","90","180","365","0","reject")

_dm_inflight=set()

async def retry_dev_requests(host,gid=None):
    if not dev() or (hasattr(host,"is_ready") and not host.is_ready()):
        return
    rows=db().execute("""SELECT * FROM applications WHERE status='pending'
        AND dm_message_id IS NULL AND dm_next_retry<=? AND (? IS NULL OR gid=?) ORDER BY id LIMIT 3""",(int(time.time()),gid,gid)).fetchall()
    tasks=[]
    for row in rows:
        if grant(row['gid'])['status']!='pending':
            continue
        tasks.append(notify_dev_request(host,row['gid'],row['name'],row['applicant_uid'],
            {'name':row['applicant_name']},row['invite_link'],row['contact_discord'],
            row['clan_info'],row['description'],os.getenv('PUBLIC_DOMAIN',''),
            row['comment'] or '',row['member_count'],row['id']))
    if tasks:
        await asyncio.gather(*tasks)

async def notify_dev_request(host,gid,name,uid,account,invite,contact,clan_info,desc,domain,comment="",count=0,application_id=None):
    if application_id in _dm_inflight:
        return False
    if application_id:
        row=db().execute("SELECT status,dm_message_id,dm_attempts FROM applications WHERE id=?",(application_id,)).fetchone()
        if not row or row['status']!='pending' or row['dm_message_id']:
            return False
        attempts=row['dm_attempts']+1
        db().execute("UPDATE applications SET dm_attempts=?,dm_next_retry=? WHERE id=?",
            (attempts,int(time.time())+min(3600,30*2**min(attempts,7)),application_id))
        _dm_inflight.add(application_id)
    def failure(reason):
        if application_id:
            db().execute("UPDATE applications SET dm_error=? WHERE id=?",(reason,application_id))
        log("Доставка заявки · "+gid+" · "+reason)
        return False
    dev_id=dev()
    try:
        if not dev_id:
            return failure("Не задан корректный BUNKER_DEVELOPER_ID")
        user=host.get_user(int(dev_id)) if hasattr(host,"get_user") else None
        if not user and hasattr(host,"fetch_user"):
            user=await asyncio.wait_for(host.fetch_user(int(dev_id)),6)
        if not user:
            return failure("Пользователь не найден")
        import discord as d
        embed=d.Embed(title="Новая заявка • BUNKER",description=f"**{name}** · `{gid}`",colour=0xCD412B)
        requested=db().execute('SELECT requested_plan FROM applications WHERE id=?',(application_id,)).fetchone()
        embed.add_field(name='Запрошенный тариф',value=requested[0] if requested else 'Basic',inline=False)
        for label,content in [
            ("Заявитель",f"<@{uid}> ({account.get('name','')})"),("Состав",str(count)),
            ("Инвайт",invite),("Контакт",contact),("Описание",desc),
            ("О клане",clan_info),("Комментарий",comment)]:
            embed.add_field(name=label,value=str(content or "—")[:1024],inline=False)
        embed.set_footer(text="Кнопки выдают Basic · Pro активируется вручную · "+str(application_id or gid))
        view=d.ui.View(timeout=None)
        for preset in DM_PRESETS:
            view.add_item(d.ui.Button(label=ACCESS_PRESETS.get(preset,"Отклонить"),
                custom_id=f"bdev:decide:{gid}:{preset}",
                style=d.ButtonStyle.danger if preset=="reject" else d.ButtonStyle.primary))
        sent=await asyncio.wait_for(user.send(embed=embed,view=view,allowed_mentions=d.AllowedMentions.none()),8)
        if application_id and isinstance(getattr(sent,"id",None),int):
            db().execute("UPDATE applications SET dm_message_id=?,dm_error='',dm_next_retry=0 WHERE id=?",(str(sent.id),application_id))
        view.stop()  # Gateway handles custom IDs, including after a restart.
        return True
    except Exception as exc:
        logging.warning("Не удалось отправить заявку в ЛС разработчика · %s",gid,exc_info=True)
        code=getattr(exc,'code',None)
        reason=type(exc).__name__+(f" · Discord {code}" if code else "")
        return failure(reason)
    finally:
        _dm_inflight.discard(application_id)

def installation_url(host,gid):
    from urllib.parse import urlencode
    from bunker_installation import INVITE_PERMISSIONS
    client_id=str(os.getenv("DISCORD_CLIENT_ID", "").strip() or getattr(getattr(host,"user",None),"id", ""))
    if not re.fullmatch(r"[0-9]{15,20}",client_id):
        return ""
    # Guild-specific OAuth link; the Discord user still authorizes installation.
    return "https://discord.com/oauth2/authorize?"+urlencode(dict(client_id=client_id,
        scope="bot applications.commands",permissions=8 if os.getenv('BUNKER_INSTALL_ADMIN')=='1' else INVITE_PERMISSIONS,guild_id=str(gid),disable_guild_select="true"))

async def send_install_link(host,gid):
    check(grant(gid)["status"]=="active","Сначала одобрите заявку.")
    row=db().execute("SELECT * FROM applications WHERE gid=? AND status='active' ORDER BY id DESC LIMIT 1",(gid,)).fetchone()
    check(row,"Нет одобренной заявки.")
    url=row['install_url'] or installation_url(host,gid)
    check(url,"Не задан DISCORD_CLIENT_ID.")
    db().execute("UPDATE applications SET install_url=? WHERE id=?",(url,row['id']))
    try:
        import discord
        user=host.get_user(int(row['applicant_uid'])) or await asyncio.wait_for(host.fetch_user(int(row['applicant_uid'])),6)
        sent=await asyncio.wait_for(user.send(f"BUNKER • Доступ одобрен для сервера {row['name']} ({gid}).\nПодключить бота: {url}",allowed_mentions=discord.AllowedMentions.none()),8)
        db().execute("UPDATE applications SET install_sent=?,install_error='' WHERE id=?",(str(getattr(sent,'id','sent')),row['id']))
        return True
    except Exception as exc:
        error=type(exc).__name__+" "+str(getattr(exc,'code',''))
        db().execute("UPDATE applications SET install_error=? WHERE id=?",(error,row['id']))
        log("Инвайт BUNKER · "+gid+" · "+error)
        return False

def decide(host,data):
    """Shared, version-checked decision for the developer page and Discord DM."""
    gid=field(data,"gid",20)
    check(re.fullmatch(r"[0-9]{15,20}",gid),"Введите числовой ID сервера.")
    item=grant(gid)
    check(data.get("updated")==item.get("updated"),"Заявка изменилась. Обновите страницу.")
    status=data.get("status")
    check(status in ("active","rejected","paused"))
    days=data.get("days",0)
    check(type(days) is int and 0<=days<=3650,"Срок: от 0 до 3650 дней.")
    reason=field(data,"reason",200) or {"paused":"Приостановлен разработчиком","rejected":"Отклонено разработчиком"}.get(status,"")
    now=int(time.time())
    name=item.get("name") or field(data,"name",100) or gid
    expiry=0
    conn=db()
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if status=="active":
            selected=data.get("plan",plan(gid)["name"])
            check(selected!="Trial" or 1<=days<=30,"Trial — от 1 до 30 дней.")
            check(selected!="Lifetime" or days==0,"Lifetime требует 0 дней.")
            if "plan" in data or not pref('plan:'+gid) and item['status'] in ('pending','none','rejected'):
                set_plan(gid,dict(data,plan=selected))
            if days:
                expiry=max(now,item.get("expires",0) or 0)+days*86400
        elif status=="paused":
            expiry=item.get("expires",0) or 0
        if status=="rejected" and item["status"]=="pending":
            # Rejected applications are cleared, not retained as permanent server grants.
            conn.execute("DELETE FROM applications WHERE gid=? AND status IN ('pending','rejected')",(gid,))
            conn.execute("DELETE FROM grants WHERE gid=?",(gid,))
            conn.execute("DELETE FROM prefs WHERE key=?",("plan:"+gid,))
        else:
            conn.execute("INSERT OR REPLACE INTO grants VALUES(?,?,?,?,?,?,?,?)",
                         (gid,name,status,expiry,reason,item.get("applicant",""),item.get("details",""),max(now,item.get("updated",0)+1)))
            conn.execute("UPDATE applications SET status=?,updated=? WHERE gid=? AND status='pending'",(status,now,gid))
            if status=="active" and item["status"]=="pending":
                conn.execute("UPDATE applications SET install_url=? WHERE gid=? AND status='active'",(installation_url(host,gid),gid))
    if int(gid) in host.apps:
        host.apps[int(gid)].access8.blocked=set(plan(gid)["disabled"])
    log("Доступ · "+gid+" · "+status)
    return grant(gid)

def dm_decide(host,uid,gid,preset,message_id=None):
    if not dev() or str(uid)!=dev():
        raise web.HTTPForbidden()
    check(preset in DM_PRESETS,"Неизвестный срок.")
    item=grant(gid)
    check(item["status"]=="pending","Заявка уже обработана.")
    row=db().execute("SELECT dm_message_id FROM applications WHERE gid=? AND status='pending' ORDER BY id DESC LIMIT 1",(gid,)).fetchone()
    if message_id is not None:
        check(row and row["dm_message_id"]==str(message_id),"Эта заявка больше не актуальна.")
    data=dict(gid=gid,status="rejected" if preset=="reject" else "active",
              updated=item["updated"],days=0 if preset=="reject" else int(preset))
    if preset!="reject":
        # A request for Pro is not proof of payment. DM shortcuts approve Basic;
        # the owner explicitly activates Pro in the protected web cabinet.
        data["plan"]="Basic"
    return decide(host,data)

def admin(host,data,sessions,accounts):
    op=data.get("op","list")
    if op=="decide":
        decide(host,data)
    elif op=="plan":
        gid=field(data,"gid",20)
        check(re.fullmatch(r"[0-9]{15,20}",gid),"Введите числовой ID сервера.")
        item=grant(gid)
        check(item.get("updated")==data.get("updated"),"Данные изменились. Обновите страницу.")
        with db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            set_plan(gid,data)
            conn.execute("UPDATE grants SET updated=? WHERE gid=?",(max(int(time.time()),item.get("updated",0)+1),gid))
        if int(gid) in host.apps:
            host.apps[int(gid)].access8.blocked=set(plan(gid)["disabled"])
        log("Тариф · "+gid+" · "+plan(gid)["name"])
    elif op=="unplan":
        check(type(data.get("id")) is int)
        db().execute("DELETE FROM planned WHERE id=?",(data["id"],))
    elif op=="publish":
        import bunker_releases as releases
        from datetime import datetime,timezone,timedelta
        title=field(data,"title",100)
        lines=[line.strip() for line in field(data,"body",804).splitlines() if line.strip()]
        check(title and 1<=len(lines)<=5 and all(len(line)<=160 for line in lines),"Заполните заголовок и до 5 строк по 160 символов.")
        rows=releases.history()
        check(not any(r["title"]==title and r["new"]==lines for r in rows),"Такой выпуск уже опубликован.")
        if data.get("due"):
            when=data["due"]
            check(type(when) is int and time.time()<when<time.time()+31536000,"Выберите будущее время.")
            db().execute("INSERT INTO planned(due,title,body) VALUES(?,?,?)",(when,title,data["body"]))
            return admin(host,{},sessions,accounts)
        item=dict(seq=rows[0]["seq"]+1,title=title,new=lines,changed=[],fixed=[],
                  date=datetime.now(timezone(timedelta(hours=3))).isoformat(timespec="seconds"))
        doc=json.loads(releases.STATE.read_text("utf8"))
        doc["history"]=[item,*rows[:49]]
        tmp=releases.STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc,ensure_ascii=False),encoding="utf8")
        os.replace(tmp,releases.STATE)
        rows[:]=doc["history"]
        log("Опубликован выпуск · "+title)
    # Дублируем обновление в Discord канал "обновления" на всех активных серверах
    if op=="publish":
        import asyncio
        import bunker_releases as releases_mod
        async def deliver_to_all():
            for g in host.guilds:
                try:
                    if g.id in host.apps:
                        await releases_mod.publish(host.apps[g.id], g)
                except Exception as e:
                    log(f"Ошибка доставки обновления на сервер {g.id}: {e}")
        try:
            asyncio.create_task(deliver_to_all())
        except Exception:
            pass
    elif op=="notice":
        notice=field(data,"notice",400)
        db().execute("INSERT OR REPLACE INTO prefs VALUES('notice',?)",(notice,))
        log("Обновлено объявление на сайте")
    elif op=="maintenance":
        check(type(data.get("enabled")) is bool)
        db().execute("INSERT OR REPLACE INTO prefs VALUES('maintenance',?)",("1" if data["enabled"] else "",))
        log("Обслуживание · "+("включено" if data["enabled"] else "завершено"))
    elif op=="home_content":
        values={k:field(data,k,120 if k=='headline' else 500) for k in HOME_DEFAULTS}
        check(all(values.values()),"Заполните все поля главной страницы.")
        db().execute("INSERT OR REPLACE INTO prefs VALUES('home_content',?)",(json.dumps(values,ensure_ascii=False),))
        log("Обновлены тексты главной страницы")
    elif op=="plan_template":
        name=field(data,'plan',20)
        check(name in ('Basic','Pro'),"Неизвестный тариф.")
        values=data.get('disabled')
        check(isinstance(values,list) and all(isinstance(v,str) and v in PLAN_MODULES for v in values),"Недопустимый модуль.")
        db().execute("INSERT OR REPLACE INTO prefs VALUES(?,?)",('tier_template:'+name,json.dumps(sorted(set(values)))))
        log("Изменён шаблон тарифа · "+name)
    elif op=="revoke":
        uid=field(data,"uid",20)
        db().execute("DELETE FROM browsers WHERE uid=?",(uid,))
        for key,row in list(sessions.items()):
            if str(row[2])==uid:
                sessions.pop(key,None)
                accounts.pop(key,None)
        log("Завершены сеансы · "+uid)
    elif op not in ("decide","unplan","plan"):
        check(op=="list")
    records={}
    for row in db().execute("SELECT gid FROM grants ORDER BY updated DESC"):
        item=grant(row[0])
        records[row[0]]=item
    for g in host.guilds:
        records.setdefault(str(g.id),dict(gid=str(g.id),name=g.name,status="none",expires=0))
    for item in records.values():
        item["plan"]=plan(item["gid"])
        item["delivered"]=getattr(host.apps.get(int(item["gid"])),"s",{}).get("release_cursor")
        row=db().execute("SELECT id,dm_message_id,dm_attempts,dm_error,dm_next_retry,requested_plan FROM applications WHERE gid=? AND status='pending' ORDER BY id DESC LIMIT 1",(item['gid'],)).fetchone()
        if row:
            item['dm_delivery']=dict(row)
        if item['status']=='active':
            install=db().execute("SELECT install_url,install_sent,install_error FROM applications WHERE gid=? AND status='active' ORDER BY id DESC LIMIT 1",(item['gid'],)).fetchone()
            if install:
                item['install']=dict(install)
                item['install']['install_url']=install['install_url'] or installation_url(host,item['gid'])
    counts={status:sum(r["status"]==status for r in records.values()) for status in ("active","pending","expired","paused","rejected")}
    counts.update(total=len(records),members=sum(clan_member_count(g) for g in host.guilds),
                  clans=db().execute("SELECT count(*) FROM clan_profiles WHERE is_public=1").fetchone()[0])
    modules={}
    for app in host.apps.values():
        ac=getattr(app,"access8",None)
        for key,label in getattr(ac,"modules",{}).items():
            row=modules.setdefault(key,dict(label=label,enabled=0,blocked=0))
            row["enabled"]+=int(ac.enabled(app.s,key))
            row["blocked"]+=int(key in getattr(ac,"blocked",set()))
    counts["modules"]=modules
    return dict(planned=[dict(r) for r in db().execute("SELECT * FROM planned ORDER BY due")],metrics=bunker_guard.metrics(),weekly=db().execute("SELECT coalesce(sum(commands),0) FROM usage WHERE day>=date('now','-6 days')").fetchone()[0],
        web_metrics=web_stats(),counts=counts,home_content=home_content(),plan_templates=plan_templates(),
        records=list(records.values()),notice=pref("notice"),maintenance=bool(pref("maintenance")),
        audit=[list(row) for row in db().execute("SELECT * FROM audit ORDER BY rowid DESC LIMIT 20")],
        browsers=[list(row) for row in db().execute("SELECT uid,count(*) FROM browsers WHERE expiry>? GROUP BY uid",(time.time(),))],
        servers=len(host.guilds),loaded=len(host.apps))

def plan(gid):
    raw=pref('plan:'+str(gid))
    if raw:
        stored=json.loads(raw)
        # Preserve existing entitlements, including old custom module overrides.
        stored['name']='Basic' if stored.get('name')=='Basic' else 'Pro'
        until=stored.get('pro_until',0)
        if stored['name']=='Pro' and until and until<=time.time():
            return dict(name='Basic',disabled=plan_templates()['Basic'],pro_until=until,pro_expired=True)
        return stored
    if grant(gid)['status'] in ('active','expired','paused'):
        return dict(name='Pro',disabled=[])
    return dict(name='Basic',disabled=plan_templates()['Basic'])

PLAN_MODULES=("music","core","cups","events","tickets","guests","voice","welcome","heal9","automation")

def plan_templates():
    defaults={'Basic':['music','core','cups','automation'],'Pro':[]}
    for name in defaults:
        # New template namespace avoids inheriting old four-tier defaults.
        raw=pref('tier_template:'+name)
        if raw:
            try: defaults[name]=[v for v in json.loads(raw) if v in PLAN_MODULES]
            except (TypeError,ValueError): pass
    return defaults

def set_plan(gid,data):
    name=data.get("plan","Basic")
    check(name in ("Trial","Basic","Pro","Ultimate","Lifetime","Custom"))
    name='Basic' if name=='Basic' else 'Pro'
    extra=data.get("disabled",[])
    # Explicit module overrides are per-server; otherwise use the current tariff template.
    # A template edit does not silently change existing server grants.
    check(type(data.get('override',False)) is bool)
    disabled=[] if data.get('override') else plan_templates().get(name,[])
    check(isinstance(extra,list) and all(v in PLAN_MODULES for v in extra))
    disabled=list(dict.fromkeys(disabled+extra))
    check(isinstance(disabled,list) and all(v in PLAN_MODULES for v in disabled))
    result=dict(name=name,disabled=disabled)
    if name=='Pro':
        previous=plan(gid)
        until=previous.get('pro_until',0) if previous['name']=='Pro' else 0
        days=data.get('pro_days')
        if days is not None:
            check(type(days) is int and 0<=days<=3650,'Срок Pro: от 0 до 3650 дней.')
            until=max(int(time.time()),until)+days*86400 if days else 0
        result['pro_until']=until
    db().execute("INSERT OR REPLACE INTO prefs VALUES(?,?)",("plan:"+gid,json.dumps(result)))

async def inbox(host,uid,data,domain):
    admin_user=str(uid)==dev()
    target=str(uid)
    if admin_user and data.get("target"):
        target=field(data,"target",20)
        check(target.isdecimal())
    if data.get("body"):
        body=field(data,"body",900)
        check(body)
        now=int(time.time())
        last=db().execute("SELECT max(ts) FROM letters WHERE sender=?",(str(uid),)).fetchone()[0]
        check(not last or now-last>=10,"Подождите 10 секунд.")
        if admin_user and target!=str(uid):
            check(db().execute("SELECT 1 FROM letters WHERE uid=?",(target,)).fetchone(),"Обращение не найдено.")
        db().execute("INSERT INTO letters VALUES(?,?,?,?)",(target,str(uid),now,body))
        receiver=target if admin_user else dev()
        if receiver and receiver!=str(uid):
            try:
                import discord
                user=host.get_user(int(receiver)) or await asyncio.wait_for(host.fetch_user(int(receiver)),5)
                await asyncio.wait_for(user.send("BUNKER • Новое сообщение поддержки https://"+domain+"/inbox",allowed_mentions=discord.AllowedMentions.none()),6)
            except Exception:
                log("Поддержка · не удалось уведомить "+receiver)
    threads=[str(r[0]) for r in db().execute("SELECT uid FROM letters GROUP BY uid ORDER BY max(ts) DESC LIMIT 200")] if admin_user else []
    messages=[dict(row) for row in db().execute("SELECT * FROM letters WHERE uid=? ORDER BY rowid DESC LIMIT 80",(target,))]
    alerts=[]
    for g in host.guilds:
        if g.id not in host.apps or not g.get_member(uid):
            continue
        s=host.apps[g.id].s
        if g.owner_id==uid:
            n=sum(z.get("type")=="apply" and not z["closed"] for z in s.get("cases",{}).values())
            if n:
                alerts.append(f"{g.name} · Открытых заявок — {n}")
            end=grant(g.id)["expires"]
            if end:
                alerts.append(g.name+" · Доступ до "+time.strftime("%d.%m.%Y",time.gmtime(end)))
        for e in s.get("events",{}).values():
            if not e["closed"] and str(uid) in e["invited"]:
                alerts.append(g.name+" · "+e["type"]+" · "+time.strftime("%d.%m %H:%M МСК",time.gmtime(e["start"]+10800)))
    for row in db().execute("SELECT name,status FROM grants WHERE applicant=?",(str(uid),)):
        alerts.append(row[0]+" · "+{"active":"Доступ выдан","paused":"Пауза","pending":"На рассмотрении","rejected":"Отклонено"}.get(row[1],"Обновлено"))
    import bunker_releases
    alerts+=[r["title"] for r in bunker_releases.history()[:3]]
    return dict(threads=threads,target=target,messages=messages[::-1],alerts=alerts[:50],developer=admin_user)

def due(host):
    now=time.time()
    for row in db().execute("SELECT * FROM planned WHERE due<=? ORDER BY due LIMIT 5",(now,)).fetchall():
        try:
            admin(host,dict(op="publish",title=row["title"],body=row["body"]),{}, {})
        except web.HTTPBadRequest:
            log("Отложенный выпуск уже существует")
        db().execute("DELETE FROM planned WHERE id=?",(row["id"],))

# === Клановые профили для топа ===

def clan_profile_get(gid):
    row=db().execute("SELECT * FROM clan_profiles WHERE gid=?",(str(gid),)).fetchone()
    if not row:
        return None
    return clan_row(row)

def recruitment_open(gid):
    row=db().execute("SELECT recruiting FROM clan_profiles WHERE gid=?",(str(gid),)).fetchone()
    return bool(row[0]) if row else True

def set_recruitment(gid,name,enabled,settings=None):
    # One source of truth for public catalogue and all Discord entry points.
    check(type(enabled) is bool,"Укажите статус набора.")
    now=int(time.time())
    db().execute("""INSERT INTO clan_profiles(gid,name,is_public,recruiting,created,updated)
        VALUES(?,?,0,?,?,?) ON CONFLICT(gid) DO UPDATE SET name=excluded.name,recruiting=excluded.recruiting,updated=excluded.updated""",
        (str(gid),name,int(enabled),now,now))
    if settings:
        db().execute("""UPDATE clan_profiles SET tag=?,min_age=?,min_hours=?,panel_note=? WHERE gid=?""",
            (settings.get('tag',''),settings.get('age'),settings.get('hours'),settings.get('note',''),str(gid)))

def clan_row(row):
    profile=dict(row)
    try:
        profile["roster_summary"]=json.loads(profile.get("roster_summary") or "{}")
    except (ValueError,TypeError):
        profile["roster_summary"]={}
    profile["voice_online"]=profile.get("avg_online",0)
    return profile

def public_clan(profile):
    # Internal owner ID is not a public directory field.
    return {k:v for k,v in profile.items() if k!="contact_name"}

def clan_available(host,gid):
    if not allowed(gid):
        return False
    if host is None:
        return True
    guild=host.get_guild(int(gid)) if hasattr(host,"get_guild") else next(
        (g for g in getattr(host,"guilds",()) if str(g.id)==str(gid)),None)
    return bool(guild and not getattr(guild,"unavailable",False))

def clan_voice_online(guild):
    return sum(
        bool(getattr(getattr(member,"voice",None),"channel",None))
        for member in getattr(guild,"members",())
        if not getattr(member,"bot",False)
    )

def clan_member_count(guild):
    count=getattr(guild,"member_count",None)
    return int(count if count is not None else sum(not getattr(m,"bot",False) for m in getattr(guild,"members",())))

ROSTER_ROLES=(("Лидер",("Лидер",)),("Офицеры",("Офицер","Офицеры","Заместитель","Командир","Куратор","Модератор")),
              ("Рейд-лидеры",("Рейд-лидер","Рейд-лидеры","Рейд лидер")),
              ("Основа",("Основа","Мейн")),("Рекруты",("Рекрут","Рекруты","Трайал")))
_voice_samples={}

def clan_telemetry(host,guild):
    members=[m for m in getattr(guild,"members",()) if not getattr(m,"bot",False)]
    app=getattr(host,"apps",{}).get(guild.id)
    settings=getattr(app,"s",{})
    roles=settings.get("roles",{})
    roster={label:0 for label,_ in ROSTER_ROLES}
    roster["Без роли"]=0
    for member in members:
        ids={str(getattr(r,"id","")) for r in getattr(member,"roles",())}
        names={str(getattr(r,"name","")).casefold() for r in getattr(member,"roles",())}
        bucket="Без роли"
        for label,aliases in ROSTER_ROLES:
            if (label=="Лидер" and getattr(member,"id",None)==getattr(guild,"owner_id",None)) or any(
                any(str(rid) in ids for rid in bunker_roles.ids(settings,alias)) or alias.casefold() in names for alias in aliases):
                bucket=label
                break
        roster[bucket]+=1
    presence=bool(getattr(getattr(host,"intents",None),"presences",False))
    online=sum(str(getattr(m,"status","offline")) in ("online","idle","dnd") for m in members) if presence else None
    return len(members),clan_voice_online(guild),online,roster

def clan_profile_save(gid,uid,data,host=None):
    """Сохранить профиль клана и включить его в топ по выбору владельца."""
    gid=str(gid)
    existing=clan_profile_get(gid)
    guild=host.get_guild(int(gid)) if host and hasattr(host,"get_guild") else None
    app=getattr(host,"apps",{}).get(int(gid)) if host else None
    configured=getattr(app,"s",{}).get("clan",{})
    name=field(data,"name",100) or configured.get("name") or (getattr(guild,"name","") if guild else (existing or {}).get("name",gid))
    tag=field(data,"tag",20)
    description=field(data,"description",900)
    invite=field(data,"invite",200)
    contact=field(data,"contact",100)
    specialization=field(data,"specialization",100)
    if guild:
        member_count=clan_member_count(guild)
        avg_online=clan_voice_online(guild)
    else:
        member_count=data.get("member_count",(existing or {}).get("member_count",0))
        avg_online=data.get("avg_online",(existing or {}).get("avg_online",0))
        check(type(member_count) is int and 0<=member_count<=100000000)
        check(type(avg_online) is int and 0<=avg_online<=100000000)
    wipe_schedule=field(data,"wipe_schedule",100)
    requirements=field(data,"requirements",500)
    social_links=field(data,"social_links",300)
    public_value=data.get("is_public",bool(existing['is_public']) if existing else True)
    check(type(public_value) is bool or (type(public_value) is int and public_value in (0,1)),"Укажите, показывать ли клан в топе.")
    is_public=1 if bool(public_value) else 0
    recruiting=data.get("recruiting",(existing or {}).get("recruiting",1))
    check(type(recruiting) in (bool,int) and recruiting in (0,1),"Укажите статус набора.")
    if invite:
        check(validate_discord_invite(invite),"Укажите корректный Discord-инвайт.")
        if not invite.lower().startswith(("http://","https://")):
            invite="https://"+invite
    logo_url=field(data,"logo_url",300)
    banner_url=field(data,"banner_url",300)
    region=field(data,"region",40) if 'region' in data else (existing or {}).get('region','')
    server_type=field(data,"server_type",40) if 'server_type' in data else (existing or {}).get('server_type','')
    achievements=field(data,"achievements",500) if 'achievements' in data else (existing or {}).get('achievements','')
    check(region in ('','EU','RU/CIS','NA','SA','ASIA','OCE','OTHER'),"Выберите регион.")
    check(server_type in ('','Vanilla','x2','x3','x5+','Modded','Other'),"Выберите тип сервера.")
    for url in (logo_url,banner_url):
        check(not url or bool(re.fullmatch(r'https://cdn\.discordapp\.com/[^\s]+',url)),"Для изображений используйте HTTPS-ссылку CDN Discord.")
    now=int(time.time())
    if existing:
        db().execute("""UPDATE clan_profiles SET name=?,tag=?,description=?,invite_link=?,contact_discord=?,
            contact_name=?,specialization=?,member_count=?,avg_online=?,wipe_schedule=?,requirements=?,
            social_links=?,logo_url=?,banner_url=?,is_public=?,recruiting=?,updated=? WHERE gid=?""",
            (name,tag,description,invite,contact,uid,specialization,member_count,avg_online,wipe_schedule,
             requirements,social_links,logo_url,banner_url,is_public,int(recruiting),now,gid))
    else:
        db().execute("""INSERT INTO clan_profiles(gid,name,tag,description,invite_link,contact_discord,
            contact_name,specialization,member_count,avg_online,wipe_schedule,requirements,social_links,
            logo_url,banner_url,is_public,created,updated,recruiting)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (gid,name,tag,description,invite,contact,uid,specialization,member_count,avg_online,
             wipe_schedule,requirements,social_links,logo_url,banner_url,is_public,now,now,int(recruiting)))
    db().execute("UPDATE clan_profiles SET region=?,server_type=?,achievements=? WHERE gid=?",(region,server_type,achievements,gid))
    if app and hasattr(app,"db"):
        old_clan=app.s.get("clan",{}).copy()
        from bunker_config import clan_settings
        defaults=clan_settings(app.s,guild) if guild else old_clan
        app.s["clan"]={**defaults,**old_clan,"name":name[:60],"tag":tag[:12] or old_clan.get("tag","RUST")}
        app.s["rev8"]=app.s.get("rev8",0)+1
        if hasattr(app,"db"):
            app.db.save()
    if guild:
        synced=clan_sync_profile(host,gid,sample=False)
        member_count,avg_online=synced["member_count"],synced["avg_online"]
    log("Клан-профиль · "+gid)
    return {"ok":True,"member_count":member_count,"avg_online":avg_online,"is_public":bool(is_public),
            "rev":app.s.get("rev8",0) if app and hasattr(app,"db") else None}

def clan_sync_profile(host,gid,sample=True):
    """Обновить состав и голосовой онлайн из Discord для уже сохранённого профиля."""
    guild=host.get_guild(int(gid)) if host and hasattr(host,"get_guild") else None
    profile=clan_profile_get(gid)
    if not guild or not profile or getattr(guild,"unavailable",False):
        return profile
    members,voice,online,roster=clan_telemetry(host,guild)
    hours=float(profile["voice_hours"])
    if not profile["telemetry_at"]:
        # Seed from the existing bot's recorded voice time, without modifying its DB.
        app=getattr(host,"apps",{}).get(guild.id)
        users=getattr(app,"s",{}).get("users",{})
        hours=max(hours,sum(max(0,users.get(str(m.id),{}).get("sec",0))
                            for m in getattr(guild,"members",()) if not getattr(m,"bot",False))/3600)
    now=time.monotonic()
    if sample:
        previous=_voice_samples.get(str(gid))
        # No credit for downtime, disconnects, or a stale sample.
        if previous and 0<=now-previous[0]<=45:
            hours+=previous[1]*(now-previous[0])/3600
        _voice_samples[str(gid)]=(now,voice)
    app=getattr(host,"apps",{}).get(guild.id)
    config=getattr(app,"s",{}).get("clan",{})
    db().execute("""UPDATE clan_profiles SET member_count=?,avg_online=?,online_count=?,
        voice_hours=?,roster_summary=?,telemetry_at=?,
        min_age=coalesce(?,min_age),min_hours=coalesce(?,min_hours),panel_note=coalesce(?,panel_note),
        name=coalesce(?,name),tag=coalesce(?,tag),contact_name=? WHERE gid=?""",
        (members,voice,online,hours,json.dumps(roster,ensure_ascii=False),int(time.time()),
         config.get('age'),config.get('hours'),config.get('note'),config.get('name'),config.get('tag'),
         str(getattr(guild,'owner_id',profile.get('contact_name') or '')),str(gid)))
    return clan_profile_get(gid)

def clan_top(limit=50,host=None,search="",recruiting=False,sort="voice",offset=0):
    return clan_top_active(host,limit,search,recruiting,sort,offset)

async def clan_apply(host,clan_gid,applicant_uid,applicant_name,message):
    """Подача заявки в клан — создаёт запись и тикет на Discord-сервере клана."""
    check(isinstance(clan_gid,str) and re.fullmatch(r"[0-9]{15,20}",clan_gid),"Неверный ID клана.")
    check(isinstance(message,str) and message.strip() and len(message)<=500,"Сообщение заявки до 500 символов.")
    profile=clan_profile_get(clan_gid)
    check(profile and profile.get("is_public"),"Клан не принимает заявки через топ.")
    check(profile.get("recruiting"),"Набор в клан закрыт.")
    check(clan_available(host,clan_gid),"Клан временно недоступен.")
    from bunker_installation import active
    installed=getattr(host,'apps',{}).get(int(clan_gid))
    check(not installed or active(installed.s,'clan'),'Модуль набора в этом клане не подключён.')
    check(not db().execute("SELECT 1 FROM clan_applications WHERE clan_gid=? AND applicant_uid=? AND status='pending'",
        (clan_gid,str(applicant_uid))).fetchone(),"У вас уже есть ожидающая заявка в этот клан.")
    now=int(time.time())
    cur=db().execute("INSERT INTO clan_applications(clan_gid,applicant_uid,applicant_name,message,status,created,updated) VALUES(?,?,?,?,?,?,?)",(str(clan_gid),str(applicant_uid),str(applicant_name),str(message),'pending',now,now))
    app_id=cur.lastrowid
    log("Заявка в клан · "+str(app_id)+" к "+str(clan_gid))
    # Создаём тикет на целевом сервере Discord
    try:
        gid=int(clan_gid)
        app=host.apps.get(gid)
        if app and hasattr(app,'bot'):
            g=app.bot.get_guild(gid)
            if g:
                # Находим канал тикетов или создаём категорию
                import discord as d
                cat=None
                for c in g.categories:
                    if c.name.lower() in ("тикеты","заявки","поддержка","клан"):
                        cat=c
                        break
                if not cat:
                    cat=await g.create_category("🎫 Тикеты клана")
                # Each application has a separate staff-only channel.
                overwrites={g.default_role:d.PermissionOverwrite(view_channel=False),
                            g.me:d.PermissionOverwrite(view_channel=True,send_messages=True)}
                if g.owner:
                    overwrites[g.owner]=d.PermissionOverwrite(view_channel=True,send_messages=True)
                for key in ("Лидер","Офицер","Рейд-лидер"):
                    role=g.get_role(app.s.get("roles",{}).get(key,0))
                    if role and role!=g.default_role:
                        overwrites[role]=d.PermissionOverwrite(view_channel=True,send_messages=True)
                chan=await g.create_text_channel(
                    "заявка-клан-"+str(app_id),category=cat,overwrites=overwrites,
                    topic="Заявка в клан от "+applicant_name,reason="Новая заявка в клан")
                db().execute("UPDATE clan_applications SET ticket_channel_id=? WHERE id=?",(str(chan.id),app_id))
                embed=d.Embed(
                    title="📥 Заявка в клан",
                    description=f"От: <@{applicant_uid}> ({applicant_name})\nСообщение: {message}",
                    colour=0xff773f
                )
                embed.add_field(name="ID заявки",value=str(app_id),inline=True)
                embed.add_field(name="Статус",value="Ожидает рассмотрения",inline=True)
                await chan.send(embed=embed,allowed_mentions=d.AllowedMentions.none())
    except Exception:
        log("Не удалось создать тикет заявки в клан на Discord · "+str(app_id))
    return {"ok":True,"id":app_id}

def clan_applications_list(clan_gid,uid,host=None):
    check(isinstance(clan_gid,str) and re.fullmatch(r"[0-9]{15,20}",clan_gid),"Неверный ID клана.")
    is_dev=(str(uid)==dev())
    guild=host.get_guild(int(clan_gid)) if host else None
    is_owner=bool(guild and bunker_roles.manages(host,guild,int(uid)) and allowed(guild.id))
    if is_dev or is_owner:
        rows=db().execute("SELECT * FROM clan_applications WHERE clan_gid=? ORDER BY created DESC",(str(clan_gid),)).fetchall()
    else:
        rows=db().execute("SELECT * FROM clan_applications WHERE clan_gid=? AND applicant_uid=? ORDER BY created DESC",
            (str(clan_gid),str(uid))).fetchall()
    return [dict(r) if is_dev or is_owner else {k:r[k] for k in ('id','clan_gid','message','status','created','updated','reason')} for r in rows]

def clan_application_decide(app_id,uid,status,reason=""):
    """Одобрить или отклонить заявку в клан. Только владелец клана или разработчик."""
    check(status in ("approved","rejected"),"Неверный статус.")
    row=db().execute("SELECT * FROM clan_applications WHERE id=?",(app_id,)).fetchone()
    check(row,"Заявка не найдена.")
    check(row["status"]=="pending","Заявка уже обработана.")
    # Проверка прав: владелец клана или разработчик
    profile=clan_profile_get(row["clan_gid"])
    is_owner = profile and profile["contact_name"]==str(uid)
    is_dev=(str(uid)==dev())
    check(is_owner or is_dev,"Нет прав на обработку этой заявки.")
    now=int(time.time())
    db().execute("UPDATE clan_applications SET status=?,updated=?,reason=? WHERE id=?",
        (status,now,reason,app_id))
    log("Заявка в клан · "+str(app_id)+" · "+status)
    return {"ok":True,"status":status}

# === Профили подключённых серверов и opt-in в топ ===

def clan_auto_add(host,gid,name,member_count=0):
    """Создать скрытый профиль подключённого сервера для последующего opt-in."""
    gid=str(gid)
    guild=host.get_guild(int(gid)) if host and hasattr(host,"get_guild") else None
    member_count=clan_member_count(guild) if guild else int(member_count or 0)
    avg_online=clan_voice_online(guild) if guild else 0
    existing=clan_profile_get(gid)
    if existing:
        clan_sync_profile(host,gid,sample=False)
        return clan_profile_get(gid)
    now=int(time.time())
    app=getattr(host,"apps",{}).get(int(gid)) if host else None
    settings=getattr(app,"s",{}).get("clan",{})
    name=settings.get("name") or name
    db().execute("""INSERT INTO clan_profiles(gid,name,tag,description,invite_link,contact_discord,
        contact_name,specialization,member_count,avg_online,wipe_schedule,requirements,social_links,
        logo_url,banner_url,is_public,created,updated)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (gid,name,settings.get('tag',''), '', '', '',str(getattr(guild,'owner_id','')), '', member_count,avg_online,'','','','','',0,now,now))
    log("Скрытый профиль подключённого клана · "+gid)
    return dict(gid=gid,name=name,member_count=member_count,avg_online=avg_online,is_public=0)

def clan_top_active(host=None,limit=50,search="",recruiting=False,sort="voice",offset=0,filters=None):
    """Public persisted directory, independent of temporary Discord cache outages."""
    if isinstance(host,(int,str)) and not hasattr(host,"guilds"):
        host,limit=None,host
    try:
        limit=max(1,min(100,int(limit)))
    except (TypeError,ValueError):
        limit=50
    try:
        offset=max(0,int(offset))
    except (TypeError,ValueError):
        raise web.HTTPBadRequest(text="Неверная страница каталога.")
    check(isinstance(search,str) and len(search)<=100,"Поиск: до 100 символов.")
    check(type(recruiting) is bool,"Неверный фильтр набора.")
    order={"voice":"voice_hours DESC","online":"coalesce(online_count,-1) DESC,avg_online DESC",
           "members":"member_count DESC","name":"name COLLATE NOCASE ASC","recent":"updated DESC"}
    check(isinstance(sort,str) and sort in order,"Неверная сортировка.")
    filters=filters or {}
    check(isinstance(filters,dict),"Неверные фильтры.")
    where=["is_public=1"]
    args=[]
    if recruiting: where.append("recruiting=1")
    for key in ('region','server_type'):
        val=filters.get(key,'')
        check(isinstance(val,str) and len(val)<=40,"Неверный фильтр.")
        if val: where.append(key+'=?');args.append(val)
    for key,column,operator,maxval in [('age','min_age','<=',120),('hours','min_hours','<=',1000000),('online','avg_online','>=',1000000)]:
        val=filters.get(key)
        if val is not None and val!='':
            try: val=int(val)
            except (ValueError,TypeError): raise web.HTTPBadRequest(text='Неверный числовой фильтр.')
            check(0<=val<=maxval,"Неверный числовой фильтр.")
            where.append(column+operator+'?');args.append(val)
    favorites=filters.get('favorites')
    if favorites is not None:
        check(isinstance(favorites,list) and len(favorites)<=100 and all(isinstance(v,str) and re.fullmatch(r'[0-9]{15,20}',v) for v in favorites),"Неверный список избранного.")
        if not favorites: return []
        where.append('gid IN ('+','.join('?' for _ in favorites)+')');args.extend(favorites)
    rows=db().execute("SELECT * FROM clan_profiles WHERE "+" AND ".join(where)+" ORDER BY "+order[sort]+",gid",args)
    result=[]
    skipped=0
    needle=search.strip().strip("[]").casefold()
    for row in rows:
        item=clan_row(row)
        if needle not in ((item["name"] or "")+" "+(item["tag"] or "")).casefold():
            continue
        if skipped<offset:
            skipped+=1
            continue
        item["available"]=clan_available(host,item["gid"])
        result.append(public_clan(item))
        if len(result)>=limit:
            break
    return result

def clan_top_all(limit=50,host=None):
    """Топ всех кланов (включая непубличные для разработчика)."""
    try:
        limit=max(1,min(100,int(limit)))
    except (TypeError,ValueError):
        limit=50
    rows=db().execute("""SELECT * FROM clan_profiles
        ORDER BY member_count DESC,avg_online DESC,updated DESC LIMIT ?""",(limit,)).fetchall()
    result=[clan_row(r) for r in rows]
    if host:
        present={r['gid'] for r in result}
        for g in host.guilds:
            if str(g.id) not in present and len(result)<limit:
                result.append(dict(gid=str(g.id),name=g.name,tag='',is_public=0,recruiting=recruitment_open(g.id),
                    member_count=clan_member_count(g),avg_online=clan_voice_online(g)))
        for row in result:
            row['access_status']=grant(row['gid'])['status']
    return result

def clan_set_online(gid,avg_online):
    """Совместимость со старым API ручного обновления онлайн-метрики."""
    gid=str(gid)
    check(type(avg_online) is int and 0<=avg_online<=100000000)
    db().execute("UPDATE clan_profiles SET avg_online=?,updated=? WHERE gid=?",
        (avg_online,int(time.time()),gid))

# === Тикеты заявок в кланы — уникальные каналы на целевых серверах ===

def clan_ticket_info(app_id):
    """Получить информацию о тикете заявки в клан."""
    row=db().execute("SELECT * FROM clan_applications WHERE id=?",(app_id,)).fetchone()
    return dict(row) if row else None

def clan_ticket_decide(app_id,uid,status,reason="",host=None):
    """Одобрить/отклонить заявку в клан. Только владелец клана или разработчик."""
    check(type(app_id) is int and app_id>0 and status in ("approved","rejected"),"Неверное решение.")
    check(isinstance(reason,str) and len(reason)<=300,"Причина: до 300 символов.")
    row=db().execute("SELECT * FROM clan_applications WHERE id=?",(app_id,)).fetchone()
    check(row,"Заявка не найдена.")
    check(row["status"]=="pending","Заявка уже обработана.")
    profile=clan_profile_get(row["clan_gid"])
    guild=host.get_guild(int(row['clan_gid'])) if host else None
    is_owner = bool(guild and bunker_roles.manages(host,guild,int(uid)) and allowed(guild.id)) if host else profile and profile["contact_name"]==str(uid)
    is_dev=(str(uid)==dev())
    check(is_owner or is_dev,"Нет прав на обработку этой заявки.")
    now=int(time.time())
    db().execute("UPDATE clan_applications SET status=?,updated=?,reason=? WHERE id=?",
        (status,now,reason,app_id))
    log("Заявка в клан · "+str(app_id)+" · "+status)
    return {"ok":True,"status":status,"clan_gid":row["clan_gid"],"applicant_uid":row["applicant_uid"]}
