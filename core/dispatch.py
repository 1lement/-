"""Bounded FIFO admission, one request at a time for bulk changes."""

import asyncio, time
import discord

lock = asyncio.Lock()
pending = 0
delay = 0.4
next_call = 0.0


async def send(fn, *args, **kwargs):
    global pending, next_call
    if pending >= 100:
        raise ValueError("Очередь заполнена. Проверьте результат через минуту.")

    pending += 1
    try:
        async with lock:
            await asyncio.sleep(max(0, next_call - time.monotonic()))
            try:
                return await fn(*args, **kwargs)
            except discord.HTTPException as exc:
                if exc.status != 429:
                    raise
                await asyncio.sleep(
                    max(1, float(exc.response.headers.get("Retry-After", "3")))
                )
                return await fn(*args, **kwargs)
            finally:
                next_call = time.monotonic() + delay
    finally:
        pending -= 1
