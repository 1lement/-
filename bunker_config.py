"""Guild configuration shared with the existing Discord runtime."""
import hashlib
import bunker_roles
import json
import time
from aiohttp import web

GROUPS = ("roles", "channels", "cats")
OPTIONS = {
    "guard": {"window": (5, 1, 60), "burst": (6, 2, 100), "duplicates": (3, 2, 30),
              "mentions": (4, 0, 100), "caps": (0, 0, 100), "invites": True,
              "strikes": (3, 2, 20), "timeout": (10, 1, 1440)},
    "xp": {"message": (3, 0, 100), "cooldown": (60, 10, 3600),
           "daily": (50, 0, 1000), "voice": (20, 0, 1000),
           "level": (25,0,500), "five": (100,0,5000), "fifteen": (300,0,5000)},
    "squad": {"rocket":(2,0,100),"cover":(5,0,100),"build":(2,0,100),"loot":(2,0,100)},
    "rooms": {"name": "Комната {user}", "limit": (0, 0, 99),
              "bitrate": (64, 8, 384), "locked": False, "video": True},
    "greetings": {"channel": "", "dm": True, "picture": True, "links": True,
                  "delay": (0, 0, 60), "delete": (0, 0, 86400)},
}
MODULE_CHANGE_COOLDOWN = 120
_module_change_at = {}
LOG_KEYS = "discipline security join leave members voice edit delete roles mod structure rooms money cup actions".split()

def clan_settings(s,g):
    import bunker_access
    clan=dict(name=g.name[:60],tag="RUST",age=16,hours=1000,note="Микрофон",
              title="ВСТУПИТЬ В КЛАН",text="",closed_title="НАБОР ЗАКРЫТ",closed_text="Набор временно закрыт. Следите за объявлениями штаба.",apply_label="Подать заявку")
    clan.update({k:v for k,v in s.get("clan",{}).items() if k in clan})
    clan['recruiting']=bunker_access.recruitment_open(g.id)
    return clan


def snapshot(b, g):
    s = b.s
    clan = clan_settings(s,g)
    mod = getattr(b, "mod74", None)
    limits = getattr(mod, "limits", {})
    support = getattr(b, "support", None)
    cfg = dict(clan=clan, voice=s.get("voice"), logmode=s.get("logmode","normal"),
        moderation=dict(filter=bool(s.get("filter")), ladder=bool(s.get("ladder")),
                        words=s.get("blockedwords",[])),
        rights={k:s.get("modrights",{}).get(k,n) for k,n in limits.items()},
        support=dict(raid=bool(s.get("support_raid")),
                     times=s.get("support_times",[15,30,60,1440]),
                     templates=s.get("support_templates",getattr(support,"defaults",[]))))
    choices, pools = {}, {}
    for group, spec in OPTIONS.items():
        cfg[group] = {k: s.get("web_"+group, {}).get(k, v[0] if isinstance(v, tuple) else v)
                      for k,v in spec.items()}
    cfg["logging"] = {k: s.get("logging72", {}).get(k, True) for k in LOG_KEYS}
    cfg["exceptions"] = s.get("web_exceptions", {"roles":[], "text":[], "domains":[]})
    cfg["rates"] = s.get("rate", {})
    if hasattr(b, "plus"):
        cfg["plus"] = b.plus.config(s)
        cfg["questions"] = s.get("web_questions",[
            dict(title=cfg["plus"][k], kind="text", required=True) for k in ("specialty","question")
        ])
    if hasattr(b, "access8"):
        cfg["modules"] = {k: bool(b.access8.enabled(s,k)) for k in b.access8.modules}
    if hasattr(b,"health8"):
        available = {}
        for c in g.channels:
            if c.permissions_for(g.me).view_channel:
                available.setdefault(str(c.type),[]).append([str(c.id),c.name])
        pools = available
        pools["roles"] = [[str(r.id),r.name] for r in g.roles
                          if not r.managed and r != g.default_role and r < g.me.top_role]
        for group,keys in b.health8.index().items():
            cfg[group] = {k:str(s.get(group,{}).get(k) or "") for k in keys}
            choices[group] = {k:("roles" if group=="roles" else str(b.health8.channeltype(group,k)))
                              for k in keys}
        pools["recognition"] = [[str(r.id),r.name] for r in g.roles if not r.managed and r != g.default_role]
        cfg["bindings"] = {key:{"primary":primary, "extra":[str(n) for n in sorted(bunker_roles.ids(s,key)) if str(n)!=primary]}
                           for key,primary in cfg["roles"].items()}
    actions = {}
    if hasattr(getattr(b,"access8",None),"required") and "bindings" in cfg:
        actions = bunker_roles.catalog(b.access8)
        cfg["matrix"] = s.get("action_roles",{})
    version = hashlib.sha256(json.dumps(cfg,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return dict(config=cfg,version=version,choices=choices,pools=pools,actions=actions,
                role_attention=s.get("role_attention",[]),
                access_warnings=s.get("access_warnings",[]),
                permission_history=s.get("permission_history",[])[-10:],
                limits=limits,labels=getattr(mod,"labels",{}),
                bitrate=int(getattr(g,"bitrate_limit",96000)//1000),
                blocked=sorted(getattr(getattr(b,"access8",None),"blocked",set())),
                installation_locked=list(s.get('installation_disabled',[])),
                installation=dict(mode=s.get('installation_mode',''),sections=s.get('installation_sections',[]),safe=bool(s.get('safe_install')),web_first=bool(s.get('web_first'))),
                community="COMMUNITY" in getattr(g,"features",[]),
                administrator=bool(getattr(getattr(getattr(g,"me",None),"guild_permissions",None),"administrator",False)))


def require(ok, message="Проверьте значения полей."):
    if not ok:
        raise web.HTTPBadRequest(text=message)


def number(n, low, high):
    require(type(n) is int and low <= n <= high, f"Нужно целое число от {low} до {high}.")
    return n


def string(t, size):
    require(isinstance(t,str) and 0 < len(t.strip()) <= size, f"Введите от 1 до {size} символов.")
    return t.strip()


def changes(b,g,data,state=None):
    s = b.s
    if state is None:
        state = snapshot(b,g)
    if data.get("version") != state["version"]:
        raise web.HTTPConflict()
    group = data.get("group")
    v = data.get("value")
    require(isinstance(group,str) and group in state["config"])
    if group in ("bindings","matrix","roles"):
        require(s.get("guild")==g.id, "Сначала завершите /setup.")
        if group=="matrix":
            return bunker_roles.matrix_patch(v,state["config"]["roles"],state["actions"])
        if group=="roles":
            require(isinstance(v,dict) and isinstance(v.get("key"),str))
            v={v["key"]:v.get("id")}
        return bunker_roles.binding_patch(b,g,v,state["config"]["roles"])
    if group == "logmode":
        require(v in ("minimal","normal","debug"))
        return {group:v}
    if group == "voice":
        require(isinstance(v,list) and len(v)==3 and s.get("voice"))
        rates = [number(v[0],0,100),number(v[1],1,24),number(v[2],2,10)]
        return dict(voice=rates,beforeRate9=[s["voice"][:],rates[:]])
    if group=="questions":
        require(isinstance(v,list) and 1<=len(v)<=3, "Добавьте от одного до трёх вопросов.")
        for row in v:
            require(isinstance(row,dict) and set(row)=={"title","kind","required"})
            require(row["kind"] in ("text","long","number","url") and type(row["required"]) is bool)
            row["title"]=string(row["title"],40)
        return {"web_questions":v}
    require(isinstance(v,dict))
    if group in GROUPS:
        key, raw = v.get("key"), v.get("id")
        require(isinstance(key,str) and key in state["config"][group])
        require(isinstance(raw,str) and raw.isdecimal() and len(raw)<=20)
        uid = int(raw)
        try:
            b.console8.verify_target(b,g,group,key,uid)
        except ValueError as exc:
            raise web.HTTPBadRequest(text=str(exc))
        patch = {group:{**s[group],key:uid}}
        if group=="roles" and uid not in s.get("preserved",[]):
            patch["preserved"] = [*s.get("preserved",[]),uid]
        if group=="channels":
            panels = s.get("panels",{}).copy()
            panels.pop(key,None)
            if key=="рейтинг":
                panels.pop("week76",None)
            patch["panels"]=panels
        return patch
    require(v.keys()==state["config"][group].keys())
    if group=="exceptions":
        import re
        for key in ("roles","text"):
            require(isinstance(v[key],list) and len(v[key])<=100)
            pool={row[0] for row in state["pools"].get(key,[])}
            require(all(isinstance(n,str) and n in pool for n in v[key]), "Объект исключения недоступен.")
        require(isinstance(v["domains"],list) and len(v["domains"])<=100)
        require(all(isinstance(n,str) and len(n)<=253 and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+",n) for n in v["domains"]), "Укажите домены без протокола и пути.")
        return {"web_exceptions":v}
    if group in OPTIONS:
        for k, spec in OPTIONS[group].items():
            if isinstance(spec, tuple):
                number(v[k], spec[1], min(spec[2],state["bitrate"]) if k=="bitrate" else spec[2])
            elif type(spec) is bool:
                require(type(v[k]) is bool)
            elif k=="name":
                v[k]=string(v[k],64)
            elif k=="channel":
                require(isinstance(v[k],str))
                if v[k]:
                    require(any(row[0]==v[k] for row in state["pools"].get("text",[])), "Канал приветствий недоступен.")
                    ch=g.get_channel(int(v[k]))
                    require(ch and ch.permissions_for(g.me).send_messages, "Бот не может писать в этот канал.")
        return {"web_"+group:v}
    if group=="logging":
        require(all(type(flag) is bool for flag in v.values()))
        return {"logging72":{**s.get("logging72",{}),**v}}
    if group=="rates":
        require(all(isinstance(row,list) and len(row)==7 for row in v.values()))
        return {"rate":{k:[number(n,0,5000) for n in row] for k,row in v.items()}}
    if group=="plus":
        from bunker_hub import validate_plus
        return validate_plus(b,v)
    if group=="modules":
        disabled=s.get("disabled8",{}).copy()
        for k,flag in v.items():
            require(type(flag) is bool)
            if flag!=state["config"]["modules"][k]:
                require(k not in state["blocked"], "Модуль недоступен по тарифу.")
                require(k not in state.get('installation_locked',[]),'Сначала подключите этот раздел через /setup в Discord.')
                disabled[k]=not flag
        return {"disabled8":disabled}
    if group=="clan":
        require(type(v['recruiting']) is bool)
        for key,limit in (('text',250),('closed_text',250),('note',100)):
            require(isinstance(v[key],str) and len(v[key])<=limit,f"Текст панели: до {limit} символов.")
        return dict(clan=dict(name=string(v["name"],60),tag=string(v["tag"],12),
            age=number(v["age"],13,99),hours=number(v["hours"],0,200000),note=v["note"].strip(),
            title=string(v['title'],60),text=v['text'].strip(),closed_text=v['closed_text'].strip(),
            closed_title=string(v['closed_title'],60),apply_label=string(v['apply_label'],60),
            recruiting=v['recruiting']))
    if group=="rights":
        return dict(modrights={**s.get("modrights",{}),**{k:number(n,state["limits"][k],5) for k,n in v.items()}})
    if group=="moderation":
        require(type(v["filter"]) is bool and type(v["ladder"]) is bool)
        require(isinstance(v["words"],list) and len(v["words"])<=500)
        return dict(filter=v["filter"],ladder=v["ladder"],
                    blockedwords=list(dict.fromkeys(string(x,500).lower() for x in v["words"])))
    if group=="support":
        times, templates = v["times"],v["templates"]
        require(type(v["raid"]) is bool and isinstance(times,list) and len(times)==4)
        times = [number(n,1,43200) for n in times]
        require(times==sorted(set(times)), "Интервалы должны строго возрастать.")
        require(isinstance(templates,list) and len(templates)<=25,"Максимум 25 шаблонов.")
        return dict(support_times=times,support_raid=v["raid"],
            support_templates=[string(t,500) for t in templates],support_rev=s.get("support_rev",0)+1,
            support_cases={k:dict(z,dirty=True) if z.get("state")!=7 else z
                           for k,z in s.get("support_cases",{}).items()})
    raise web.HTTPBadRequest()


def batch(b,g,data):
    """Validate all sections and bindings before a single guild store write."""
    state=snapshot(b,g)
    if data.get("version")!=state["version"]:
        raise web.HTTPConflict()
    sections=data.get("sections")
    require(isinstance(sections,dict) and sections and sections.keys()<=state["config"].keys())
    require(b.s.get("guild")==g.id, "Сначала завершите /setup.")
    patch={}
    require(not ("roles" in sections and "bindings" in sections))
    for key,value in sections.items():
        if key in ("bindings","roles"):
            patch.update(bunker_roles.binding_patch(b,g,value,state["config"]["roles"]))
            continue
        if key not in GROUPS:
            patch.update(changes(b,g,dict(group=key,value=value,version=state["version"]),state))
            continue
        require(isinstance(value,dict) and value and value.keys()<=state["config"][key].keys())
        targets=b.s[key].copy()
        for slot,raw in value.items():
            item=changes(b,g,dict(group=key,value=dict(key=slot,id=raw),version=state["version"]),state)
            require(int(raw) not in [n for k,n in targets.items() if k!=slot], "Объект уже выбран для другой привязки.")
            targets[slot]=int(raw)
            if key=="channels":
                panels=patch.setdefault("panels",b.s.get("panels",{}).copy())
                panels.pop(slot,None)
                if slot=="рейтинг":
                    panels.pop("week76",None)
            if key=="roles":
                preserved=patch.setdefault("preserved",list(b.s.get("preserved",[])))
                if int(raw) not in preserved:
                    preserved.append(int(raw))
        patch[key]=targets
    if "moderation" in sections and "web_guard" not in patch:
        patch["web_guard"]=state["config"]["guard"]
    return patch


def commit(b,g,uid,patch,group):
    s = b.s
    if "action_roles" in patch or "role_links" in patch:
        audit = list(s.get("permission_history",[]))
        delta = {}
        for field in ("roles","role_links","action_roles"):
            if field not in patch:
                continue
            before, after = s.get(field,{}), patch[field]
            delta[field] = {k:[before.get(k),after.get(k)] for k in before.keys() | after.keys()
                            if before.get(k)!=after.get(k)}
        for field in ("roles","role_links"):
            for key, pair in delta.get(field,{}).items():
                delta[field][key]=[list(map(str,v)) if isinstance(v,list) else str(v) if v else None for v in pair]
        audit.append(dict(actor=str(uid),ts=int(time.time()),changes=delta))
        patch["permission_history"] = audit[-30:]
    if "disabled8" in patch:
        changed = [k for k,v in patch["disabled8"].items() if v != s.get("disabled8",{}).get(k)]
        if changed:
            now = time.monotonic()
            wait = MODULE_CHANGE_COOLDOWN - (now - _module_change_at.get(g.id, 0))
            if wait > 0:
                raise web.HTTPTooManyRequests(text=f"Изменение модулей доступно через {int(wait)+1} сек.")
            _module_change_at[g.id] = now
    old = s.copy()
    s.update(patch)
    s["rev8"] = s.get("rev8",0)+1
    s.pop("support_applied",None)
    try:
        b.db.save()
        if "clan" in patch and "recruiting" in patch['clan']:
            import bunker_access
            bunker_access.set_recruitment(g.id,patch['clan']['name'],patch['clan']['recruiting'],patch['clan'])
    except Exception:
        s.clear()
        s.update(old)
        if 'clan' in patch:
            b.db.save()
        raise
    if "logging72" in patch and hasattr(b,"journal"):
        b.journal.flags=s["logging72"]
        for key,enabled in s["logging72"].items():
            if not enabled:
                b.journal.sql.execute("DELETE FROM queue WHERE cat=?",(key,))
        if not s["logging72"].get("edit",True) and not s["logging72"].get("delete",True):
            b.journal.sql.execute("DELETE FROM messages")
    if hasattr(b,"health8"):
        b.health8.log(b,g,uid,"Веб-панель",group+" • сохранено")
