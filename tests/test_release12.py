import asyncio
import os
from pathlib import Path
from unittest.mock import patch, AsyncMock, Mock

from core.process_lock import exclusive
import main
import watchdog


def test_exclusion(tmp_path):
    lock = tmp_path / "process.lock"
    with exclusive(lock):
        try:
            with exclusive(lock):
                raise AssertionError("duplicate process")
        except RuntimeError:
            pass
    with exclusive(lock):
        pass


def test_no_credentials(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)
    with patch("sys.stdin", None):
        assert watchdog.supervise() == 2
    assert not Path("data/crash.log").exists()


def test_shutdown():
    async def exercise():
        loop = asyncio.get_running_loop()
        proc = Mock(pid=42, returncode=None)
        finished = asyncio.Event()
        proc.wait = finished.wait
        runner = Mock(setup=AsyncMock(), cleanup=AsyncMock())
        with patch.object(main.web,"AppRunner",return_value=runner), \
             patch.object(main.web,"TCPSite",return_value=Mock(start=AsyncMock())), \
             patch.object(main,"frontend"), patch.object(main.portal,"domain_name"), \
             patch.object(asyncio,"create_subprocess_exec",return_value=proc), \
             patch.object(loop,"add_signal_handler",side_effect=lambda sig, cb: loop.call_soon(cb),create=True), \
             patch.object(loop,"remove_signal_handler",create=True), \
             patch.object(os,"killpg",side_effect=lambda pid,sig: finished.set(),create=True) as kill:
            await asyncio.wait_for(main.run("."), 2)
            kill.assert_called_once_with(42,main.signal.SIGTERM)
            runner.cleanup.assert_awaited_once()
            assert not [t for t in asyncio.all_tasks() if t != asyncio.current_task()]
    asyncio.run(exercise())
