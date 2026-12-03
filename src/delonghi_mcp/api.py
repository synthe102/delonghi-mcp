"""High-level async API for controlling a De'Longhi coffee machine."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx

from delonghi_mcp.ayla_client import AylaClient
from delonghi_mcp.config import AylaSettings
from delonghi_mcp.exceptions import DeLonghiMCPError, DeviceNotFoundError
from delonghi_mcp.models import (
    BrewResult,
    CommandResult,
    DeviceInfo,
    DeviceProperty,
    MachineStatus,
)
from delonghi_mcp.protocol import (
    RECIPE_IDS,
    RECIPE_NAMES,
    BrewParams,
    ParamType,
    build_brew_command,
    build_connect_command,
    build_init_command,
    build_power_on_command,
    extract_device_suffix,
    parse_stored_recipe,
    stored_to_brew_params,
)

STATUS_PROPERTY_FIELDS: dict[str, str] = {
    "app_device_status": "machine_status",
    "d510_ground_cnt_percentage": "grounds_container_pct",
    "d512_percentage_to_deca": "descaling_progress_pct",
    "d513_percentage_usage_fltr": "filter_usage_pct",
    "d550_water_calc_qty": "water_calc_quantity",
    "d551_cnt_coffee_fondi": "coffee_grounds_count",
    "d556_water_hardness": "water_hardness",
    "d558_bev_cnt_desc_on": "beverages_since_descale",
    "d701_tot_bev_b": "total_beverages",
    "d704_tot_bev_espressi": "total_espressos",
    "d706_tot_id2_coffee": "total_coffees",
    "d710_tot_id7_capp": "total_cappuccinos",
}


def resolve_recipe_id(beverage: str) -> int:
    """Resolve a beverage name to a unique recipe ID."""
    normalized = beverage.lower().strip().replace("-", " ").replace("_", " ")
    if not normalized:
        raise ValueError("Beverage name must not be empty.")
    if normalized in RECIPE_IDS:
        return RECIPE_IDS[normalized]
    matches = [name for name in RECIPE_IDS if normalized in name]
    if len(matches) == 1:
        return RECIPE_IDS[matches[0]]
    if len(matches) > 1:
        options = ", ".join(sorted(matches))
        raise ValueError(
            f"Ambiguous beverage '{beverage}'. Matching options: {options}"
        )
    available = ", ".join(sorted(RECIPE_IDS))
    raise ValueError(f"Unknown beverage '{beverage}'. Available: {available}")


def _build_overrides(
    coffee_quantity_ml: int | None = None,
    milk_quantity_ml: int | None = None,
    water_quantity_ml: int | None = None,
    intensity: int | None = None,
) -> dict[int, int]:
    overrides: dict[int, int] = {}
    for param_val, type_code, label, lo, hi in [
        (coffee_quantity_ml, ParamType.COFFEE_ML, "coffee_quantity_ml", 1, 999),
        (milk_quantity_ml, ParamType.MILK_ML, "milk_quantity_ml", 1, 999),
        (water_quantity_ml, ParamType.WATER_ML, "water_quantity_ml", 1, 999),
        (intensity, ParamType.INTENSITY, "intensity", 1, 5),
    ]:
        if param_val is not None:
            if not (lo <= param_val <= hi):
                raise ValueError(
                    f"{label} must be between {lo} and {hi}, got {param_val}"
                )
            overrides[int(type_code)] = param_val
    return overrides


class DeLonghiAPI:
    """High-level async API for controlling a De'Longhi coffee machine."""

    def __init__(self, client: AylaClient) -> None:
        self._client = client
        self._selected_dsn: str | None = None
        self._device_suffixes: dict[str, bytes] = {}
        self._recipe_caches: dict[str, dict[int, BrewParams]] = {}

    @classmethod
    @asynccontextmanager
    async def open(
        cls, settings: AylaSettings | None = None
    ) -> AsyncGenerator[DeLonghiAPI]:
        resolved_settings = settings or AylaSettings()
        async with httpx.AsyncClient(timeout=30.0) as http_client:
            yield cls(AylaClient(http_client, resolved_settings))

    @property
    def selected_dsn(self) -> str | None:
        return self._selected_dsn

    @selected_dsn.setter
    def selected_dsn(self, dsn: str | None) -> None:
        self._selected_dsn = dsn

    async def _resolve_dsn(self, dsn: str | None) -> str:
        if dsn:
            return dsn
        if self._selected_dsn:
            return self._selected_dsn
        devices = await self.list_devices()
        if len(devices) == 1:
            return devices[0].dsn
        if not devices:
            raise DeviceNotFoundError("No devices found on this account.")
        raise DeviceNotFoundError(
            f"Multiple devices found ({len(devices)}). "
            "Specify a DSN. Available: " + ", ".join(d.dsn for d in devices)
        )

    async def list_devices(self) -> list[DeviceInfo]:
        """List all connected devices. Auto-selects if exactly one."""
        devices = await self._client.list_devices()
        if len(devices) == 1:
            self._selected_dsn = devices[0].dsn
        return devices

    async def ensure_device_suffix(self, dsn: str | None = None) -> bytes:
        """Read and cache the 4-byte device suffix from ``app_device_connected``."""
        resolved_dsn = await self._resolve_dsn(dsn)
        cached = self._device_suffixes.get(resolved_dsn)
        if cached is not None:
            return cached
        prop = await self._client.get_property("app_device_connected", resolved_dsn)
        if not isinstance(prop.value, str) or not prop.value:
            raise DeLonghiMCPError("Cannot read app_device_connected property.")
        try:
            suffix = extract_device_suffix(prop.value)
        except ValueError as e:
            raise DeLonghiMCPError(
                f"Invalid app_device_connected property value: {e}"
            ) from e
        self._device_suffixes[resolved_dsn] = suffix
        return suffix

    async def connect(self, dsn: str | None = None) -> bytes:
        """Establish connection with the machine (handshake + init) and return device suffix."""
        resolved_dsn = await self._resolve_dsn(dsn)
        suffix = await self.ensure_device_suffix(resolved_dsn)
        await self._client.set_property(
            "app_device_connected", build_connect_command(suffix), resolved_dsn
        )
        await self._client.set_property(
            "app_data_request", build_init_command(suffix), resolved_dsn
        )
        return suffix

    async def power_on(self, dsn: str | None = None) -> CommandResult:
        """Send power-on command."""
        resolved_dsn = await self._resolve_dsn(dsn)
        suffix = await self.connect(resolved_dsn)
        command = build_power_on_command(suffix)
        return await self._client.set_property("app_data_request", command, resolved_dsn)

    async def get_all_properties(
        self, dsn: str | None = None
    ) -> list[DeviceProperty]:
        """Fetch all device properties."""
        resolved_dsn = await self._resolve_dsn(dsn)
        return await self._client.get_device_properties(resolved_dsn)

    async def get_machine_status(self, dsn: str | None = None) -> MachineStatus:
        """Fetch machine status properties as a typed MachineStatus."""
        resolved_dsn = await self._resolve_dsn(dsn)
        all_props = await self._client.get_device_properties(resolved_dsn)
        props_by_name = {p.name: p for p in all_props}
        fields = {
            field: prop.value
            for prop_name, field in STATUS_PROPERTY_FIELDS.items()
            if (prop := props_by_name.get(prop_name)) is not None
        }
        return MachineStatus.model_validate(fields)

    async def get_brew_params(self, dsn: str | None = None) -> dict[int, BrewParams]:
        """Fetch and cache brew parameters for all stored recipes per DSN."""
        resolved_dsn = await self._resolve_dsn(dsn)
        cached = self._recipe_caches.get(resolved_dsn)
        if cached is not None:
            return cached

        all_props = await self._client.get_device_properties(resolved_dsn)
        cache: dict[int, BrewParams] = {}
        for prop in all_props:
            if not (
                prop.name.startswith("d")
                and "_rec_1_" in prop.name
                and isinstance(prop.value, str)
                and prop.value
            ):
                continue
            try:
                recipe = parse_stored_recipe(prop.value)
                cache[recipe.recipe_id] = stored_to_brew_params(recipe.params)
            except ValueError:
                continue

        self._recipe_caches[resolved_dsn] = cache
        return cache

    async def list_beverages(self, dsn: str | None = None) -> dict[int, str]:
        """Return available beverages as ``{recipe_id: name}``."""
        brew_params = await self.get_brew_params(dsn)
        return {
            rid: RECIPE_NAMES.get(rid, f"Unknown (0x{rid:02X})")
            for rid in sorted(brew_params)
        }

    async def brew(
        self,
        beverage: str,
        dsn: str | None = None,
        coffee_quantity_ml: int | None = None,
        milk_quantity_ml: int | None = None,
        water_quantity_ml: int | None = None,
        intensity: int | None = None,
    ) -> BrewResult:
        """Brew a beverage with optional parameter overrides."""
        recipe_id = resolve_recipe_id(beverage)
        overrides = _build_overrides(
            coffee_quantity_ml, milk_quantity_ml, water_quantity_ml, intensity
        )

        beverage_name = RECIPE_NAMES.get(recipe_id, beverage)
        resolved_dsn = await self._resolve_dsn(dsn)

        brew_params = await self.get_brew_params(resolved_dsn)
        if recipe_id not in brew_params:
            available = {
                rid: RECIPE_NAMES.get(rid, f"ID 0x{rid:02X}")
                for rid in sorted(brew_params)
            }
            raise ValueError(
                f"'{beverage_name}' recipe not found on the machine. "
                f"Available: {available}"
            )

        recipe_params = brew_params[recipe_id]
        if overrides:
            recipe_params = recipe_params.with_overrides(overrides)

        suffix = await self.connect(resolved_dsn)
        command = build_brew_command(recipe_id, recipe_params, suffix)
        result = await self._client.set_property(
            "app_data_request", command, resolved_dsn
        )

        return BrewResult(
            beverage_name=beverage_name,
            recipe_id=recipe_id,
            result=result,
        )
