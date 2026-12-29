import secrets, time, traceback, logging


def record(b, i, k, exc):
    code = "#ERR-" + secrets.token_hex(4).upper()
    try:
        sql = b.journal.sql
        sql.execute(
            "CREATE TABLE IF NOT EXISTS errors(code TEXT PRIMARY KEY, ts INTEGER, actor INTEGER, operation TEXT, detail TEXT)"
        )
        sql.execute("DELETE FROM errors WHERE ts<?", (time.time() - 14 * 86400,))
        sql.execute("CREATE INDEX IF NOT EXISTS errors_time11 ON errors(ts)")
        detail = (
            type(exc).__name__ + " • " + str(exc)[:400]
            if isinstance(exc, ValueError)
            else type(exc).__name__ + " • " + str(getattr(exc, "status", ""))
        )
        sql.execute(
            "INSERT INTO errors VALUES(?,?,?,?,?)",
            (code, int(time.time()), i.user.id, k, detail),
        )
        logging.warning(
            "%s %s %s %s", code, k, detail, traceback.extract_tb(exc.__traceback__)[-6:]
        )
    except Exception:
        logging.exception("Не сохранён инцидент %s", code)
    return code
