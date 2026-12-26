import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import partial
pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix="gif")
slots=asyncio.Semaphore(3)
async def render(fn,*args,**kwargs):
    async with slots:
        return await asyncio.get_running_loop().run_in_executor(pool,partial(fn,*args,**kwargs))
