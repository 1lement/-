"""Private, per-guild Rust code book."""
import os, re, secrets, time, json
import discord as d
from cryptography.fernet import Fernet, InvalidToken
from ..core import window, access, health

LIMIT = 25


def master():
    try:
        return Fernet(os.environ["BUNKER_KEY"].encode())
    except (KeyError, ValueError, TypeError):
        raise ValueError("Ключ сейфа отсутствует или неверен. Восстановите BUNKER_KEY на хостинге и перезапустите бота.") from None


def seal(gid, rows):
    return master().encrypt(json.dumps(["codes", gid, rows]).encode()).decode()


def load(s, gid):
    if s.get("guild") != gid:
        raise ValueError("Сервер не привязан. Выполните /diag и проверьте /repair.")
    token = s.get("safe_box")
    if token is None:
        return {}
    try:
        tag, owner, rows = json.loads(master().decrypt(token.encode()))
        if tag != "codes" or owner != gid or not isinstance(rows, dict):
            raise InvalidToken()
        return rows
    except (InvalidToken, json.JSONDecodeError):
        raise ValueError("Сейф не удалось открыть. Восстановите исходный BUNKER_KEY и базу этого сервера.") from None


def legacy(s, gid):
    return "" if "safe_box" in s else os.getenv(f"CLAN_CODES_{gid}", "").strip()


def status(s, gid):
    try:
        count = len(load(s, gid))
        if legacy(s, gid):
            return "старые коды доступны • перенос через /codes"
        master()
        return f"записей {count} • /codes"
    except ValueError as exc:
        return str(exc)


def roles(s):
    return sorted(access.all_ids(s,("Основа","Рейд-лидер","Офицер",access.TECH,"Заместитель",
                  "Куратор","Модератор","Командир")) | set(s.get("external_roles", [])))


def allowed(s, user):
    if access.privileged(s,user):
        return True
    if access.level(s,user) < 1 or access.trial(s,user):
        return False
    return bool(set(s.get("safe_roles", roles(s))) & {r.id for r in user.roles})


def commit(b, **changes):
    old = b.s.copy()
    b.s.update(changes)
    try:
        b.db.save()
    except Exception:
        b.s.clear()
        b.s.update(old)
        raise


def entry(name, code):
    name = " ".join(name.split())
    if not 1 <= len(name) <= 38 or any(c in name for c in "`@<>"):
        raise ValueError("Недопустимое название. Введите до 38 символов без упоминаний и кавычек Markdown.")
    if not re.fullmatch("[0-9]{4}", code):
        raise ValueError("Код RUST должен содержать четыре цифры. Например, 0123.")
    return name, code


def parse(text):
    rows = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        m = re.fullmatch(r"(.+?)\s*[:=—–-]\s*([0-9]{4})", line.strip())
        if not m or len(rows) >= LIMIT:
            raise ValueError("Проверьте CLAN_CODES на хостинге. До 25 строк в формате «Название — 0123».")
        name, code = entry(*m.groups())
        if name.casefold() in {v[0].casefold() for v in rows.values()}:
            raise ValueError("Названия повторяются. Укажите уникальные названия на хостинге.")
        rows[secrets.token_hex(5)] = [name, code]
    return rows


def modal(action, rev, ident, current):
    form = d.ui.Modal(title="Коды • БУНКЕР", custom_id=f"b8form:vault9.{action}.{rev}.{ident}")
    form.add_item(d.ui.TextInput(label="Название объекта", max_length=38,
                                default=current[0] if current else None))
    form.add_item(d.ui.TextInput(label="4 цифры или пусто для генерации", required=False,
                                max_length=4, placeholder="Пустое поле создаст новый код"))
    return form


async def route(b, i, args, x, confirmed):
    g, s, u = i.guild, b.s, i.user
    op = args[0] if args else "get"
    if op=="hide":
        return await window.respond(i, "Коды скрыты.", ephemeral=True)
    leader = access.privileged(s,u)
    if op != "get" and not leader:
        raise ValueError("Управление сейфом доступно Лидеру и владельцу сервера. Для просмотра нажмите «Получить коды».")
    if not allowed(s,u):
        raise ValueError("Ваша роль не включена в доступ к сейфу. Обратитесь к Лидеру клана.")
    rev = str(s.get("safe_rev",0))
    if len(args)>1 and args[1]!=rev:
        raise ValueError("Настройки изменились. Откройте /codes заново.")
    ident = args[2] if len(args)>2 else "-"
    if op in ("add","edit") and x is None:
        rows = load(s,g.id)
        b.check(op=="add" or ident in rows,"Запись удалена. Откройте /codes.")
        return await i.response.send_modal(modal(op,rev,ident,rows.get(ident)))
    await window.defer(i)
    access.authorize(s,i,"vault9",args)
    b.check(not b.busy and str(s.get("safe_rev",0)) == rev and s.get("guild")==g.id,
            "Сейф изменился. Откройте его заново.")
    b.check(allowed(s,u) and (op=="get" or access.privileged(s,u)),
            "Права изменились. Проверьте роль у Лидера.")
    rows = load(s,g.id)
    previous = legacy(s,g.id)

    async def show(text, view=None):
        try:
            return await window.follow(i, text, view=view, ephemeral=True,
                                       allowed_mentions=d.AllowedMentions.none())
        except (d.HTTPException, TimeoutError, OSError):
            if i.extras.get("vault_saved"):
                raise ValueError("Изменения уже сохранены. Discord не подтвердил показ меню. Откройте /codes заново, не повторяйте действие.") from None
            raise

    def buttons(*items):
        return b.buttons(*(f"vault9.{key}.{rev}|{label}" for key,label in items))

    if op=="get":
        if not access.privileged(s,u):
            policy=s.get("object_access",{})
            now=int(time.time())
            rows={key:row for key,row in rows.items() if key not in policy or
                  str(u.id) in policy[key]["users"] and (not policy[key]["until"] or policy[key]["until"]>now)}
            if not rows and not previous:
                return await show("Нет доступных объектов. Обратитесь к Лидеру.")
        text = previous or "\n".join(f"{d.utils.escape_markdown(n)}  •  `{c}`" for n,c in rows.values())
        if not text:
            return await show("Сейф пуст. Лидер может добавить коды через /codes.")
        if len(text)>1950:
            text="\n".join(f"{n}  •  `{c}`" for n,c in rows.values()) or previous[:1900]
        await show(text,buttons(("hide","Скрыть коды")))
        history = (s.get("safe_history",[])+[[u.id,int(time.time())]])[-100:]
        commit(b,safe_history=history)
        health.log(b,g,u.id,"Сейф","Коды выданы скрытым сообщением")
        if sum(uid==u.id and time.time()-ts<=300 for uid,ts in history)==5:
            await health.alert(b,g,"Сейф",f"Пять просмотров за пять минут · {u.id}","Проверьте историю /codes.")
        return
    if op=="history":
        page=int(ident) if ident.isdecimal() else 0
        data=s.get("safe_history",[])[::-1]
        lines=[f"<@{uid}> • <t:{ts}:f>" for uid,ts in data[page*15:page*15+15]]
        v=buttons(("menu","Назад"))
        for j,label in [(page-1,"Назад по истории"),(page+1,"Дальше")]:
            if 0<=j*15<len(data):
                v.add_item(d.ui.Button(label=label,custom_id=f"b7:vault9.history.{rev}.{j}"))
        return await show("**Последние выдачи • до 100**\n"+("\n".join(lines) or "Выдач ещё нет."),v)

    notice=""
    if op=="pick":
        selected=i.data.get("values",[])
        b.check(len(selected)==1,"Выберите один объект в /codes.")
        ident=selected[0]
        b.check(ident in rows,"Запись удалена. Откройте /codes.")
        v=buttons(("menu","Назад"))
        for key,label in [("edit","Изменить"),("generate","Сгенерировать"),("delete","Удалить")]:
            v.add_item(d.ui.Button(label=label,custom_id=f"b7:vault9.{key}.{rev}.{ident}"))
        return await show("Объект • "+d.utils.escape_markdown(rows[ident][0]),v)
    if op=="roles":
        v=buttons(("menu","Назад"),("private","Только Лидер"),("default","По умолчанию"))
        v.add_item(d.ui.RoleSelect(custom_id=f"b7:vault9.access.{rev}",max_values=25,
                                   placeholder="Заменить список ролей", row=1))
        return await show("Выберите роли участников клана. Гости и Трайал доступа не получат. Владелец и Лидер имеют доступ всегда.",v)

    if op=="notify" and confirmed:
        c=b.chan(g,"сейф-кодов")
        b.check(c,"Нет канала сейфа. Проверьте /settings → Роли и каналы.")
        targets=[g.get_role(r) for r in s.get("safe_roles",roles(s))]
        targets=[r for r in targets if r and not r.is_default()]
        await c.send(" ".join(r.mention for r in targets)+" Коды изменились. Откройте сейф → «Получить коды».",
                     allowed_mentions=d.AllowedMentions(everyone=False,users=False,roles=targets))
        notice="Уведомление опубликовано. Сами коды не отправлялись."
        health.log(b,g,u.id,"Сейф","Опубликовано уведомление")
    elif op in ("rotate","delete","reset","access","private","default","notify","import","generate") and not confirmed:
        labels={"rotate":"Заменить все коды? Игровые замки придётся изменить вручную","delete":"Удалить выбранный код","reset":"Удалить все коды из сейфа после вайпа",
                "access":"Заменить список доступа","private":"Оставить доступ Лидеру и владельцу",
                "default":"Вернуть доступ основы и руководства","notify":"Оповестить роли в канале сейфа без публикации кодов",
                "import":"Перенести старые коды в зашифрованный сейф","generate":"Заменить выбранный код случайным"}
        values=[int(r) for r in i.data.get("values",[])] if op=="access" else []
        if op=="access":
            b.check(values and all(g.get_role(r) and not g.get_role(r).is_default() for r in values),
                    "Выберите существующие роли без @everyone.")
        return await b.console8.ask(b,i,f"vault9.{op}.{rev}.{ident}",values,
            labels[op]+("? "+", ".join(f"<@&{r}>" for r in values) if values else "?"))
    elif op not in ("menu","hide"):
        master()
        change={"safe_rev":int(rev)+1}
        if op in ("access","private","default"):
            ids=x if op=="access" else roles(s) if op=="default" else []
            b.check(all(g.get_role(r) and not g.get_role(r).is_default() for r in ids),
                    "Роль больше недоступна. Выберите роли заново.")
            change["safe_roles"]=ids
            notice="Права просмотра обновлены."
        else:
            b.check(not previous or op in ("import","reset"),"Сначала перенесите старые коды через /codes.")
            if op=="rotate":
                b.check(rows,"Сейф пуст.")
                used={v[1] for v in rows.values()}
                for key,(title,_) in rows.items():
                    code=secrets.choice([f"{n:04}" for n in range(10000) if f"{n:04}" not in used])
                    rows[key]=[title,code]
                    used.add(code)
                notice="Коды обновлены. Смените их на игровых замках вручную."
            elif op=="reset":
                change["object_access"]={}
                rows={}
                notice="Сейф очищен. История выдач сохранена."
            elif op=="import":
                b.check(previous,"Нет записей для переноса. Откройте /codes.")
                rows=parse(previous)
                notice="Коды перенесены. Удалите старую переменную CLAN_CODES этого сервера после проверки."
            elif op=="delete":
                b.check(ident in rows,"Объект уже удалён. Откройте /codes.")
                del rows[ident]
                change["object_access"]={k:v for k,v in s.get("object_access",{}).items() if k!=ident}
                notice="Запись удалена."
            else:
                b.check(op in ("add","edit","generate") and (op=="add" or ident in rows),
                        "Запись не найдена. Откройте /codes.")
                if op=="add":
                    b.check(len(rows)<LIMIT,"Сейф заполнен. Удалите одну из 25 записей.")
                    ident=secrets.token_hex(5)
                name,code=(rows[ident][0],"") if op=="generate" else x
                if not code:
                    used={v[1] for v in rows.values()}
                    code=secrets.choice([f"{j:04}" for j in range(10000) if f"{j:04}" not in used])
                name,code=entry(name,code)
                b.check(not any(k!=ident and n.casefold()==name.casefold() for k,(n,_) in rows.items()),
                        "Название занято. Выберите другое или измените существующий объект.")
                rows[ident]=[name,code]
                notice="Код сохранён. Нажмите «Получить коды», чтобы увидеть его."
            change["safe_box"]=seal(g.id,rows)
        commit(b,**change)
        i.extras["vault_saved"]=True
        rev=str(change["safe_rev"])
        health.log(b,g,u.id,"Сейф",{"add":"Добавление","edit":"Изменение","delete":"Удаление",
            "reset":"Сброс","generate":"Генерация","import":"Перенос"}.get(op,"Изменение доступа"))
        previous=legacy(s,g.id)
    opts=[("get","Получить коды"),("roles","Доступ"),("history","История"),("notify","Оповестить"),("reset","Сброс после вайпа")]
    if rows and not previous:
        opts.append(("rotate","Сменить все коды"))
    opts.insert(0,("import","Перенести коды") if previous else ("add","Добавить"))
    v=buttons(*opts)
    if rows:
        v.add_item(d.ui.Select(custom_id=f"b7:vault9.pick.{rev}",row=2,
                   placeholder="Изменить, сгенерировать или удалить код",
                   options=[d.SelectOption(label=n,value=k) for k,(n,_) in rows.items()]))
    names=", ".join(f"<@&{r}>" for r in s.get("safe_roles",roles(s))) or "только Лидер и владелец"
    await show(f"**БУНКЕР • Управление кодами**\n{notice}\nЗаписей в сейфе • {len(rows)}/25\nДоступ • {names[:1200]}\nИзменения действуют в боте. Замки в RUST меняйте вручную.",v)
