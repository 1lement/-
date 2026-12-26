"""Loopback console. A random local dashboard key is generated for each process."""

import asyncio, logging, sys, threading
from . import dashboard


async def terminal(host, queue):
    active = None
    while True:
        parts = (await queue.get()).split()
        if not parts:
            continue
        try:
            cmd = parts[0]
            if cmd == "status":
                print(
                    "Серверы",
                    [
                        (gid, b.bot.guilds[0].name, len(b.db.online))
                        for gid, b in host.apps.items()
                    ],
                )
                continue
            if cmd == "use":
                active = int(parts[1])
                print("Выбран", host.apps[active].bot.guilds[0].name)
                continue
            b = host.apps[active]
            g = b.bot.guilds[0]
            if cmd == "backup":
                print(await b.health8.backup(b, g, None))
            elif cmd == "diag":
                print(*b.health8.inspect(b, g), sep="\n")
            elif cmd == "unlock_all":
                await b.bunker.radio_off(b, g)
                b.s["maintenance9"] = 0
                b.db.save()
                print("Радиодисциплина и техработы завершены. Наказания сохранены.")
            elif cmd == "reload":
                if (
                    parts[1] not in b.config["modules"]
                    or b.busy
                    or b.creating
                    or b.s.get("radio")
                ):
                    raise ValueError("Проверьте модуль и активные операции.")
                print("Перезапуск обработчиков сервера", active)
                async with host.gates[active]:
                    await host.detach(active)
                await host.load(g)
            else:
                print("status | use ID | diag | backup | unlock_all | reload module")
            b = host.apps[active]
            b.health8.log(b, g, "терминал", "Локальное управление", cmd)
        except Exception as exc:
            print("Команда не выполнена. Выберите сервер через use ID.", str(exc)[:150])


async def start(host):
    loop = asyncio.get_running_loop()
    q = asyncio.Queue()

    def reader():
        for line in sys.stdin:
            if loop.is_closed():
                break
            loop.call_soon_threadsafe(q.put_nowait, line)

    threading.Thread(target=reader, daemon=True).start()
    print("Консоль • status | use ID | diag | backup | unlock_all | reload module")
    if not sys.stdin.isatty():
        return
    try:
        host.web = await dashboard.start(host)
    except OSError:
        logging.exception("Порт локальной панели занят")
    await terminal(host, q)
