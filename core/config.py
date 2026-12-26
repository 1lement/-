"""Централизованная конфигурация BUNKER Bot 5.7.

Все переменные окружения читаются здесь один раз. Остальные модули могут
импортировать значения из этого файла, а не вызывать os.getenv напрямую.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    if os.getenv("BUNKER_PC_ISOLATED") != "1":
        load_dotenv()
except ImportError:
    pass


def _get(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


# Discord
DISCORD_TOKEN: str = _get("DISCORD_TOKEN") or _get("BOT_TOKEN", "")
DISCORD_CLIENT_ID: str = _get("DISCORD_CLIENT_ID", "")
DISCORD_CLIENT_SECRET: str = _get("DISCORD_CLIENT_SECRET", "")

# Безопасность / шифрование
BUNKER_KEY: str = _get("BUNKER_KEY", "")

# Веб-панель
PORT: int = int(_get("PORT", "8080") or "8080")
PUBLIC_DOMAIN: str = _get("PUBLIC_DOMAIN", "")
BUNKER_SOCKET: str = _get("BUNKER_SOCKET", "")

# Права
BUNKER_DEVELOPER_ID: str = _get("BUNKER_DEVELOPER_ID", "")

# Поведение
SHOW_STAFF_ONLINE: bool = _get("SHOW_STAFF_ONLINE", "1") == "1"

# Пути
ROOT: Path = Path(__file__).resolve().parents[1]
DATA_DIR: Path = (Path.cwd() if os.getenv("BUNKER_PC_ISOLATED") == "1" else ROOT) / "data"
SERVERS_DIR: Path = DATA_DIR / "servers"
VAULT_DIR: Path = DATA_DIR / "vault"
BACKUPS_DIR: Path = DATA_DIR / "backups"


def validate() -> list[str]:
    """Возвращает список проблем (пустой список = всё в порядке)."""
    problems: list[str] = []
    if not DISCORD_TOKEN:
        problems.append("DISCORD_TOKEN не задан")
    if not BUNKER_KEY:
        problems.append("BUNKER_KEY не задан")
    if not PUBLIC_DOMAIN:
        problems.append("PUBLIC_DOMAIN не задан (нужен для OAuth/HTTPS)")
    if not DISCORD_CLIENT_ID:
        problems.append("DISCORD_CLIENT_ID не задан")
    if not DISCORD_CLIENT_SECRET:
        problems.append("DISCORD_CLIENT_SECRET не задан")
    if not BUNKER_DEVELOPER_ID:
        problems.append("BUNKER_DEVELOPER_ID не задан")
    return problems
