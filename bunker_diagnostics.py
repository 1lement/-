"""Read-only runtime observations for one guild, and a minimal worker probe."""
import math
import sqlite3
import time


LOOPS = {"tick":"Учёт", "update":"Обновление панелей", "services74":"Сервисы",
         "supervision":"Контроль сервера", "arena_loop":"Сетка турниров"}


def readable(conn):
    try:
        return conn.execute("SELECT count(*) FROM sqlite_master").fetchone() is not None
    except (AttributeError,sqlite3.Error):
        return False


def readiness(host,access):
    ready=bool(getattr(host,"is_ready",lambda:False)())
    try:
        database=ready and readable(access.db())
    except (sqlite3.Error,OSError):
        database=False
    return {"ready":ready and database,"discord":ready,"database":database if ready else None}


def runtime(b,g):
    s=b.s
    client=getattr(b,"bot",None)
    ping=getattr(client,"latency",None)
    connected=bool(getattr(client,"is_ready",lambda:False)()) and not getattr(g,"unavailable",False)
    stopped=[]
    for key,label in LOOPS.items():
        loop=getattr(b,key,None)
        if loop is not None and not loop.is_running():
            stopped.append(label)
    worker=getattr(getattr(b,"journal",None),"worker",None)
    if worker is not None and not worker.is_running():
        stopped.append("Журнал")
    now=int(time.time())
    retry=[key for key,p in s.get("panels",{}).items() if p.get("inactive_retry") and p.get("sig")!="inactive"]
    errors=dict(getattr(b,"task_errors",{}))
    synced=getattr(b,"last_sync",None)
    uptime=max(0,int(time.monotonic()-getattr(b,"started_at",time.monotonic())))
    age=now-synced if synced else uptime
    return dict(connected=connected, ping=round(ping*1000) if isinstance(ping,(int,float)) and math.isfinite(ping) else None,
                uptime=uptime,
                database=readable(getattr(getattr(b,"db",None),"db",None)),
                last_sync=synced,stale=bool(s.get("ready") and age>180 and not getattr(b,"busy",False)),
                stopped=stopped,errors=errors,retry=retry,
                pending=bool(s.get("module_pending") or s.get("pending04")),
                busy=bool(getattr(b,"busy",False)))


def report(b,g):
    r=runtime(b,g)
    rows=["✅ Discord подключён" if r["connected"] else "❌ Discord недоступен",
          "ℹ️ Время работы сервера в боте · %d мин" % (r["uptime"]//60)]
    if r["ping"] is not None:
        rows.append(f"ℹ️ Задержка Discord · {r['ping']} мс")
    if r["pending"]:
        rows.append("⚠️ Применение настроек не завершено. В разделе «Модули» повторите предпросмотр.")
    check=b.s.get("panel_check10")
    if check:
        rows.append("ℹ️ При установке проверено кнопок и списков · "+str(check["count"]))
    cup=b.s.get("cup") or {}
    for problem in (cup.get("fault"),cup.get("post_error"),b.s.get("cup_award_error")):
        if problem:
            rows.append("⚠️ Турниры · "+str(problem)[:240])
    if r["stale"]:
        rows.append("⚠️ Обновление панелей не завершалось более трёх минут.")
    rows.extend("❌ Остановлена задача · "+name for name in r["stopped"])
    rows.extend(f"⚠️ Ошибка задачи · {name} · {int(time.time())-ts} с назад"
                for name,ts in r["errors"].items())
    rows.extend("⚠️ Не подтверждено отключение панели · "+name for name in r["retry"])
    if not r["stopped"] and not r["errors"] and not r["stale"]:
        rows.append("✅ Фоновые задачи запущены")
    return rows
