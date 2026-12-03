"""Tests for the Ayla IoT API client."""

from __future__ import annotations

import json
import pathlib
import stat
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from httpx import Response
from pydantic import SecretStr

from delonghi_mcp.ayla_client import AylaClient
from delonghi_mcp.config import AylaSettings
from delonghi_mcp.exceptions import (
    AuthenticationError,
    AylaAPIError,
    DeviceNotFoundError,
    NotAuthenticatedError,
    PropertyNotFoundError,
)


@pytest.mark.asyncio
@respx.mock
async def test_authenticate_sso_success(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(
            200,
            json={
                "access_token": "tok_123",
                "refresh_token": "ref_456",
                "expires_in": 3600,
                "role": "EndUser",
            },
        )
    )

    before = datetime.now(UTC)
    auth = await ayla_client.authenticate()
    assert auth.access_token == "tok_123"
    assert auth.refresh_token == "ref_456"
    assert auth.role == "EndUser"
    assert timedelta(seconds=3500) < (auth.expires_at - before) < timedelta(seconds=3700)
    assert ayla_client.is_authenticated


@pytest.mark.asyncio
@respx.mock
async def test_authenticate_sso_expired(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(401, json={"error": "unauthorized"})
    )

    with pytest.raises(AuthenticationError, match="SSO token rejected"):
        await ayla_client.authenticate()


@pytest.mark.asyncio
@respx.mock
async def test_authenticate_invalid_app_id(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(404, json={"error": "not found"})
    )

    with pytest.raises(AuthenticationError, match="app_id or app_secret"):
        await ayla_client.authenticate()


@pytest.mark.asyncio
async def test_not_authenticated_raises(
    http_client: httpx.AsyncClient, tmp_path: pathlib.Path
) -> None:
    settings = AylaSettings(
        ayla_app_id="", ayla_app_secret="", ayla_sso_token=SecretStr("")
    )
    client = AylaClient(
        http_client, settings, token_file=tmp_path / ".ayla_token.json"
    )
    with pytest.raises(NotAuthenticatedError):
        await client.list_devices()


@pytest.mark.asyncio
@respx.mock
async def test_list_devices(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(
            200,
            json={"access_token": "tok", "refresh_token": "ref"},
        )
    )
    await ayla_client.authenticate()

    respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        return_value=Response(
            200,
            json=[
                {
                    "device": {
                        "dsn": "DSN001",
                        "id": 42,
                        "product_name": "Eletta Explore",
                        "model": "ECAM450.55.G",
                        "oem_model": "ECAM450",
                        "mac": "AA:BB:CC:DD:EE:FF",
                        "lan_ip": "192.168.1.50",
                        "connection_status": "Online",
                        "connected_at": "2026-04-04T10:00:00Z",
                    }
                }
            ],
        )
    )

    devices = await ayla_client.list_devices()
    assert len(devices) == 1
    assert devices[0].dsn == "DSN001"
    assert devices[0].product_name == "Eletta Explore"
    assert devices[0].connection_status == "Online"


@pytest.mark.asyncio
@respx.mock
async def test_get_device_properties(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )
    await ayla_client.authenticate()

    respx.get("https://ads.test.example.com/apiv1/dsns/DSN001/properties.json").mock(
        return_value=Response(
            200,
            json=[
                {
                    "property": {
                        "name": "POWER",
                        "value": 1,
                        "base_type": "integer",
                        "direction": "input",
                        "data_updated_at": "2026-04-04T10:00:00Z",
                    }
                },
                {
                    "property": {
                        "name": "STATUS",
                        "value": "idle",
                        "base_type": "string",
                        "direction": "output",
                        "data_updated_at": "2026-04-04T10:01:00Z",
                    }
                },
            ],
        )
    )

    props = await ayla_client.get_device_properties("DSN001")
    assert len(props) == 2
    assert props[0].name == "POWER"
    assert props[0].value == 1
    assert props[0].read_only is False
    assert props[1].name == "STATUS"
    assert props[1].read_only is True


@pytest.mark.asyncio
@respx.mock
async def test_get_property(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )
    await ayla_client.authenticate()

    respx.get(
        "https://ads.test.example.com/apiv1/dsns/DSN001/properties/POWER.json"
    ).mock(
        return_value=Response(
            200,
            json={
                "property": {
                    "name": "POWER",
                    "value": 1,
                    "base_type": "integer",
                    "direction": "input",
                }
            },
        )
    )

    prop = await ayla_client.get_property("POWER", "DSN001")
    assert prop.name == "POWER"
    assert prop.value == 1


@pytest.mark.asyncio
@respx.mock
async def test_get_property_not_found(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )
    await ayla_client.authenticate()

    respx.get(
        "https://ads.test.example.com/apiv1/dsns/DSN001/properties/NONEXISTENT.json"
    ).mock(return_value=Response(404, json={"error": "not found"}))

    with pytest.raises(PropertyNotFoundError, match="NONEXISTENT"):
        await ayla_client.get_property("NONEXISTENT", "DSN001")


@pytest.mark.asyncio
@respx.mock
async def test_set_property(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )
    await ayla_client.authenticate()

    route = respx.post(
        "https://ads.test.example.com/apiv1/dsns/DSN001/properties/POWER/datapoints.json"
    ).mock(
        return_value=Response(
            201, json={"datapoint": {"value": 1, "created_at": "2026-04-04T10:05:00Z"}}
        )
    )

    result = await ayla_client.set_property("POWER", 1, "DSN001")
    assert result["datapoint"]["value"] == 1
    assert route.call_count == 1

    request = route.calls[0].request
    body = json.loads(request.content)
    assert body == {"datapoint": {"value": 1}}


@pytest.mark.asyncio
@respx.mock
async def test_resolve_dsn_auto_select(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )
    await ayla_client.authenticate()

    respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        return_value=Response(
            200,
            json=[
                {
                    "device": {
                        "dsn": "DSN001",
                        "id": 1,
                        "product_name": "X",
                        "model": "Y",
                    }
                }
            ],
        )
    )
    await ayla_client.list_devices()

    respx.get("https://ads.test.example.com/apiv1/dsns/DSN001/properties.json").mock(
        return_value=Response(200, json=[])
    )

    props = await ayla_client.get_device_properties()
    assert props == []


@pytest.mark.asyncio
@respx.mock
async def test_resolve_dsn_multiple_devices_requires_dsn(
    ayla_client: AylaClient,
) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )
    await ayla_client.authenticate()

    respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        return_value=Response(
            200,
            json=[
                {
                    "device": {
                        "dsn": "DSN001",
                        "id": 1,
                        "product_name": "X",
                        "model": "Y",
                    }
                },
                {
                    "device": {
                        "dsn": "DSN002",
                        "id": 2,
                        "product_name": "Z",
                        "model": "W",
                    }
                },
            ],
        )
    )
    await ayla_client.list_devices()

    with pytest.raises(DeviceNotFoundError, match="Multiple devices"):
        await ayla_client.get_device_properties()


@pytest.mark.asyncio
@respx.mock
async def test_token_refresh_on_401(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(
            200, json={"access_token": "tok_old", "refresh_token": "ref"}
        )
    )
    await ayla_client.authenticate()

    refresh_route = respx.post(
        "https://auth.test.example.com/users/refresh_token.json"
    ).mock(
        return_value=Response(
            200, json={"access_token": "tok_new", "refresh_token": "ref_new"}
        )
    )

    devices_route = respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        side_effect=[
            Response(401, json={"error": "unauthorized"}),
            Response(200, json=[]),
        ]
    )

    devices = await ayla_client.list_devices()
    assert devices == []
    assert refresh_route.call_count == 1
    assert devices_route.call_count == 2


@pytest.fixture
def gigya_settings(tmp_path: pathlib.Path) -> AylaSettings:
    return AylaSettings(
        ayla_app_id="test-app-id",
        ayla_app_secret="test-app-secret",
        ayla_sso_token=SecretStr(""),
        email="test@example.com",
        password=SecretStr("test-password"),
        ayla_auth_base_url="https://auth.test.example.com",
        ayla_ads_base_url="https://ads.test.example.com",
        token_file=tmp_path / "cache" / "token.json",
    )


@pytest.fixture
def gigya_client(
    http_client: httpx.AsyncClient, gigya_settings: AylaSettings
) -> AylaClient:
    return AylaClient(http_client, gigya_settings)


GIGYA_LOGIN_URL = "https://accounts.eu1.gigya.com/accounts.login"


def _mock_gigya_login_success() -> respx.Route:
    return respx.post(GIGYA_LOGIN_URL).mock(
        return_value=Response(
            200,
            json={
                "errorCode": 0,
                "statusCode": 200,
                "id_token": "gigya-jwt-token",
                "sessionInfo": {
                    "sessionToken": "st2.s.tok",
                    "sessionSecret": "test-session-secret",
                    "expires_in": "7776000",
                },
            },
        )
    )


def _mock_ayla_sso_success() -> respx.Route:
    return respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(
            200,
            json={
                "access_token": "tok_gigya",
                "refresh_token": "ref_gigya",
                "role": "EndUser",
            },
        )
    )


@pytest.mark.asyncio
@respx.mock
async def test_authenticate_gigya_success(gigya_client: AylaClient) -> None:
    _mock_gigya_login_success()
    _mock_ayla_sso_success()

    auth = await gigya_client.authenticate()
    assert auth.access_token == "tok_gigya"
    assert auth.refresh_token == "ref_gigya"
    assert auth.role == "EndUser"
    assert gigya_client.is_authenticated


@pytest.mark.asyncio
@respx.mock
async def test_authenticate_gigya_bad_credentials(gigya_client: AylaClient) -> None:
    respx.post(GIGYA_LOGIN_URL).mock(
        return_value=Response(
            403,
            json={
                "errorCode": 403042,
                "errorMessage": "Invalid LoginID",
                "errorDetails": "loginID does not match any existing account",
                "statusCode": 403,
            },
        )
    )

    with pytest.raises(AuthenticationError, match="Gigya login failed with status 403"):
        await gigya_client.authenticate()


@pytest.mark.asyncio
@respx.mock
async def test_authenticate_gigya_error_in_body(gigya_client: AylaClient) -> None:
    respx.post(GIGYA_LOGIN_URL).mock(
        return_value=Response(
            200,
            json={
                "errorCode": 403042,
                "errorMessage": "Invalid LoginID",
                "errorDetails": "loginID does not match any existing account",
                "statusCode": 403,
            },
        )
    )

    with pytest.raises(AuthenticationError, match="loginID does not match"):
        await gigya_client.authenticate()


@pytest.mark.asyncio
@respx.mock
async def test_authenticate_gigya_missing_id_token(
    gigya_client: AylaClient,
) -> None:
    respx.post(GIGYA_LOGIN_URL).mock(
        return_value=Response(
            200,
            json={"errorCode": 0, "statusCode": 200},
        )
    )

    with pytest.raises(AuthenticationError, match="missing id_token"):
        await gigya_client.authenticate()


@pytest.mark.asyncio
@respx.mock
async def test_authenticate_gigya_rejected_by_ayla_reports_gigya_error(
    gigya_client: AylaClient,
) -> None:
    _mock_gigya_login_success()
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(401, json={"error": "unauthorized"})
    )

    with pytest.raises(AuthenticationError, match="Gigya JWT"):
        await gigya_client.authenticate()


@pytest.mark.asyncio
@respx.mock
async def test_authenticate_prefers_gigya_over_sso(
    http_client: httpx.AsyncClient, tmp_path: pathlib.Path
) -> None:
    settings = AylaSettings(
        ayla_app_id="test-app-id",
        ayla_app_secret="test-app-secret",
        ayla_sso_token=SecretStr("should-not-be-used"),
        email="test@example.com",
        password=SecretStr("test-password"),
        ayla_auth_base_url="https://auth.test.example.com",
        ayla_ads_base_url="https://ads.test.example.com",
        token_file=tmp_path / ".ayla_token.json",
    )
    client = AylaClient(http_client, settings)

    login_route = _mock_gigya_login_success()
    _mock_ayla_sso_success()

    auth = await client.authenticate()
    assert auth.access_token == "tok_gigya"
    assert login_route.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_token_persisted_with_0600_and_reused_by_next_client(
    http_client: httpx.AsyncClient, gigya_settings: AylaSettings
) -> None:
    _mock_gigya_login_success()
    _mock_ayla_sso_success()

    client1 = AylaClient(http_client, gigya_settings)
    await client1.authenticate()

    assert gigya_settings.token_file.exists()
    mode = stat.S_IMODE(gigya_settings.token_file.stat().st_mode)
    assert mode == 0o600
    assert json.loads(gigya_settings.token_file.read_text()) == {
        "refresh_token": "ref_gigya"
    }

    refresh_route = respx.post(
        "https://auth.test.example.com/users/refresh_token.json"
    ).mock(
        return_value=Response(
            200, json={"access_token": "tok_reused", "refresh_token": "ref_reused"}
        )
    )
    client2 = AylaClient(http_client, gigya_settings)
    auth2 = await client2.authenticate()
    assert auth2.access_token == "tok_reused"
    assert refresh_route.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_stale_saved_token_evicted_and_falls_back_to_gigya(
    http_client: httpx.AsyncClient, gigya_settings: AylaSettings
) -> None:
    gigya_settings.token_file.parent.mkdir(parents=True, exist_ok=True)
    gigya_settings.token_file.write_text(json.dumps({"refresh_token": "dead_token"}))

    refresh_route = respx.post(
        "https://auth.test.example.com/users/refresh_token.json"
    ).mock(return_value=Response(401, json={"error": "expired"}))
    _mock_gigya_login_success()
    _mock_ayla_sso_success()
    respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        return_value=Response(200, json=[])
    )

    client = AylaClient(http_client, gigya_settings)
    devices = await client.list_devices()
    assert devices == []
    assert refresh_route.call_count == 1
    assert json.loads(gigya_settings.token_file.read_text()) == {
        "refresh_token": "ref_gigya"
    }


@pytest.mark.asyncio
@respx.mock
async def test_401_with_expired_refresh_falls_back_to_gigya(
    gigya_client: AylaClient, gigya_settings: AylaSettings
) -> None:
    login_route = _mock_gigya_login_success()
    _mock_ayla_sso_success()
    await gigya_client.authenticate()

    respx.post("https://auth.test.example.com/users/refresh_token.json").mock(
        return_value=Response(401, json={"error": "refresh expired"})
    )
    devices_route = respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        side_effect=[
            Response(401, json={"error": "unauthorized"}),
            Response(200, json=[]),
        ]
    )

    devices = await gigya_client.list_devices()
    assert devices == []
    assert devices_route.call_count == 2
    assert login_route.call_count == 2
    assert gigya_settings.token_file.exists()


@pytest.mark.asyncio
@respx.mock
async def test_proactive_refresh_when_near_expiry(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(
            200,
            json={"access_token": "tok_1", "refresh_token": "ref_1", "expires_in": 30},
        )
    )
    await ayla_client.authenticate()

    refresh_route = respx.post(
        "https://auth.test.example.com/users/refresh_token.json"
    ).mock(
        return_value=Response(
            200,
            json={"access_token": "tok_2", "refresh_token": "ref_2", "expires_in": 3600},
        )
    )
    respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        return_value=Response(200, json=[])
    )

    await ayla_client.list_devices()
    assert refresh_route.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_ads_http_500_raises_ayla_api_error(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )
    respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        return_value=Response(503, text="service unavailable")
    )

    with pytest.raises(AylaAPIError, match="HTTP 503"):
        await ayla_client.list_devices()


@pytest.mark.asyncio
@respx.mock
async def test_ads_network_error_raises_ayla_api_error(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )
    respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        side_effect=httpx.ConnectError("connection reset")
    )

    with pytest.raises(AylaAPIError, match="request failed"):
        await ayla_client.list_devices()


@pytest.mark.asyncio
@respx.mock
async def test_ads_malformed_json_raises_ayla_api_error(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )
    respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        return_value=Response(200, text="not-json")
    )

    with pytest.raises(AylaAPIError, match="invalid JSON"):
        await ayla_client.list_devices()


@pytest.mark.asyncio
@respx.mock
async def test_ads_missing_dsn_raises_ayla_api_error(ayla_client: AylaClient) -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )
    respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        return_value=Response(200, json=[{"device": {"id": 1}}])
    )

    with pytest.raises(AylaAPIError, match="dsn"):
        await ayla_client.list_devices()
