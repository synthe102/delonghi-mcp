"""Pydantic models for the De'Longhi MCP server."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, JsonValue


class AuthState(BaseModel):
    access_token: str
    refresh_token: str
    expires_at: datetime
    role: str = ""


class DeviceInfo(BaseModel):
    dsn: str
    device_id: int
    product_name: str
    model: str
    oem_model: str = ""
    mac: str | None = None
    lan_ip: str | None = None
    connection_status: str = "unknown"
    connected_at: str | None = None


class DeviceProperty(BaseModel):
    name: str
    value: JsonValue = None
    type: str = "string"
    direction: Literal["input", "output", "unknown"] = "unknown"
    updated_at: str | None = None


class CommandResult(BaseModel):
    value: JsonValue = None
    created_at: str | None = None


class BrewResult(BaseModel):
    beverage_name: str
    recipe_id: int
    result: CommandResult


class MachineStatus(BaseModel):
    machine_status: str | None = None
    grounds_container_pct: int | None = None
    descaling_progress_pct: int | None = None
    filter_usage_pct: int | None = None
    water_calc_quantity: int | None = None
    coffee_grounds_count: int | None = None
    water_hardness: int | None = None
    beverages_since_descale: int | None = None
    total_beverages: int | None = None
    total_espressos: int | None = None
    total_coffees: int | None = None
    total_cappuccinos: int | None = None
