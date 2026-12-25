"""Python-level socket guard that blocks IPv4/IPv6 network access during trial runs.

Note on scope: this blocks Python's ``socket`` module (``connect``,
``connect_ex``, ``sendto``, ``create_connection``) for ``AF_INET`` and
``AF_INET6`` while leaving ``AF_UNIX`` sockets intact for Python/pytest
internals. It does NOT stop child subprocesses (e.g. ``curl``), native
extensions issuing OS ``connect(2)`` syscalls directly, or filesystem writes.
"""

from __future__ import annotations

import socket
from typing import Any

_INET_FAMILIES: frozenset[int] = frozenset({socket.AF_INET, socket.AF_INET6})


class UntriedNetworkBlockedError(RuntimeError):
    """Raised when code under trial attempts an IPv4/IPv6 socket operation."""


_ORIGINAL_CONNECT: Any = socket.socket.connect
_ORIGINAL_CONNECT_EX: Any = socket.socket.connect_ex
_ORIGINAL_SENDTO: Any = socket.socket.sendto
_ORIGINAL_CREATE_CONNECTION: Any = socket.create_connection
_INSTALLED = False


def _raise_blocked(address: Any) -> None:
    raise UntriedNetworkBlockedError(
        f"Network access to {address!r} blocked by untried (use --allow-network to disable)"
    )


def _guarded_connect(self: socket.socket, address: Any) -> Any:
    if self.family in _INET_FAMILIES:
        _raise_blocked(address)
    return _ORIGINAL_CONNECT(self, address)


def _guarded_connect_ex(self: socket.socket, address: Any) -> Any:
    if self.family in _INET_FAMILIES:
        _raise_blocked(address)
    return _ORIGINAL_CONNECT_EX(self, address)


def _guarded_sendto(self: socket.socket, *args: Any, **kwargs: Any) -> Any:
    if self.family in _INET_FAMILIES:
        address = args[-1] if args else kwargs.get("address")
        _raise_blocked(address)
    return _ORIGINAL_SENDTO(self, *args, **kwargs)


def _guarded_create_connection(address: Any, *args: Any, **kwargs: Any) -> Any:
    _raise_blocked(address)


def install_network_guard() -> None:
    """Install the IPv4/IPv6 Python socket guard idempotently."""
    global _INSTALLED
    if _INSTALLED:
        return
    sock_cls: Any = socket.socket
    sock_cls.connect = _guarded_connect
    sock_cls.connect_ex = _guarded_connect_ex
    sock_cls.sendto = _guarded_sendto
    socket.create_connection = _guarded_create_connection
    _INSTALLED = True


def uninstall_network_guard() -> None:
    """Restore the original socket methods."""
    global _INSTALLED
    if not _INSTALLED:
        return
    sock_cls: Any = socket.socket
    sock_cls.connect = _ORIGINAL_CONNECT
    sock_cls.connect_ex = _ORIGINAL_CONNECT_EX
    sock_cls.sendto = _ORIGINAL_SENDTO
    socket.create_connection = _ORIGINAL_CREATE_CONNECTION
    _INSTALLED = False
