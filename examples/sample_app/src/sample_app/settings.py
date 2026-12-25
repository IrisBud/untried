"""Pydantic settings module demonstrating Literal and unknown domains."""

from __future__ import annotations

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_")

    log_format: Literal["plain", "json"] = "plain"
    banner: str = "welcome"


def format_log(message: str) -> str:
    cfg = AppSettings()
    if cfg.log_format == "json":
        return f'{{"msg": "{message}"}}'
    return f"[{cfg.banner}] {message}"
