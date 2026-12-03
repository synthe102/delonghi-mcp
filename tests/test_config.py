"""Tests for configuration loading."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import SecretStr

from delonghi_mcp.config import AylaSettings, GigyaCredentials, SsoCredentials


def test_ayla_settings_defaults() -> None:
    settings = AylaSettings(
        ayla_app_id="",
        ayla_app_secret="",
        ayla_sso_token=SecretStr(""),
        email="",
        password=SecretStr(""),
    )
    assert settings.ayla_auth_base_url == "https://user-field-eu.aylanetworks.com"
    assert settings.ayla_ads_base_url == "https://ads-eu.aylanetworks.com"
    assert settings.credentials is None
    assert not settings.is_configured()


def test_ayla_settings_strips_trailing_slashes() -> None:
    settings = AylaSettings(
        ayla_auth_base_url="https://auth.example.com///",
        ayla_ads_base_url="https://ads.example.com/",
    )
    assert settings.ayla_auth_base_url == "https://auth.example.com"
    assert settings.ayla_ads_base_url == "https://ads.example.com"


def test_ayla_settings_configured_with_sso() -> None:
    settings = AylaSettings(
        ayla_app_id="app-id",
        ayla_app_secret="app-secret",
        ayla_sso_token=SecretStr("jwt-token"),
        email="",
        password=SecretStr(""),
    )
    assert settings.credentials == SsoCredentials(token="jwt-token")
    assert settings.is_configured()


def test_ayla_settings_not_configured_without_token() -> None:
    settings = AylaSettings(
        ayla_app_id="app-id",
        ayla_app_secret="app-secret",
        ayla_sso_token=SecretStr(""),
        email="",
        password=SecretStr(""),
    )
    assert settings.credentials is None
    assert not settings.is_configured()


def test_ayla_settings_configured_with_email_password() -> None:
    settings = AylaSettings(
        ayla_app_id="app-id",
        ayla_app_secret="app-secret",
        ayla_sso_token=SecretStr(""),
        email="user@example.com",
        password=SecretStr("secret"),
    )
    assert settings.credentials == GigyaCredentials(
        email="user@example.com", password="secret"
    )
    assert settings.is_configured()


def test_ayla_settings_not_configured_email_only() -> None:
    settings = AylaSettings(
        ayla_app_id="app-id",
        ayla_app_secret="app-secret",
        ayla_sso_token=SecretStr(""),
        email="user@example.com",
        password=SecretStr(""),
    )
    assert settings.credentials is None
    assert not settings.is_configured()


def test_ayla_settings_not_configured_without_app_creds() -> None:
    settings = AylaSettings(
        ayla_app_id="",
        ayla_app_secret="",
        ayla_sso_token=SecretStr(""),
        email="user@example.com",
        password=SecretStr("secret"),
    )
    assert settings.credentials is None
    assert not settings.is_configured()


def test_default_token_file_uses_xdg_cache_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    settings = AylaSettings(
        ayla_sso_token=SecretStr(""), email="", password=SecretStr("")
    )
    assert settings.token_file == tmp_path / "delonghi-mcp" / "token.json"
