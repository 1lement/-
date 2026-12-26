"""Checked startup, optional reversible archive of superseded scripts."""

from pathlib import Path
import os, sqlite3, json, shutil, time, tempfile, hashlib, zipfile


def validate(root=Path("."), require_owner=True):
    cfg = json.loads((root / "manifest.json").read_text(encoding="utf-8-sig"))
    if cfg.get("schema") != 2 or cfg["modules"]["system"]["enabled"] is not True:
        raise ValueError("Нужна схема 2 и включённый system.")
    for key, row in cfg["modules"].items():
        if type(row["enabled"]) is not bool:
            raise ValueError("Проверьте enabled у " + key)
    for name, c in cfg["commands"].items():
        if c["module"] not in cfg["modules"] or c["access"] not in (
            "OWNER",
            "LEADER",
            "OFFICER",
            "MEMBER",
            "GUEST",
        ):
            raise ValueError("Проверьте команду " + name)
    for name in (
        "full_setup",
        "factory_reset",
        "setup",
        "diag",
        "guide",
        "apply",
        "staff_roles",
        "journal",
    ):
        if name not in cfg["commands"]:
            raise ValueError("Нет записи для " + name)
    for folder in ("core", "cogs", "tests", "."):
        for path in (root / folder).glob("*.py"):
            compile(path.read_bytes(), str(path), "exec")
    for f in ("assets/0.gif", "assets/font.ttf", "branding"):
        if not (root / f).exists():
            print("Предупреждение • отсутствует", f)
    print(
        "OK • схема, модули, команды, синтаксис", "• владелец по Discord"
    )


def snapshot():
    root = Path("data")
    dest = Path("data/backups")
    dest.mkdir(exist_ok=True)
    files = [
        p
        for folder in [root, *list((root / "servers").glob("*"))]
        for p in (folder / "bunker7.db", folder / "journal.db")
        if p.is_file()
    ]
    if not files:
        return
    path = dest / f"startup-{time.time_ns()}.zip"
    with tempfile.TemporaryDirectory(dir=dest) as td:
        archive = Path(td) / "snapshot.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for j, path_db in enumerate(files):
                tmp = Path(td) / str(j)
                src = sqlite3.connect(path_db.resolve().as_uri() + "?mode=ro", uri=True)
                db = sqlite3.connect(tmp)
                try:
                    src.backup(db)
                    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                        raise ValueError(
                            "База требует восстановления. Запуск остановлен."
                        )
                finally:
                    src.close()
                    db.close()
                z.write(tmp, path_db.as_posix())
        with zipfile.ZipFile(archive) as z:
            if z.testzip():
                raise ValueError("Повреждение копии.")
        archive.replace(path)
    for old in sorted(dest.glob("startup-*.zip"))[:-3]:
        old.unlink()
    print("Копия", path)


def retire():
    known = json.loads(Path("legacy.json").read_text())
    for name, digest in known.items():
        p = Path(name)
        if (
            p.parent != Path(".")
            or p.suffix != ".py"
            or name
            in ("bot.py", "install.py", "migrate.py", "watchdog.py", "test_bot.py")
            or not p.is_file()
        ):
            continue
        if hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            print("Сохранена локальная правка", p)
            continue
        dest = Path("backups/legacy") / (p.name + ".bak")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            shutil.copy2(p, dest)
        if dest.read_bytes() == p.read_bytes():
            p.unlink()
