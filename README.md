# BUNKER V2 · PC · 04

Запуск Windows через INSTALL-PC.bat и START-PC.bat. Подробности в START-PC.md.

# BUNKER V2 · этап 04

Начните с [SETUP.md](SETUP.md). В нём актуальные шаги установки и обновления.

Настройка ролей, матрица и проверка доступа описаны в [ROLES.md](ROLES.md). Сборка содержит также файлы запуска для ПК. Для обновления сохраняйте свои данные и конфигурацию отдельно.

## Исходная версия 5.7 · запуск на BotHost

Сборка под хостинг [bothost.ru](https://bothost.ru/). Включает Discord-бота с изоляцией по гильдиям, веб-панель управления, супервизор с автоперезапуском и резервное копирование SQLite.

## Структура

```
bot-main/
├── bot.py              # Точка входа Discord-бота (core.host.run)
├── main.py             # Веб-панель (aiohttp) + прокси к боту через UNIX-сокет
├── watchdog.py         # Супервизор: автоперезапуск, бэкапы, pulse-контроль
├── install.py          # Первый запуск / установка гильдии
├── migrate.py          # Миграции схемы БД
├── manifest.json       # Конфиг модулей, команд и прав доступа
├── requirements.txt    # Зависимости Python
├── .env.example        # Пример переменных окружения (копируйте в .env или панель bothost.ru)
├── legacy.json         # Список устаревших скриптов для архивации
├── PANEL.txt           # Руководство по веб-панели
├── START-HERE.txt      # Быстрый старт
├── START-5.7.txt       # Описание версии 5.7
├── SUPPORT.md          # Поддержка и контакты
├── UPDATE.txt          # Инструкция по обновлению
├── VAULT.txt           # Информация о хранилище ключей
├── test_bot.py         # Тест бота
├── test_vault.py       # Тест хранилища
├── bunker_ui/          # Фронтенд веб-панели (HTML, JS, CSS, Three.js)
├── core/               # Ядро: доступ, двигатель, хост, журнал,健k и т.д.
├── cogs/               # Коги Discord: поддержка, модерация, музыка, события и др.
├── tests/              # Набор тестов (suite, integration, isolation и др.)
└── tools/              # Вспомогательные инструменты
```

## Переменные окружения

Задайте в панели bothost.ru (или создайте `.env` из `.env.example`):

| Переменная | Описание | Обязательная |
|------------|----------|--------------|
| `DISCORD_TOKEN` | Токен бота из Discord Developer Portal | Да |
| `BUNKER_KEY` | Ключ Fernet для шифрования Steam-ключей | Да |
| `PORT` | Порт веб-панели (по умолчанию 8080) | Нет |
| `PUBLIC_DOMAIN` | Публичный домен веб-панели (без `https://`) | Да |
| `DISCORD_CLIENT_ID` | ID OAuth2 приложения Discord | Да |
| `DISCORD_CLIENT_SECRET` | Секрет OAuth2 приложения Discord | Да |
| `BUNKER_DEVELOPER_ID` | Ваш Discord ID (права разработчика) | Да |
| `SHOW_STAFF_ONLINE` | `1` — показывать онлайн сотрудников | Нет |

> **⚠️ Безопасность:** не коммитьте `.env` в репозиторий. Токены и ключи вводите только в панели bothost.ru.

## Подготовка Discord Developer Portal

1. Перейдите на [https://discord.com/developers/applications](https://discord.com/developers/applications).
2. Создайте приложение → вкладка **Bot**.
3. Включите интенты:
   - ✅ Server Members Intent
   - ✅ Message Content Intent
   - ✅ Presence Intent
4. Включите:
   - ✅ Public Bot
   - ✅ Guild Install
5. Скопируйте **Bot Token** → `DISCORD_TOKEN`.
6. Перейдите во вкладку **OAuth2 → General**:
   - Скопируйте **Client ID** → `DISCORD_CLIENT_ID`.
   - Скопируйте **Client Secret** → `DISCORD_CLIENT_SECRET`.
7. Перейдите во вкладку **OAuth2 → Redirects**:
   - Добавьте: `https://<PUBLIC_DOMAIN>/oauth/callback`
8. Перейдите во вкладку **Bot → Install Link**, выберите 권한 (permissions) и добавьте бота на сервер.

## Развёртывание на bothost.ru

### 1. Загрузите архив
Загрузите архив `bot-main` через панель управления bothost.ru или через Git.

### 2. Задайте переменные окружения
В панели bothost.ru укажите все переменные из таблицы выше.

### 3. Установите зависимости
```bash
pip install -r requirements.txt
```

### 4. Первый запуск
```bash
python -u main.py
```

### 5. Настройка в Discord
На сервере, где добавлен бот, выполните команды:
1. `/setup` — первичная настройка гильдии.
2. `/diag` — диагностика состояния.
3. `/settings` → настройка Steam Web API (опционально).
4. `/backup` — создание первой резервной копии.

### 6. Веб-панель
Откройте в браузере:
```
https://<PUBLIC_DOMAIN>/panel
```

Авторизуйтесь через Discord, выберите свою гильдию и управляйте настройками через веб-интерфейс.

## Как работает архитектура

- `bot.py` → `core/host.py` — Discord-шлюз. На каждую гильдию создаётся изолированный контекст `clan_<gid>` с own kog'ами и своей SQLite-БД в `data/servers/<gid>/`.
- `main.py` — веб-сервер `aiohttp` на `0.0.0.0:8080`, проксирует API-запросы к боту через UNIX-сокет `bot.sock`.
- `watchdog.py` — супервизор: запускает `bot.py`, следит за `data/pulse` (heartbeat), при зависании более 90 секунд перезапускает бота. Делает бэкапы `data/backups/startup-*.zip` каждые 3 цикла.
- `core/preflight.py` — валидация при старте: проверяет `manifest.json`, компилирует все `.py`, проверяет наличие ассетов (`assets/0.gif`, `assets/font.ttf`, `branding/`).

## Тестирование

```bash
python -m pytest tests/
# или запуск набора тестов проекта
python tests/suite.py
```

## Обновление

См. `UPDATE.txt` и `PANEL.txt` для деталей обновления с версии 4.0/5.0 на 5.7.

## Поддержка

См. `SUPPORT.md`. В Discord используйте команды `/support`, `/guide`, `/help`.

## Лицензия

См. `LICENSE` и файлы лицензий в `bunker_ui/` (Three.js, шрифты и др.).
