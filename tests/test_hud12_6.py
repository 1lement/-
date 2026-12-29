"""Regressions for the hud12.6 state and operation checkpoints."""
from types import SimpleNamespace as N
from unittest.mock import Mock

import bunker_installation as policy
from aiohttp.test_utils import TestClient, TestServer
from aiohttp import web
import bunker_web as panel


def test_operation_ledger_survives_restart():
    b = N(s={}, db=Mock())
    operation = policy.begin_operation(
        b, "fresh", 42, {"target": None, "selected": ["hq", "events"]}
    )
    assert operation["status"] == "running"
    assert policy.latest_operation(b.s)["id"] == operation["id"]

    policy.update_operation(b, operation["id"], step="create_structure")
    assert policy.latest_operation(b.s)["step"] == "create_structure"
    assert policy.latest_operation(b.s)["selected"] == ["hq", "events"]

    assert policy.recover_operations(b.s)
    recovered = policy.latest_operation(b.s)
    assert recovered["status"] == "interrupted"
    assert recovered["step"] == "restart"


def test_completed_operation_is_not_recovered():
    b = N(s={}, db=Mock())
    operation = policy.begin_operation(b, "settings", 7, {"target": "security"})
    policy.update_operation(b, operation["id"], status="complete", step="complete")
    assert not policy.recover_operations(b.s)
    assert policy.latest_operation(b.s)["status"] == "complete"


def test_api_error_catalog_exposes_stable_code():
    async def probe():
        app = web.Application()
        panel.mount(app, N(is_ready=lambda: True, apps={}), "test.invalid")
        async with TestClient(TestServer(app)) as client:
            response = await client.get("/api/state")
            assert response.status == 401
            assert response.headers["X-Bunker-Error-Code"] == "auth_required"
            assert len(response.headers["X-Bunker-Request-ID"]) == 8
            payload = await response.json()
            assert payload["error"]["code"] == "auth_required"
            assert payload["error"]["status"] == 401

    import asyncio

    asyncio.run(probe())
