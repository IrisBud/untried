from __future__ import annotations

import pytest

from untried.safety import (
    REDACTED,
    classify_sensitivity,
    is_sensitive_name,
    is_sensitive_value,
    sanitize_value,
)


@pytest.mark.parametrize(
    "name",
    [
        "STRIPE_API_KEY",
        "SECRET_KEY",
        "JWT_SECRET",
        "DB_PASSWORD",
        "AUTH_TOKEN",
        "GITHUB_TOKEN",
        "AWS_SECRET_ACCESS_KEY",
        "DATABASE_URL",
        "REDIS_URI",
        "API_ENDPOINT",
        "REDIS_HOST",
        "SMTP_HOSTNAME",
        "WEBHOOK_URL",
        "SENTRY_DSN",
        "PROXY_SERVER",
        "PRIVATE_CERT",
        "OAUTH_CLIENT_SECRET",
        "SESSION_COOKIE_SIGNING_KEY",
    ],
)
def test_sensitive_names_are_flagged(name: str) -> None:
    assert is_sensitive_name(name) is True
    assert classify_sensitivity(name) is not None


@pytest.mark.parametrize(
    "name",
    [
        "PAYMENT_MODE",
        "STORAGE_BACKEND",
        "CACHE_BACKEND",
        "LOG_LEVEL",
        "LOG_FORMAT",
        "FEATURE_NEW_CHECKOUT",
        "MAX_RETRIES",
        "ENABLE_METRICS",
        "ENVIRONMENT",
        "APP_ENV",
        "DEBUG",
        "OUTPUT_FORMAT",
    ],
)
def test_ordinary_setting_names_are_not_flagged(name: str) -> None:
    assert is_sensitive_name(name) is False
    assert classify_sensitivity(name, ["sandbox", "live"]) is None


@pytest.mark.parametrize(
    "value",
    [
        "https://api.stripe.com/v1",
        "http://localhost:8000",
        "postgres://user:pass@db.internal:5432/app",
        "redis://10.0.0.5:6379/0",
        "ghp_1234567890abcdef1234567890abcdef1234",
        "sk-proj-abc1234567890xyz",
        "sk_live_abc1234567890",
        "AKIAIOSFODNN7EXAMPLE",
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.sig",
        "-----BEGIN RSA PRIVATE KEY-----\nMIIE",
        "api.example.com",
        "db.prod.internal:5432",
        "192.168.1.50",
        "10.0.0.12:8080",
    ],
)
def test_sensitive_values_are_flagged(value: str) -> None:
    assert is_sensitive_value(value) is True
    assert classify_sensitivity("SOME_SETTING", [value]) is not None


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "sandbox",
        "live",
        "true",
        "false",
        "json",
        "text",
        "INFO",
        "30",
        "0.5",
        "us-east-1",
        "v1.2.3",
        "utf-8",
    ],
)
def test_ordinary_values_are_not_flagged(value: str | None) -> None:
    assert is_sensitive_value(value) is False


def test_sanitize_value_redacts_sensitive_name_and_value() -> None:
    val, reason = sanitize_value("STRIPE_API_KEY", "sandbox")
    assert val == REDACTED
    assert reason is not None

    val2, reason2 = sanitize_value("APP_TARGET", "https://prod.example.com")
    assert val2 == REDACTED
    assert reason2 is not None

    val3, reason3 = sanitize_value("PAYMENT_MODE", "sandbox")
    assert val3 == "sandbox"
    assert reason3 is None

    val4, reason4 = sanitize_value("STRIPE_API_KEY", None)
    assert val4 is None
    assert reason4 is not None
