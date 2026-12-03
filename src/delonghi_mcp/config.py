"""Configuration management for the De'Longhi MCP server."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


@dataclass(frozen=True, slots=True)
class GigyaCredentials:
    email: str
    password: str


@dataclass(frozen=True, slots=True)
class SsoCredentials:
    token: str


AuthCredentials = GigyaCredentials | SsoCredentials


def _default_token_file() -> Path:
    xdg_cache = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg_cache) if xdg_cache else Path.home() / ".cache"
    return base / "delonghi-mcp" / "token.json"


class AylaSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DELONGHI_",
        env_file=".env",
        env_file_encoding="utf-8",
    )

    ayla_app_id: str = "DLonghiCoffeeIdKit-sQ-id"
    ayla_app_secret: str = "DLonghiCoffeeIdKit-HT6b0VNd4y6CSha9ivM5k8navLw"
    ayla_auth_base_url: str = "https://user-field-eu.aylanetworks.com"
    ayla_ads_base_url: str = "https://ads-eu.aylanetworks.com"

    ayla_sso_token: SecretStr = SecretStr("")

    email: str = ""
    password: SecretStr = SecretStr("")

    token_file: Path = Field(default_factory=_default_token_file)

    @field_validator("ayla_auth_base_url", "ayla_ads_base_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @property
    def credentials(self) -> AuthCredentials | None:
        if not (self.ayla_app_id and self.ayla_app_secret):
            return None
        password = self.password.get_secret_value()
        if self.email and password:
            return GigyaCredentials(email=self.email, password=password)
        sso_token = self.ayla_sso_token.get_secret_value()
        if sso_token:
            return SsoCredentials(token=sso_token)
        return None

    def is_configured(self) -> bool:
        return self.credentials is not None
