"""Sensitivity classification and redaction for secrets, URLs, and hostnames."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable

REDACTED = "<redacted>"

_SECRET_TOKENS: frozenset[str] = frozenset(
    {
        "SECRET",
        "TOKEN",
        "PASSWORD",
        "PASSWD",
        "PWD",
        "PASS",
        "CREDENTIAL",
        "CREDENTIALS",
        "CRED",
        "AUTH",
        "APIKEY",
        "PRIVATE",
        "CERT",
        "CERTIFICATE",
        "SIGNATURE",
        "SIGNING",
        "JWT",
        "COOKIE",
        "CSRF",
        "PEPPER",
        "SALT",
        "HMAC",
        "CIPHER",
        "PASSPHRASE",
        "OAUTH",
        "BEARER",
        "PAT",
        "KEYRING",
        "KEY",
    }
)

_URL_HOST_TOKENS: frozenset[str] = frozenset(
    {
        "URL",
        "URI",
        "ENDPOINT",
        "HOST",
        "HOSTNAME",
        "SERVER",
        "BROKER",
        "PROXY",
        "WEBHOOK",
        "ORIGIN",
        "DOMAIN",
        "DSN",
        "ADDR",
        "ADDRESS",
        "CONN",
        "CONNECTION",
        "SOCK",
        "SOCKET",
        "IP",
        "BIND",
        "DATABASE",
    }
)

_TOKEN_SPLIT_RE = re.compile(r"[^A-Za-z0-9]+|(?<=[a-z0-9])(?=[A-Z])")
_URL_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://\S+")
_SECRET_PREFIXES: tuple[str, ...] = (
    "ghp_",
    "gho_",
    "ghu_",
    "ghs_",
    "ghr_",
    "github_pat_",
    "sk-",
    "sk_live_",
    "sk_test_",
    "pk_live_",
    "pk_test_",
    "rk_live_",
    "rk_test_",
    "AKIA",
    "ASIA",
    "xoxb-",
    "xoxp-",
    "xoxa-",
    "xoxs-",
    "AIza",
    "ya29.",
    "-----BEGIN ",
    "Bearer ",
    "Basic ",
)
_JWT_RE = re.compile(r"^eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")
_CREDS_AT_HOST_RE = re.compile(r"^[^\s:@/]+:[^\s@/]+@[^\s/]+")
_HOST_TLDS = (
    "com|net|org|io|dev|app|ai|cloud|local|internal|lan|corp|edu|gov|"
    "co|uk|de|fr|jp|in|au|ca|us|info|biz|me|xyz|tech|services|site|online"
)
_FQDN_RE = re.compile(
    rf"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{{0,61}}[a-zA-Z0-9])?\.)+(?:{_HOST_TLDS})(?::\d{{1,5}})?$",
    re.IGNORECASE,
)
_LOCALHOST_PORT_RE = re.compile(r"^localhost(?::\d{1,5})?$", re.IGNORECASE)


def _name_tokens(name: str) -> list[str]:
    return [tok.upper() for tok in _TOKEN_SPLIT_RE.split(name) if tok]


def _classify_name(name: str) -> str | None:
    tokens = set(_name_tokens(name))
    if tokens & _SECRET_TOKENS:
        return "name looks like a secret or credential"
    if tokens & _URL_HOST_TOKENS:
        return "name looks like a URL or hostname"
    return None


def _is_ip_or_ip_port(value: str) -> bool:
    candidate = value
    if candidate.startswith("[") and "]:" in candidate:
        host, _, port = candidate[1:].partition("]:")
        if not port.isdigit():
            return False
        candidate = host
    elif candidate.count(":") == 1:
        host, _, port = candidate.partition(":")
        if port.isdigit():
            candidate = host
    try:
        ipaddress.ip_address(candidate)
    except ValueError:
        return False
    return True


def _classify_value(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    if _URL_SCHEME_RE.match(stripped):
        return "value looks like a URL"
    if stripped.startswith(_SECRET_PREFIXES) or _JWT_RE.match(stripped):
        return "value looks like a secret or token"
    if _CREDS_AT_HOST_RE.match(stripped):
        return "value looks like credentials with a host"
    if (
        _is_ip_or_ip_port(stripped)
        or _LOCALHOST_PORT_RE.match(stripped)
        or _FQDN_RE.match(stripped)
    ):
        return "value looks like a hostname or IP address"
    return None


def is_sensitive_name(name: str) -> bool:
    """Return True if an environment variable name looks like a secret, URL, or hostname."""
    return _classify_name(name) is not None


def is_sensitive_value(value: str | None) -> bool:
    """Return True if a value looks like a secret, token, URL, or hostname."""
    return _classify_value(value) is not None


def classify_sensitivity(name: str, values: Iterable[str | None] = ()) -> str | None:
    """Return a short sensitivity reason if either the name or any value is sensitive."""
    name_reason = _classify_name(name)
    if name_reason is not None:
        return name_reason
    for value in values:
        val_reason = _classify_value(value)
        if val_reason is not None:
            return val_reason
    return None


def sanitize_value(name: str, value: str | None) -> tuple[str | None, str | None]:
    """Redact a value in memory if the setting name or value is sensitive.

    Returns ``(safe_value, sensitivity_reason)``. When ``value`` is ``None``,
    the returned value remains ``None`` while still returning any name-based
    sensitivity reason.
    """
    reason = classify_sensitivity(name, (value,))
    if reason is not None:
        return (None if value is None else REDACTED), reason
    return value, None
