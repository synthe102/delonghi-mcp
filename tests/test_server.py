"""Tests for the MCP server."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from mcp import Client
from mcp.types import TextContent

from delonghi_mcp.models import DeviceInfo
from delonghi_mcp.server import mcp


@pytest.fixture
def mock_api() -> Iterator[MagicMock]:
    api = MagicMock()
    api.list_devices = AsyncMock()

    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=api)
    context.__aexit__ = AsyncMock(return_value=None)

    with patch("delonghi_mcp.server.DeLonghiAPI.open", return_value=context):
        yield api


@pytest.mark.asyncio
async def test_server_lists_all_tools_without_ctx_param(mock_api: MagicMock) -> None:
    async with Client(mcp) as client:
        result = await client.list_tools()

    names = sorted(tool.name for tool in result.tools)
    assert names == [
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
