"""Tests for the MCP server."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from mcp import Client
from mcp.types import TextContent

from delonghi_mcp.exceptions import AylaAPIError
from delonghi_mcp.models import (
    BrewResult,
    CommandResult,
    DeviceInfo,
    DeviceProperty,
    MachineStatus,
)
from delonghi_mcp.server import mcp


@pytest.fixture
def mock_api() -> Iterator[MagicMock]:
    api = MagicMock()
    api.list_devices = AsyncMock()
    api.power_on = AsyncMock()
    api.get_machine_status = AsyncMock()
    api.get_all_properties = AsyncMock()
    api.list_beverages = AsyncMock()
    api.brew = AsyncMock()

    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=api)
    context.__aexit__ = AsyncMock(return_value=None)

    with patch("delonghi_mcp.server.DeLonghiAPI.open", return_value=context):
        yield api


@pytest.mark.asyncio
async def test_server_lists_all_tools_with_expected_schemas(
    mock_api: MagicMock,
) -> None:
    async with Client(mcp) as client:
        result = await client.list_tools()

    tools_by_name = {tool.name: tool for tool in result.tools}
    assert sorted(tools_by_name) == [
        "brew_coffee",
        "get_all_properties",
        "list_beverages",
        "list_devices",
        "machine_status",
        "power_on",
    ]
    for tool in result.tools:
        properties = tool.input_schema.get("properties", {})
        assert "ctx" not in properties

    assert "dsn" in tools_by_name["list_beverages"].input_schema.get("properties", {})


@pytest.mark.asyncio
async def test_server_calls_list_devices_via_lifespan(mock_api: MagicMock) -> None:
    mock_api.list_devices.return_value = [
        DeviceInfo(
            dsn="AC000W123456",
            device_id=42,
            product_name="DeLonghi Eletta Explore",
            model="ECAM450",
            connection_status="Online",
        )
    ]

    async with Client(mcp) as client:
        result = await client.call_tool("list_devices", {})

    assert not result.is_error
    assert len(result.content) == 1
    assert isinstance(result.content[0], TextContent)
    assert "AC000W123456" in result.content[0].text


@pytest.mark.asyncio
async def test_server_power_on_status_properties_and_beverages(
    mock_api: MagicMock,
) -> None:
    mock_api.power_on.return_value = CommandResult(value="ok")
    mock_api.get_machine_status.return_value = MachineStatus(
        machine_status="RUN", descaling_progress_pct=50
    )
    mock_api.get_all_properties.return_value = [
        DeviceProperty(name="app_device_status", value="RUN", direction="output")
    ]
    mock_api.list_beverages.return_value = {0x01: "Espresso"}

    async with Client(mcp) as client:
        power_res = await client.call_tool("power_on", {"dsn": "DSN1"})
        status_res = await client.call_tool("machine_status", {"dsn": "DSN1"})
        props_res = await client.call_tool("get_all_properties", {"dsn": "DSN1"})
        bev_res = await client.call_tool("list_beverages", {"dsn": "DSN1"})

    assert not power_res.is_error
    assert not status_res.is_error
    assert not props_res.is_error
    assert not bev_res.is_error
    mock_api.power_on.assert_awaited_once_with("DSN1")
    mock_api.get_machine_status.assert_awaited_once_with("DSN1")
    mock_api.get_all_properties.assert_awaited_once_with("DSN1")
    mock_api.list_beverages.assert_awaited_once_with("DSN1")


@pytest.mark.asyncio
async def test_server_brew_coffee_forwards_overrides(mock_api: MagicMock) -> None:
    mock_api.brew.return_value = BrewResult(
        beverage_name="Espresso",
        recipe_id=0x01,
        result=CommandResult(value="ok"),
    )

    async with Client(mcp) as client:
        result = await client.call_tool(
            "brew_coffee",
            {"beverage": "espresso", "coffee_quantity_ml": 50, "intensity": 4},
        )

    assert not result.is_error
    assert isinstance(result.content[0], TextContent)
    assert "Brewing Espresso" in result.content[0].text
    mock_api.brew.assert_awaited_once_with(
        "espresso",
        None,
        coffee_quantity_ml=50,
        milk_quantity_ml=None,
        water_quantity_ml=None,
        intensity=4,
    )


@pytest.mark.asyncio
async def test_server_brew_coffee_rejects_out_of_bounds_at_schema_boundary(
    mock_api: MagicMock,
) -> None:
    async with Client(mcp) as client:
        result = await client.call_tool(
            "brew_coffee", {"beverage": "espresso", "intensity": 9}
        )

    assert result.is_error
    mock_api.brew.assert_not_awaited()


@pytest.mark.asyncio
async def test_server_signals_mcp_error_on_api_or_value_error(
    mock_api: MagicMock,
) -> None:
    mock_api.list_devices.side_effect = AylaAPIError("Ayla HTTP 503")
    mock_api.brew.side_effect = ValueError("Unknown beverage 'mocha'")

    async with Client(mcp) as client:
        err_devices = await client.call_tool("list_devices", {})
        err_brew = await client.call_tool("brew_coffee", {"beverage": "mocha"})

    assert err_devices.is_error
    assert isinstance(err_devices.content[0], TextContent)
    assert "Ayla HTTP 503" in err_devices.content[0].text

    assert err_brew.is_error
    assert isinstance(err_brew.content[0], TextContent)
    assert "Unknown beverage 'mocha'" in err_brew.content[0].text
