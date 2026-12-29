"""Repeat the frontend integration over loopback TCP where AF_UNIX is unavailable.

Only the transport is substituted. Run tests.test_front5 on Linux as well.
"""
import asyncio
import socket
from unittest.mock import patch
from aiohttp import web, TCPConnector
from yarl import URL
from tests import test_front5


def test_proxy_tcp():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1",0))
        port=listener.getsockname()[1]

    def connector(*,path,force_close):
        return TCPConnector(force_close=force_close)

    def endpoint(raw,**kwargs):
        return URL(raw,**kwargs).with_host("127.0.0.1").with_port(port)

    with patch("main.aiohttp.UnixConnector",connector),patch("main.URL",endpoint),patch.object(
            web,"UnixSite",lambda runner,path:web.TCPSite(runner,"127.0.0.1",port)):
        asyncio.run(test_front5.run())


if __name__=="__main__":
    test_proxy_tcp()
