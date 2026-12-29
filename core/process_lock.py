"""One local process per role and data directory. Keep the handle open."""
import os
from contextlib import contextmanager


@contextmanager
def exclusive(path):
    with open(path, "a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(f"Не удалось занять {path}. Проверьте другой процесс и права.") from exc
        yield
