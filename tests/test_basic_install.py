import contextlib
import tempfile
from types import SimpleNamespace as N
from pathlib import Path
from unittest.mock import patch
import bunker_access as a


def test_install():
    with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), patch.object(a, "DB", None):
        first, new = N(id=11, name="First"), N(id=12, name="Second")
        a.initialize(N(guilds=[first]))
        assert a.plan(11)["name"] == "Basic"
        assert a.activate_basic(new) and a.allowed(12)
        assert set(a.plan(12)["disabled"]) == {"automation","cups","music","core"}
        a.set_plan("11", {"plan":"Pro"})
        for state in ("paused","revoked","pending","expired","active"):
            a.db().execute("UPDATE grants SET status=? WHERE gid='12'", (state,))
            assert not a.activate_basic(new)
            assert a.grant(12)["status"] == state
        assert not a.activate_basic(first) and a.plan(11)["name"] == "Pro"
        a.db().close()
    html=(Path(__file__).resolve().parents[1]/"bunker_ui/index.html").read_text(encoding="utf-8")
    assert 'id="basic-link" href="https://discord.com/oauth2/authorize?client_id=1583829982092726294"' in html
    assert 'id="pro-link" href="https://discord.gg/JG4DFsv2eX"' in html


if __name__ == "__main__":
    test_install()
