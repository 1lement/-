"""Per-guild scheduling and clan tools. Uses the guild's own Store."""
import asyncio, time, re, logging
from datetime import datetime,timedelta
import discord as d
import aiohttp
from ..core.engine import MSK,day
from ..core import access,health

DEFAULT=dict(question="О себе",specialty="Специализация",cooldown=0,trial=7,minimum=False,
             blockvac=False,alarm=120,repeat=0,wipe=0,servers="",reset=True,bonus=100,
             welcome="",farewell="",color="#CD412B",title="БУНКЕР",rules="",gif=True)
def config(s):
    return {**DEFAULT,**s.get("plus",{})}

def screening(b,i,x):
    if b.admin(i.user):
        return
    s=b.s
    p=config(s)
    if p["minimum"]:
        age=re.search(r"(?<!\d)([1-9]\d)(?!\d)\D*$",x[0])
        b.check(age and int(age[1])>=s.get("clan",{}).get("age",16),"В конце первого поля укажите возраст. Проверьте минимальный возраст клана.")
    until=max((v.get("finished",0) for v in s["cases"].values() if v.get("type")=="apply" and
               v.get("closed") and str(v["u"])==str(i.user.id) and not v.get("signal","").startswith("Принят")),default=0)+p["cooldown"]*3600
    b.check(time.time()>=until,f"Повторная заявка доступна <t:{int(until)}:R>.")

def decision(s,z,accept,actor):
    z["reviewer"]=str(actor)
    if accept and config(s)["trial"]:
        z["trial_until"]=int(time.time())+config(s)["trial"]*86400

def review(s,z):
    votes=list(z.get("poll",{}).values())
    prior=sum(v.get("type")=="apply" and v.get("closed") and v["u"]==z["u"] for v in s["cases"].values())
    return f"\nПрошлых заявок · {prior}   За · {votes.count(1)}   Против · {votes.count(-1)}"

def register(b):
    from bunker_network import ROLES
    @b.tree.command(name="opinion",description="Голос штаба по заявке • за или против")
    async def opinion(i:d.Interaction, номер:str, за:bool):
        s=b.s
        z=s["cases"].get(номер)
        if not i.guild or i.guild.id!=s["guild"] or access.level(s,i.user)<2 or not z or z["type"]!="apply" or z["closed"] or str(z["u"])==str(i.user.id):
            return await i.response.send_message("Нет доступа или заявка закрыта.",ephemeral=True)
        z.setdefault("poll",{})[str(i.user.id)]=1 if за else -1
        b.db.save()
        await i.response.send_message("Голос учтён. Итоговое решение принимает штаб."+review(s,z),ephemeral=True)

    @b.tree.command(name="absence",description="Причина отсутствия на сборе для штаба")
    async def absence(i:d.Interaction,номер:str,причина:str):
        e=b.s["events"].get(номер)
        if not e or e["closed"] or str(i.user.id) not in e["invited"] or i.guild_id!=b.s["guild"]:
            return await i.response.send_message("Сбор недоступен.",ephemeral=True)
        e.setdefault("reasons",{})[str(i.user.id)]=причина[:250]
        b.db.save()
        await i.response.send_message("Причина сохранена. Отметьте свой ответ в «сборы».",ephemeral=True)

    @b.tree.command(name="rust",description="Онлайн серверов Rust и дата вайпа")
    async def rust(i:d.Interaction):
        p=config(b.s)
        card=d.Embed(title=p["title"]+" • Rust",colour=int(p["color"][1:],16))
        card.description=f"Вайп <t:{p['wipe']}:R>" if p["wipe"] else "Дата вайпа не назначена."
        for server in b.s.get("monitor",{}).values():
            card.add_field(name=server["name"],value=server_line(server),inline=False)
        await i.response.send_message(embed=card,ephemeral=True)

    @b.tree.command(name="season",description="Достижения и награды сезона")
    async def season(i:d.Interaction):
        p=b.s["users"].get(str(i.user.id),{})
        info=progress(p)
        await i.response.send_message(f"Сезон {b.s['season']} · Ступень {info['tier']}/10\nГолос за неделю · {info['minutes']}/180 мин\n"+(" · ".join(info["badges"]) or "Выполните первый контракт."),ephemeral=True)

    @b.tree.command(name="wipe_plan",description="Вайп • просмотр, план, копирование и завершение")
    @d.app_commands.choices(действие=[d.app_commands.Choice(name=x.capitalize(),value=x)
                                     for x in ('показать','план','копировать','архив','завершить')])
    @d.app_commands.describe(дата="ДД.ММ.ГГГГ ЧЧ:ММ по Москве",подтверждение="Для завершения введите номер из /wipe_plan показать")
    async def wipe_plan(i:d.Interaction, действие:str='показать', дата:str='', сервер:str=None,
                        описание:str=None, состав:str=None, обязанности:str=None, развитие:str=None,
                        фарм:str=None, приоритет:str=None, задачи:str=None, прогресс:int=None,
                        подтверждение:str=''):
        import bunker_network
        from aiohttp import web
        if not i.guild or i.guild_id!=b.s.get('guild'):
            return await i.response.send_message('Сервер недоступен.',ephemeral=True)
        op={'показать':'read','план':'plan','копировать':'copy','завершить':'finish','архив':'read'}.get(действие)
        if not op:
            return await i.response.send_message('Действия • показать, план, копировать, архив, завершить. Дата ДД.ММ.ГГГГ ЧЧ:ММ по Москве.',ephemeral=True)
        data=dict(op=op,wipe=config(b.s)['wipe'],revision=b.s.get('revision08',0))
        if op=='finish':
            data['confirm']=подтверждение==str(data['wipe'])
        if дата:
            try:data['date']=int(datetime.strptime(дата,'%d.%m.%Y %H:%M').replace(tzinfo=MSK).timestamp())
            except ValueError:return await i.response.send_message('Дата ДД.ММ.ГГГГ ЧЧ:ММ по Москве.',ephemeral=True)
        labels={'server':'Сервер','description':'Описание','lineup':'Состав','duties':'Обязанности','plan':'Развитие','farm':'Фарм','priority':'Приоритет','tasks':'Задачи','progress':'Прогресс, %'}
        for key,v in zip(labels,(сервер,описание,состав,обязанности,развитие,фарм,приоритет,задачи,прогресс)):
            if v is not None:data[key]=v
        try:
            info=bunker_network.readiness_for(i.guild,b,i.user.id,data)
        except web.HTTPException as e:
            return await i.response.send_message(e.text if e.status==400 else 'Недостаточно прав или модуль отключён.',ephemeral=True)
        w=info['wipe']
        lines=['WIPE CENTER • '+('Сохранено' if op!='read' else 'Обзор')]
        if действие=='архив':
            lines+= [f"<t:{h['wipe']}:d> • {h['plan'].get('server','—')} • готовы {h['counts']['yes']} • {h['plan'].get('progress',0)}%" for h in info['history'][:12]] or ['Архив пуст.']
        elif w:
            lines+=[f'<t:{w}:F> • /wipe_ready']+[f'{label} • {info["plan"][key]}' for key,label in labels.items() if key in info['plan']]
            if 'roster' in info:lines.insert(1,f'Для завершения укажите действие завершить и подтверждение {w}.')
        else:lines.append('Нет активного вайпа. Действие план или копировать, дата ДД.ММ.ГГГГ ЧЧ:ММ по Москве.')
        text='\n'.join(lines)
        await i.response.send_message(text[:1900],ephemeral=True,allowed_mentions=d.AllowedMentions.none())
        for start in range(1900,len(text),1900):
            await i.followup.send(text[start:start+1900],ephemeral=True,allowed_mentions=d.AllowedMentions.none())

    @b.tree.command(name="wipe_ready",description="Готовность к ближайшему вайпу • yes, maybe, no")
    @d.app_commands.choices(статус=[d.app_commands.Choice(name=t,value=k) for k,t in
                                    [('read','Показать'),('yes','Готов'),('maybe','Под вопросом'),('no','Не смогу')]],
                            роль=[d.app_commands.Choice(name=r,value=r) for r in ROLES])
    async def wipe_ready(i:d.Interaction, статус:str='read', роль:str='Универсал'):
        import bunker_network
        from aiohttp import web
        if not i.guild or i.guild_id!=b.s.get('guild'):
            return await i.response.send_message('Сервер недоступен.',ephemeral=True)
        try:
            data={'op':'read'} if статус=='read' else {'op':'respond','wipe':config(b.s)['wipe'],'status':статус,'role':роль}
            info=bunker_network.readiness_for(i.guild,b,i.user.id,data)
        except web.HTTPException:
            return await i.response.send_message('Укажите yes, maybe или no и роль: '+', '.join(bunker_network.ROLES)+'. Проверьте дату вайпа и доступ к BUNKER.',ephemeral=True)
        if not info['wipe'] or info['wipe']<=time.time():
            return await i.response.send_message('Ближайший вайп не назначен.',ephemeral=True)
        c=info['counts']; mine=info['mine']
        await i.response.send_message(f"WIPE CENTER • <t:{info['wipe']}:F>\nГотовы: {c['yes']} / Под вопросом: {c['maybe']} / Не смогут: {c['no']}\nВаш ответ: {mine['status'] if mine else 'не указан'}\nРоли: "+', '.join(f'{k}: {v}' for k,v in info['roles'].items()),ephemeral=True)

def progress(p):
    today=datetime.now(MSK).date()
    monday=today-timedelta(days=today.weekday())
    seconds=sum(r.get("voice",0) for k,r in p.get("days",{}).items() if str(monday)<=k<=str(today))
    badges=[name for name,k,n in [("На связи","sec",3600),("Контрактник","contracts",1),("Ветеран","events",10),("Штурмовик","raids",5)] if p.get(k,0)>=n]
    return dict(week=str(monday),minutes=seconds//60,badges=badges,tier=max(0,min(10,p.get("bp",0)//100)))

def rewards(b):
    for uid in list(b.db.online):
        p=b.db.user(uid)
        score=progress(p)
        if score["minutes"]>=180 and p.get("paid_week")!=score["week"]:
            p["paid_week"]=score["week"]
            b.db.pay(uid,"Еженедельная награда · 3 ч",0,50,50)
        key=b.s["season"]
        if p.get("paid_season")!=key:
            p.update(paid_season=key,paid_tier=0)
        if score["tier"]>p.get("paid_tier",0):
            count=score["tier"]-p.get("paid_tier",0)
            p["paid_tier"]=score["tier"]
            b.db.pay(uid,"Сезонный пропуск",0,0,count*25)

def server_line(v):
    status={"online":"В сети","offline":"Отключён","unknown":"Нет данных"}.get(v["status"],"Нет данных")
    return f"{status} · {v['players']}/{v['max']} · Очередь {v['queue']}\nКарта · {v['map']} · <t:{v['time']}:R>"

async def fetch(client,ident):
    async with client.get("https://api.battlemetrics.com/servers/"+ident,allow_redirects=False) as r:
        r.raise_for_status()
        data=(await r.json())["data"]
    if data["relationships"]["game"]["data"]["id"]!="rust":
        raise ValueError("Not Rust")
    a=data["attributes"]
    detail=a.get("details") or {}
    return dict(name=str(a["name"])[:95],players=int(a["players"]),max=int(a["maxPlayers"]),
        queue=str(detail.get("rust_queued_players","—"))[:12],map=str(detail.get("map","—"))[:60],
        status=a["status"],time=int(time.time()),wipe=detail.get("rust_last_wipe"))

async def send(b,g,k,text):
    c=b.chan(g,k)
    if not c or (k=="управление" and not b.journal.private(c)):
        return False
    await c.send(text[:1900],allowed_mentions=d.AllowedMentions.none())
    return True

async def monitor(b,g,ids):
    results={}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as client:
        for ident in ids:
            try:
                v=await fetch(client,ident)
                old=b.s.get("monitor",{}).get(ident)
                previous=(old or {}).get('last_good',old)
                if previous and previous["status"]!="unknown":
                    events=[]
                    if previous["status"]!=v["status"]:
                        events.append("Изменился статус")
                    if previous.get("wipe") and v["wipe"] and previous["wipe"]!=v["wipe"]:
                        events.append("Новый вайп")
                    if previous["max"]>0 and previous["players"]>=previous["max"] and v["players"]<v["max"]:
                        events.append("Появились места")
                    if events:
                        try:
                            await send(b,g,"сборы"," · ".join(events)+" · "+v["name"]+"\n"+server_line(v))
                        except d.HTTPException:
                            logging.warning('BUNKER: уведомление Rust не доставлено · %s', g.id)
                v["history"]=((old or {}).get("history",[])+[v["players"]])[-288:]
                results[ident]=v
            except (aiohttp.ClientError,TimeoutError,KeyError,ValueError,TypeError):
                old=b.s.get('monitor',{}).get(ident,{})
                good=old.get('last_good') or ({k:v for k,v in old.items() if k not in ('history','last_good')} if old.get('status') not in (None,'unknown') else None)
                results[ident]=dict(name=old.get('name','Сервер '+ident),status="unknown",players="—",max="—",map="—",queue="—",time=int(time.time()),history=old.get('history',[]),last_good=good)
    if config(b.s)["servers"].split()==ids:
        b.s["monitor"]=results
        b.db.save()

def schedule(b,t):
    s=b.s
    if not access.enabled(s,"events") or not b.community.enabled(b,"create"):
        return
    for row in s.get("calendar",[]):
        start=row["next"]
        step=row["repeat"]*86400
        if start<=t:
            if not step:
                continue
            start+=((t-start)//step+1)*step
            row["next"]=start
        if start-t>max(86400,row["repeat"]*86400) or row.get("published")==start:
            continue
        key=b.db.create(row["kind"],start,row["duration"],row["size"],row["must"],t)
        s["events"][key].update(reason=row["name"],created=t,creator="Календарь",creator_id=str(row["actor"]),room=row["room"],mail=None)
        row["published"]=start
        if step:
            row["next"]=start+step
        b.db.save()

async def pulse(b,g):
    s=b.s
    if b.busy or not s.get("ready") or s.get("rebuild") or b.bunker.maintenance(s):
        return
    if s.get('history08') and s['history08'][-1]['finished']<time.time()-365*86400:
        from bunker_center import history
        s['history08']=history(s)
        b.db.save()
    p=config(s)
    t=int(time.time())
    if b.chan(g,"сборы"):
        schedule(b,t)
    rewards(b)
    b.db.save()
    if p["wipe"]:
        for delta in [86400,3600,0]:
            tag=str(p["wipe"])+"."+str(delta)
            if t>=p["wipe"]-delta and t<p["wipe"]-delta+180 and tag not in s.get("wipe_sent",[]):
                if await send(b,g,"сборы",f"☢ Вайп · <t:{p['wipe']}:F> · <t:{p['wipe']}:R>"):
                    s["wipe_sent"]=(s.get("wipe_sent",[])+[tag])[-6:]
                    b.db.save()
    for key,z in list(s["cases"].items()):
        if z.get("type")!="apply":
            continue
        if z.get("trial_until",t+1)<=t and not z.get("trial_sent"):
            if await send(b,g,"управление",f"Испытательный срок <@{z['u']}> завершён. Проверьте роли и явку."):
                z["trial_sent"]=True
                b.db.save()
        if z.get("interview",t+1)<=t and not z["closed"] and not z.get("voice") and t<z["interview"]+3600:
            async with b.answers76.cases:
                c=g.get_channel(z["c"])
                if not c or z["closed"] or z.get("voice") or not c.category or c.permissions_for(g.default_role).view_channel:
                    continue
                candidate=g.get_member(int(z["u"]))
                if not candidate or not candidate.permissions_in(c).view_channel:
                    continue
                name="Собеседование "+key
                room=next((v for v in c.category.voice_channels if v.name==name and v.permissions_for(g.default_role).view_channel is False),None)
                if not room:
                    permissions=c.overwrites
                    for member in (candidate,g.me):
                        allow=c.overwrites_for(member)
                        allow.update(view_channel=True,connect=True,speak=True)
                        permissions[member]=allow
                    room=await g.create_voice_channel(name,category=c.category,overwrites=permissions,reason="Bunker74:ticket")
                z.update(voice=room.id,signal="Собеседование")
                b.db.save()
                await c.send("Собеседование · "+room.mention)
    for k,e in list(s["events"].items()):
        if e["type"]=="Антирейд" and not e["closed"] and p["repeat"] and not e.get("repeated") and t>=e["start"]+p["repeat"]*60 and t<e["end"]:
            if await send(b,g,"сборы",f"🚨 Повторная тревога №{k} · Готовы {len(e.get('ready9',{}))} · Зайдите в «Рейд»."):
                e["repeated"]=True
                b.db.save()
    if p["servers"] and t>=s.get("monitor_due",0):
        s["monitor_due"]=t+300
        await monitor(b,g,p["servers"].split())

async def depart(b,g,uid):
    if not g:
        return
    touched=False
    for row in b.s.get("object_access",{}).values():
        if str(uid) in row["users"]:
            row["users"].remove(str(uid))
            touched=True
    if touched:
        b.s["safe_rev"]=b.s.get("safe_rev",0)+1
        b.db.save()
    if touched or any(str(who)==str(uid) for who,_ in b.s.get("safe_history",[])):
        await health.alert(b,g,"Сейф",f"Участник {uid} покинул сервер.","Смените коды на игровых замках и в /codes.")
