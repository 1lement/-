"""Operational checks shared by bot and panel."""
import asyncio, time, sqlite3, os, shutil, hashlib, logging
from pathlib import Path
from collections import OrderedDict,deque
from contextlib import closing
from aiohttp import web

buckets=OrderedDict()
def limit(request,session):
    key=(session or request.remote or "proxy",request.method)
    now=time.monotonic()
    hits=buckets.setdefault(key,deque())
    buckets.move_to_end(key)
    if len(buckets)>4096:
        buckets.popitem(last=False)
    while hits and hits[0]<now-60:
        hits.popleft()
    if len(hits)>=(90 if session else 600):
        raise web.HTTPTooManyRequests(headers={"Retry-After":"60"})
    hits.append(now)

def backup(root):
    folder=root/'backups'/'panel'
    folder.mkdir(parents=True,exist_ok=True)
    stamp=time.strftime('%Y%m%d')
    dest=folder/(stamp+'.db')
    if dest.exists():
        return
    tmp=dest.with_suffix('.tmp')
    with closing(sqlite3.connect(root/'bunker-access.db')) as src,closing(sqlite3.connect(tmp)) as target:
        src.backup(target)
        target.execute('DELETE FROM browsers')
        target.commit()
        target.execute('VACUUM')
        if target.execute('PRAGMA quick_check').fetchone()[0]!='ok':
            raise RuntimeError("Ошибка проверки копии")
    if (root/'bunker-releases.json').exists():
        shutil.copyfile(root/'bunker-releases.json',dest.with_suffix('.json'))
    os.replace(tmp,dest)
    for old in sorted(folder.glob('????????.db'))[:-14]:
        old.unlink()
        old.with_suffix('.json').unlink(missing_ok=True)

def metrics():
    usage=shutil.disk_usage('data')
    try:
        import resource
        ram=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
    except (ImportError,AttributeError):
        ram=None
    current_ram=None
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                current_ram=round(int(line.split()[1])/1024,1)
                break
    except (OSError,ValueError,IndexError):
        pass
    access_db=Path("data/bunker-access.db")
    return dict(ram=ram,current_ram=current_ram,access_size=round(access_db.stat().st_size/2**20,2) if access_db.exists() else None,
        load=round(os.getloadavg()[0],2) if hasattr(os,'getloadavg') else None,
        free=round(usage.free/2**30,2),size=round(sum(p.stat().st_size for p in Path('data').rglob('*.db') if 'backups' not in p.parts)/2**20,2))
