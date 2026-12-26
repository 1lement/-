import logging, sys
from core.preflight import validate
import asyncio, importlib, os
from core.host import package


async def main():
    from tests.isolation import run

    await run()
    from tests import public_check
    await public_check.run()
    for part in ("suite", "integration"):
        package(part)
        test = importlib.import_module("clan_" + part + ".tests." + part)
        await test.run()


if __name__ == "__main__":
    try:
        validate(require_owner=False)
        logging.disable(logging.WARNING)
        asyncio.run(main())
    except (ValueError, OSError, KeyError) as exc:
        sys.exit("Ошибка проверки. " + str(exc))
