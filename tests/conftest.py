"""Shared test fixtures."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from pydantic import SecretStr

from delonghi_mcp.ayla_client import AylaClient
from delonghi_mcp.config import AylaSettings


@pytest.fixture
def ayla_settings() -> AylaSettings:
    return AylaSettings(
        ayla_app_id="test-app-id",
        ayla_app_secret="test-app-secret",
        ayla_sso_token=SecretStr("test-sso-token"),
        email="",
        password=SecretStr(""),
        ayla_auth_base_url="https://auth.test.example.com",
        ayla_ads_base_url="https://ads.test.example.com",
    )


@pytest_asyncio.fixture
async def http_client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


@pytest.fixture
def ayla_client(
    http_client: httpx.AsyncClient, ayla_settings: AylaSettings, tmp_path: Path
) -> AylaClient:
    return AylaClient(
        http_client, ayla_settings, token_file=tmp_path / ".ayla_token.json"
    )
