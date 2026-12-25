from __future__ import annotations

import socket

import pytest

from untried.network import (
    UntriedNetworkBlockedError,
    install_network_guard,
    uninstall_network_guard,
)


def test_network_guard_blocks_inet_connect_and_allows_unix_socketpair() -> None:
    install_network_guard()
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            with pytest.raises(UntriedNetworkBlockedError, match="blocked by untried"):
                sock.connect(("127.0.0.1", 80))
        finally:
            sock.close()

        with pytest.raises(UntriedNetworkBlockedError, match="blocked by untried"):
            socket.create_connection(("example.com", 443), timeout=1.0)

        # AF_UNIX socketpair (used by asyncio / pytest internals) must continue working.
        a, b = socket.socketpair()
        try:
            a.sendall(b"ok")
            assert b.recv(2) == b"ok"
        finally:
            a.close()
            b.close()
    finally:
        uninstall_network_guard()
