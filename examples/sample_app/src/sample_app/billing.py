"""Billing module containing the planted PAYMENT_MODE lookup crash."""

from __future__ import annotations

import os

FEES: dict[str, int] = {"sandbox": 0}


def calculate_fee() -> tuple[int, str]:
    mode = os.getenv("PAYMENT_MODE", "sandbox")
    fee = FEES[mode]
    label = "LIVE" if mode == "live" else "TEST"
    return fee, label


def greeting() -> str:
    lang = os.getenv("APP_LANG", "en")
    if lang == "fr":
        return "bonjour"
    return "hello"


def has_stripe_key() -> bool:
    key = os.getenv("STRIPE_API_KEY", "sk_test_sample_redacted_value")
    return bool(key)
