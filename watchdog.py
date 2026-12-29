"""Supervisor for the whole gateway, independent startup backups."""

import subprocess, sys, time, os, datetime
from pathlib import Path
from core.preflight import validate, snapshot, retire


def main():
    os.chdir(Path(__file__).resolve().parent)
    Path("data").mkdir(exist_ok=True)
    from core.process_lock import exclusive
    with exclusive("data/supervisor.lock"):
        return supervise()


def supervise():
    if not os.getenv("DISCORD_TOKEN","").strip() and not Path("data/token.txt").is_file() and (not sys.stdin or not sys.stdin.isatty()):
        print("Задайте DISCORD_TOKEN перед запуском без терминала.")
        return 2
    validate(require_owner=False)
    retire()
    marker = Path("data/pulse")
    recent = []
    while True:
        snapshot()
        started = time.time()
        child = subprocess.Popen([sys.executable, "-X", "utf8", "-B", "bot.py"])
        try:
            while child.poll() is None:
                time.sleep(3)
                if not marker.exists() or marker.stat().st_mtime < started:
                    continue
                if time.time() - marker.stat().st_mtime > 90:
                    child.terminate()
                    try:
                        child.wait(timeout=12)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()
                    reason = "Нет пульса процесса более 90 секунд."
                    break
            else:
                if child.returncode in (0, 2):
                    return child.returncode
                reason = "Процесс завершился с кодом " + str(child.returncode)
        except KeyboardInterrupt:
            if child.poll() is None:
                child.terminate()
            return 0
        with open("data/crash.log", "a", encoding="utf8") as f:
            print(datetime.datetime.now().isoformat(), reason, file=f)
        Path("data/restarted").write_text(reason, encoding="utf8")
        recent = [t for t in recent if time.time() - t < 600] + [time.time()]
        if len(recent) >= 3:
            print("Три сбоя за 10 минут. Проверьте data/crash.log. На ПК запустите DIAGNOSTICS.bat.")
            return 1
        time.sleep(5)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit("Запуск остановлен. " + str(exc))
