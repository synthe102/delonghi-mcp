"""MCP server for controlling a De'Longhi coffee machine."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Awaitable
from contextlib import asynccontextmanager
from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from delonghi_mcp.api import DeLonghiAPI
from delonghi_mcp.exceptions import DeLonghiMCPError
from delonghi_mcp.formatting import (
    format_beverages,
    format_brew_result,
    format_devices,
    format_power_on,
    format_properties,
    format_status,
)


@asynccontextmanager
async def lifespan(server: MCPServer) -> AsyncGenerator[DeLonghiAPI]:
    async with DeLonghiAPI.open() as api:
        yield api


mcp = MCPServer("delonghi-coffee", lifespan=lifespan)


def _get_api(ctx: Context[DeLonghiAPI]) -> DeLonghiAPI:
    return ctx.request_context.lifespan_context


async def _call_tool[T](coro: Awaitable[T]) -> T:
    try:
        return await coro
    except (DeLonghiMCPError, ValueError) as e:
        raise ToolError(str(e)) from e


@mcp.tool()
async def list_devices(ctx: Context[DeLonghiAPI]) -> str:
    """List all De'Longhi coffee machines connected to this account.

    Returns device serial numbers (DSN), models, and connection status.
    If only one device is found, it is auto-selected for all future commands.
    """
    devices = await _call_tool(_get_api(ctx).list_devices())
    return format_devices(devices)


@mcp.tool()
async def power_on(ctx: Context[DeLonghiAPI], dsn: str | None = None) -> str:
    """Wake the coffee machine from standby.

    Sends the power-on command (0x840F) to bring the machine out of
    sleep/standby mode. The machine needs a moment to heat up before
    it can brew.
    """
    result = await _call_tool(_get_api(ctx).power_on(dsn))
    return format_power_on(result)


@mcp.tool()
async def machine_status(ctx: Context[DeLonghiAPI], dsn: str | None = None) -> str:
    """Get the coffee machine's current status.

    Shows machine state, grounds container level, descaling status,
    beverage counters, and other key metrics.
    """
    status = await _call_tool(_get_api(ctx).get_machine_status(dsn))
    return format_status(status)


@mcp.tool()
async def get_all_properties(ctx: Context[DeLonghiAPI], dsn: str | None = None) -> str:
    """Read ALL properties from a coffee machine.

    This is the full discovery tool — returns every property the machine
    exposes. For a quick status overview, use machine_status instead.
    """
    props = await _call_tool(_get_api(ctx).get_all_properties(dsn))
    return format_properties(props)


@mcp.tool()
async def brew_coffee(
    ctx: Context[DeLonghiAPI],
    beverage: str,
    dsn: str | None = None,
    coffee_quantity_ml: Annotated[int | None, Field(ge=1, le=999)] = None,
    milk_quantity_ml: Annotated[int | None, Field(ge=1, le=999)] = None,
    water_quantity_ml: Annotated[int | None, Field(ge=1, le=999)] = None,
    intensity: Annotated[int | None, Field(ge=1, le=5)] = None,
) -> str:
    """Brew a specific beverage, optionally overriding recipe settings.

    Automatically discovers all available recipes from the machine.

    Args:
        beverage: Name of the beverage to brew (e.g. "espresso", "cappuccino").
        dsn: Device serial number. Uses auto-selected device if omitted.
        coffee_quantity_ml: Coffee amount in ml (e.g. 40 for espresso, 180 for regular).
        milk_quantity_ml: Milk amount in ml. Only available for milk-based drinks.
        water_quantity_ml: Water amount in ml. Only available for americano, hot water, tea.
        intensity: Coffee strength from 1 (mild) to 5 (extra strong).

    WARNING: This will physically operate the coffee machine. Make sure it
    has water, beans, and a cup in place before brewing.
    """
    result = await _call_tool(
        _get_api(ctx).brew(
            beverage,
            dsn,
            coffee_quantity_ml=coffee_quantity_ml,
            milk_quantity_ml=milk_quantity_ml,
            water_quantity_ml=water_quantity_ml,
            intensity=intensity,
        )
    )
    return format_brew_result(result)


@mcp.tool()
async def list_beverages(ctx: Context[DeLonghiAPI], dsn: str | None = None) -> str:
    """List all beverages available on the machine.

    Reads stored recipes directly from the machine to show what can be brewed.
    """
    beverages = await _call_tool(_get_api(ctx).list_beverages(dsn))
    return format_beverages(beverages)
