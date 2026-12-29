"""Offline restore of a trusted local BUNKER guild backup. Preview by default."""
import argparse
import json
import os
import shutil
import sqlite3
import tempfile
import time
import zipfile
from contextlib import closing
from pathlib import Path


FILES=('bunker7.db','journal.db')


def verify(folder,gid,marked=False):
    for name in FILES:
        path=folder/name
        if path.is_symlink() or not path.is_file():
            raise ValueError('Нет обычного файла '+name)
        if any(Path(str(path)+suffix).exists() for suffix in ('-wal','-shm','-journal')):
            raise ValueError('Обнаружен служебный файл SQLite. Сначала штатно остановите приложение и закройте базы.')
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as c:
            c.execute('PRAGMA trusted_schema=OFF')
            if c.execute('PRAGMA quick_check').fetchone()!=('ok',):
                raise ValueError('Ошибка проверки '+name)
            if name=='bunker7.db':
                row=c.execute('SELECT value FROM bunker7 WHERE id=1').fetchone()
                state=json.loads(row[0]) if row else {}
                if state.get('guild')!=gid:
                    raise ValueError('База другого сервера')
                if not all(isinstance(state.get(k),dict) for k in ('users','roles','channels','events')):
                    raise ValueError('Неполная структура сервера')
            else:
                if c.execute('SELECT 1 FROM ops8 WHERE gid!=? LIMIT 1',(gid,)).fetchone():
                    raise ValueError('Журнал другого сервера')
                if marked and c.execute('SELECT gid FROM backup_identity11').fetchall()!=[(gid,)]:
                    raise ValueError('Неверная привязка журнала')
    return {key:len(state[key]) for key in ('users','roles','channels','events')}


def mark(path,gid):
    with closing(sqlite3.connect(path)) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS backup_identity11(gid INTEGER)')
        c.execute('DELETE FROM backup_identity11')
        c.execute('INSERT INTO backup_identity11 VALUES(?)',(gid,))


def restore(folder,archive,gid,confirm=None):
    folder=Path(folder).resolve()
    if not 0<gid<2**63 or confirm is not None and confirm!=str(gid):
        raise ValueError('Подтверждение должно совпадать с Discord ID')
    current=verify(folder,gid)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage=Path(temp)
        with zipfile.ZipFile(archive) as z:
            if sorted(z.namelist())!=sorted(FILES):
                raise ValueError('Нужен архив двух баз одного сервера')
            need=sum(z.getinfo(n).file_size+(folder/n).stat().st_size*2 for n in FILES)
            if need+(folder/'journal.db').stat().st_size+16*1024**2>shutil.disk_usage(folder).free:
                raise ValueError('Недостаточно места для восстановления и отката')
            for name in FILES:
                with z.open(name) as src,(stage/name).open('xb') as dst:
                    shutil.copyfileobj(src,dst)
        incoming=verify(stage,gid,True)
        print('Сервер',gid,'· текущие данные',current,'· данные копии',incoming)
        if confirm is None:
            print('Предпросмотр. Файлы сервера не изменены.')
            return
        rollback=folder/'rollback11'
        rollback.mkdir(exist_ok=True,mode=0o700)
        backup=rollback/f'Before-{time.time_ns()}.zip'
        with zipfile.ZipFile(backup,'x',zipfile.ZIP_DEFLATED) as z:
            for name in FILES:
                old=stage/('old-'+name)
                shutil.copy2(folder/name,old)
                if name=='journal.db':
                    # Preserve the original bytes for immediate rollback.
                    old=Path(shutil.copy2(old,stage/'marked-journal.db'))
                    mark(old,gid)
                z.write(old,name)
        with zipfile.ZipFile(backup) as z:
            if z.testzip():
                raise ValueError('Проверка отката не пройдена')
        print('Копия для отката',backup,flush=True)
        replaced=[]
        try:
            for name in FILES:
                os.chmod(stage/name,0o600)
                os.replace(stage/name,folder/name)
                replaced.append(name)
            verify(folder,gid,True)
        except BaseException:
            for name in reversed(replaced):
                os.replace(stage/('old-'+name),folder/name)
            raise
        return backup


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Восстановление только при остановленном боте')
    parser.add_argument('folder',type=Path)
    parser.add_argument('archive',type=Path)
    parser.add_argument('guild',type=int)
    parser.add_argument('--confirm-stopped',metavar='GUILD_ID')
    args=parser.parse_args()
    try:
        restore(args.folder,args.archive,args.guild,args.confirm_stopped)
    except (ValueError,OSError,sqlite3.Error,zipfile.BadZipFile) as exc:
        parser.exit(1,'Восстановление остановлено. '+str(exc)+'\n')
