"""Public media is limited to the three fixed filenames and an optional HTTPS source."""
import html
import os
import re
from pathlib import Path
from urllib.parse import urlsplit
from aiohttp import web

ROOT = Path(__file__).parent / "static" / "video"
FILES = ("rust-bg.webm", "rust-bg.mp4", "demo.mp4")
UI = {"hud.css", "hud.js", "roster.js", "structure.js", "assistant.js", "media.js"}


def local(name):
    file = ROOT / name
    return name in FILES and file.is_file() and not file.is_symlink()


async def video(request):
    name = request.match_info["file"]
    if not local(name):
        raise web.HTTPNotFound()
    return web.FileResponse(ROOT / name, headers={"X-Content-Type-Options": "nosniff"})


def page(assets, headers):
    url = os.getenv("DEMO_VIDEO_URL", "").strip()
    allowed = ""
    if re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?/[^\s\\]+", url):
        allowed = " https://" + urlsplit(url).netloc
    else:
        url = ""
    policy = headers["Content-Security-Policy"] + "; media-src 'self'" + allowed
    files = " ".join("/static/video/" + n for n in FILES if local(n))
    body = (assets / "index.html").read_text(encoding="utf-8")
    body = body.replace("{{video_files}}", files).replace("{{demo_url}}", html.escape(url, quote=True))
    return web.Response(text=body, content_type="text/html", headers={**headers, "Content-Security-Policy":policy})
