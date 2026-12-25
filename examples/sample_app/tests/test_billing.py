from __future__ import annotations

from sample_app.billing import calculate_fee, greeting, has_stripe_key


def test_calculate_fee_default() -> None:
    assert calculate_fee() == (0, "TEST")


def test_default_greeting() -> None:
    assert greeting() == "hello"


def test_stripe_key_present() -> None:
    assert has_stripe_key() is True
