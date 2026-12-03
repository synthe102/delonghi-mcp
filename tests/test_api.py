"""Tests for the high-level DeLonghiAPI."""

from __future__ import annotations

import base64
import json

import pytest
import respx
from httpx import Response

from delonghi_mcp.api import DeLonghiAPI, resolve_recipe_id
from delonghi_mcp.ayla_client import AylaClient
from delonghi_mcp.exceptions import DeviceNotFoundError

CAPTURED_ESPRESSO_BREW = bytes(
    [0x01, 0x00, 0x28, 0x02, 0x04, 0x08, 0x00, 0x1B, 0x01, 0x27, 0x01, 0x06]
)
CAPTURED_REGULAR_BREW = bytes(
    [0x01, 0x00, 0xB4, 0x02, 0x02, 0x1B, 0x01, 0x27, 0x01, 0x06]
)
ESPRESSO_RECIPE_B64 = "0BKm8AEBCAABACgbAQIEGQFnbg=="
REGULAR_RECIPE_B64 = "0BCm8AECGQEbAQEAtAICL7A="
SUFFIX_1_B64 = "adEoVgAZp6k="
SUFFIX_2_B64 = base64.b64encode(b"\x00\x00\x00\x01\x11\x22\x33\x44").decode("ascii")


def _mock_auth() -> None:
    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(
            200, json={"access_token": "tok", "refresh_token": "ref"}
        )
    )


def _mock_devices(*dsns: str) -> respx.Route:
    return respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        return_value=Response(
            200,
            json=[
                {
                    "device": {
                        "dsn": dsn,
                        "id": idx + 1,
                        "product_name": "Eletta Explore",
                        "model": "ECAM450",
                    }
                }
                for idx, dsn in enumerate(dsns)
            ],
        )
    )


def test_resolve_recipe_id_exact() -> None:
    assert resolve_recipe_id("espresso") == 0x01
    assert resolve_recipe_id("regular coffee") == 0x02
    assert resolve_recipe_id("cappuccino") == 0x07


def test_resolve_recipe_id_case_insensitive() -> None:
    assert resolve_recipe_id("Espresso") == 0x01
    assert resolve_recipe_id("CAPPUCCINO") == 0x07
    assert resolve_recipe_id("Flat White") == 0x0A


def test_resolve_recipe_id_fuzzy_separators() -> None:
    assert resolve_recipe_id("latte-macchiato") == 0x08
    assert resolve_recipe_id("latte_macchiato") == 0x08
    assert resolve_recipe_id("caffe latte") == 0x09


def test_resolve_recipe_id_unique_partial() -> None:
    assert resolve_recipe_id("cort") == 0x18
    assert resolve_recipe_id("reverse") == 0x0F


def test_resolve_recipe_id_rejects_empty() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        resolve_recipe_id("")
    with pytest.raises(ValueError, match="must not be empty"):
        resolve_recipe_id("   ")


def test_resolve_recipe_id_rejects_ambiguous() -> None:
    with pytest.raises(ValueError, match="Ambiguous beverage"):
        resolve_recipe_id("latte")
    with pytest.raises(ValueError, match="Ambiguous beverage"):
        resolve_recipe_id("iced")


def test_resolve_recipe_id_rejects_unknown() -> None:
    with pytest.raises(ValueError, match="Unknown beverage"):
        resolve_recipe_id("mocha")


@pytest.mark.asyncio
@respx.mock
async def test_lazy_dsn_resolution_auto_selects_single_device(
    ayla_client: AylaClient,
) -> None:
    _mock_auth()
    devices_route = _mock_devices("DSN001")
    respx.get("https://ads.test.example.com/apiv1/dsns/DSN001/properties.json").mock(
        return_value=Response(
            200,
            json=[
                {
                    "property": {
                        "name": "app_device_status",
                        "value": "RUN",
                        "direction": "output",
                    }
                },
                {
                    "property": {
                        "name": "d512_percentage_to_deca",
                        "value": 42,
                        "direction": "output",
                    }
                },
            ],
        )
    )

    api = DeLonghiAPI(ayla_client)
    status = await api.get_machine_status()

    assert devices_route.call_count == 1
    assert api.selected_dsn == "DSN001"
    assert status.machine_status == "RUN"
    assert status.descaling_progress_pct == 42
    assert status.filter_usage_pct is None


@pytest.mark.asyncio
@respx.mock
async def test_lazy_dsn_resolution_errors_on_zero_or_multiple_devices(
    ayla_client: AylaClient,
) -> None:
    _mock_auth()
    _mock_devices()
    api = DeLonghiAPI(ayla_client)
    with pytest.raises(DeviceNotFoundError, match="No devices"):
        await api.get_all_properties()

    _mock_devices("DSN001", "DSN002")
    with pytest.raises(DeviceNotFoundError, match="Multiple devices"):
        await api.get_all_properties()


@pytest.mark.asyncio
@respx.mock
async def test_per_dsn_caches_stay_isolated(ayla_client: AylaClient) -> None:
    _mock_auth()
    props_1 = respx.get(
        "https://ads.test.example.com/apiv1/dsns/DSN001/properties.json"
    ).mock(
        return_value=Response(
            200,
            json=[
                {
                    "property": {
                        "name": "d059_rec_1_espresso",
                        "value": ESPRESSO_RECIPE_B64,
                        "direction": "output",
                    }
                },
                {
                    "property": {
                        "name": "d061_rec_1_corrupt",
                        "value": "bm90LWEtcmVjaXBl",
                        "direction": "output",
                    }
                },
            ],
        )
    )
    props_2 = respx.get(
        "https://ads.test.example.com/apiv1/dsns/DSN002/properties.json"
    ).mock(
        return_value=Response(
            200,
            json=[
                {
                    "property": {
                        "name": "d060_rec_1_regular",
                        "value": REGULAR_RECIPE_B64,
                        "direction": "output",
                    }
                }
            ],
        )
    )
    respx.get(
        "https://ads.test.example.com/apiv1/dsns/DSN001/properties/app_device_connected.json"
    ).mock(
        return_value=Response(
            200,
            json={"property": {"name": "app_device_connected", "value": SUFFIX_1_B64}},
        )
    )
    respx.get(
        "https://ads.test.example.com/apiv1/dsns/DSN002/properties/app_device_connected.json"
    ).mock(
        return_value=Response(
            200,
            json={"property": {"name": "app_device_connected", "value": SUFFIX_2_B64}},
        )
    )

    api = DeLonghiAPI(ayla_client)
    params_1 = await api.get_brew_params("DSN001")
    params_2 = await api.get_brew_params("DSN002")
    await api.get_brew_params("DSN001")

    assert list(params_1.keys()) == [0x01]
    assert params_1[0x01].to_bytes() == CAPTURED_ESPRESSO_BREW
    assert list(params_2.keys()) == [0x02]
    assert params_2[0x02].to_bytes() == CAPTURED_REGULAR_BREW
    assert props_1.call_count == 1
    assert props_2.call_count == 1

    assert await api.ensure_device_suffix("DSN001") == bytes([0x00, 0x19, 0xA7, 0xA9])
    assert await api.ensure_device_suffix("DSN002") == bytes([0x11, 0x22, 0x33, 0x44])


@pytest.mark.asyncio
@respx.mock
async def test_brew_validates_overrides_before_network_io(
    ayla_client: AylaClient,
) -> None:
    auth_route = respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )

    api = DeLonghiAPI(ayla_client)
    with pytest.raises(ValueError, match="intensity must be between 1 and 5"):
        await api.brew("espresso", intensity=9)

    assert auth_route.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_power_on_runs_handshake_init_and_power_on(
    ayla_client: AylaClient,
) -> None:
    _mock_auth()
    _mock_devices("DSN001")
    get_conn = respx.get(
        "https://ads.test.example.com/apiv1/dsns/DSN001/properties/app_device_connected.json"
    ).mock(
        return_value=Response(
            200,
            json={"property": {"name": "app_device_connected", "value": SUFFIX_1_B64}},
        )
    )
    post_conn = respx.post(
        "https://ads.test.example.com/apiv1/dsns/DSN001/properties/app_device_connected/datapoints.json"
    ).mock(return_value=Response(201, json={"datapoint": {"value": "ok"}}))
    post_req = respx.post(
        "https://ads.test.example.com/apiv1/dsns/DSN001/properties/app_data_request/datapoints.json"
    ).mock(
        return_value=Response(
            201,
            json={"datapoint": {"value": "sent", "created_at": "2026-04-04T10:00:00Z"}},
        )
    )

    api = DeLonghiAPI(ayla_client)
    res = await api.power_on()

    assert res.value == "sent"
    assert res.created_at == "2026-04-04T10:00:00Z"
    assert get_conn.call_count == 1
    assert post_conn.call_count == 1
    assert post_req.call_count == 2
    init_pkt = base64.b64decode(json.loads(post_req.calls[0].request.content)["datapoint"]["value"])
    power_pkt = base64.b64decode(json.loads(post_req.calls[1].request.content)["datapoint"]["value"])
    assert init_pkt[2:4] == b"\xe8\xf0"
    assert power_pkt[2:4] == b"\x84\x0f"


@pytest.mark.asyncio
@respx.mock
async def test_brew_applies_overrides_and_sends_command(
    ayla_client: AylaClient,
) -> None:
    _mock_auth()
    _mock_devices("DSN001")
    respx.get("https://ads.test.example.com/apiv1/dsns/DSN001/properties.json").mock(
        return_value=Response(
            200,
            json=[
                {
                    "property": {
                        "name": "d059_rec_1_espresso",
                        "value": ESPRESSO_RECIPE_B64,
                        "direction": "output",
                    }
                }
            ],
        )
    )
    respx.get(
        "https://ads.test.example.com/apiv1/dsns/DSN001/properties/app_device_connected.json"
    ).mock(
        return_value=Response(
            200,
            json={"property": {"name": "app_device_connected", "value": SUFFIX_1_B64}},
        )
    )
    respx.post(
        "https://ads.test.example.com/apiv1/dsns/DSN001/properties/app_device_connected/datapoints.json"
    ).mock(return_value=Response(201, json={"datapoint": {"value": "ok"}}))
    post_req = respx.post(
        "https://ads.test.example.com/apiv1/dsns/DSN001/properties/app_data_request/datapoints.json"
    ).mock(return_value=Response(201, json={"datapoint": {"value": "brewed"}}))

    api = DeLonghiAPI(ayla_client)
    brew_res = await api.brew("espresso", coffee_quantity_ml=60, intensity=3)

    assert brew_res.beverage_name == "Espresso"
    assert brew_res.recipe_id == 0x01
    assert brew_res.result.value == "brewed"
    assert post_req.call_count == 2
    brew_pkt = base64.b64decode(json.loads(post_req.calls[1].request.content)["datapoint"]["value"])
    assert brew_pkt[2:6] == b"\x83\xf0\x01\x03"
    assert b"\x01\x00\x3c" in brew_pkt
    assert b"\x02\x03" in brew_pkt
