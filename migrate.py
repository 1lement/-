if __name__ == "__main__" and not __package__:
    from core.host import package

    package("migration")
    __package__ = "clan_migration"
"""Optional one-time read-only import of a Bunker 5 database."""

from .core.engine import *
from .core.layout import base, jobs


def migrate(src, target):
    if target.exists():
        raise ValueError("Уже есть bunker7.db. Импорт возможен только до запуска.")
    if not src.is_file():
        raise ValueError("Поместите копию старой базы в data/bunker2.db.")
    old = sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True)

    def get(k, default=None):
        row = old.execute("select v from config where k=?", (k,)).fetchone()
        return json.loads(row[0]) if row else default

    guild = get("guild")
    if not guild:
        raise ValueError("Нет привязки к Discord серверу")
    tmp = target.with_suffix(".import")
    if tmp.exists():
        raise ValueError("Проверьте незавершённый импорт")
    db = Store(tmp)
    s = db.s
    s["guild"] = guild
    for name in base + jobs:
        if get("r" + name):
            s["roles"][name] = get("r" + name)
    stamp = s["season"]
    stamp = get("manual:" + stamp, stamp)
    r = get("rates", [3, 1])
    for k, v in old.execute("select k,v from config where k like 'p:%'"):
        prefix, period, u = k.split(":")
        if not u.isdigit():
            continue
        stats = json.loads(v) + [0] * 7
        p = db.user(u)
        p["scrap"] = max(p["scrap"], stats[5]) if period != str(stamp) else stats[5]
        p["rep"] = max(p["rep"], stats[6])
        if period == str(stamp):
            p.update(
                bp=stats[0] // 10 * r[0] + stats[2] // 5 * r[1] + stats[4],
                sec=stats[0] * 60,
                raids=stats[3],
            )
    old.close()
    db.save()
    db.db.close()
    tmp.rename(target)


if __name__ == "__main__":
    migrate(Path("data/bunker2.db"), Path("data/bunker7.db"))
    print("Импорт завершён")


def upgrade(b, schema):
    """In-place compatibility for pre-manifest guild state, retaining IDs."""
    s = b.s
    if s.get("schema", 1) > schema:
        raise ValueError("Для этой базы требуется более новая схема.")
    if s.get("schema") == schema:
        return
    if s.get("guild"):
        b.db.backup(str(b.folder / "before-schema.db"))
    s["schema"] = schema
    s.setdefault("external_roles", [])
    s.setdefault("preserved", [])
    for row in s.get("panels", {}).values():
        row.update(sig="", pin_checked=False)
    b.db.save()
