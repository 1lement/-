"""Verify the complete static release, including deployments without Discord."""
import asyncio
import contextlib
import re
import tempfile
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

import bunker_web as panel
from main import frontend


async def run():
    with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp):
        expected = panel.build_info()
        assert expected["complete"] and expected["ui_build"] == panel.BUILD_ID
        assert expected["mismatched"] == []
        assert len(expected["files"]) >= 15
        # A partial upload must never be reported as a complete release.
        with patch.object(panel, "UI_SHA256", dict(panel.UI_SHA256, **{"style.css": "incorrect"})):
            broken = panel.build_info()
            assert not broken["complete"] and "style.css" in broken["mismatched"]
        with patch.object(panel, "assets", Path(tmp) / "missing"):
            assert not panel.build_info()["complete"]
        with patch.object(panel.access, "web_metric"):
            async with TestClient(TestServer(frontend(tmp + '/offline.sock', 'bunker.test'))) as client:
                version = await client.get('/build-info')
                assert version.status == 200 and await version.json() == expected
                assert 'no-store' in version.headers['Cache-Control']
                page = await client.get('/')
                doc = await page.text()
                assert page.status == 200 and 'citadel-hero' in doc
                assert 'name="bunker-build" content="' + panel.BUILD_ID + '"' in doc
                for url in re.findall(r'(?:href|src)="(/ui/[^"?]+\?v=[^"]+)"', doc):
                    assert url.endswith('?v=' + panel.BUILD_ID)
                    asset = await client.get(url)
                    assert asset.status == 200, url
                    await asset.read()
                picture = await client.get('/ui/field-hero.png?v=' + panel.BUILD_ID)
                assert picture.status == 200 and (await picture.read()).startswith(b'\x89PNG')
                demo=await client.get('/demo')
                assert demo.status==200 and '/ui/demo-flow.js?v=' in await demo.text()
                assert (await client.get('/demo-classic')).status==200
                assert (await client.get('/ui/demo.html')).status == 404
                assert (await client.get('/ui/../bunker_access.py')).status == 404
    print('OK · Citadel release hashes, stale upload detection, versioned assets, offline public pages')


if __name__ == '__main__':
    asyncio.run(run())
