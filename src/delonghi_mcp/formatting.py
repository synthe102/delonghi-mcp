"""Human-readable formatting helpers shared by the MCP server and CLI."""

from __future__ import annotations

from typing import Any

from pydantic import TypeAdapter

from delonghi_mcp.models import (
    BrewResult,
    CommandResult,
    DeviceInfo,
    DeviceProperty,
    MachineStatus,
)

STATUS_LABELS: dict[str, str] = {
    "machine_status": "Machine Status",
    "grounds_container_pct": "Grounds Container (%)",
    "descaling_progress_pct": "Descaling Progress (%)",
    "filter_usage_pct": "Filter Usage (%)",
    "water_calc_quantity": "Water Calc Quantity",
    "coffee_grounds_count": "Coffee Grounds Count",
    "water_hardness": "Water Hardness",
    "beverages_since_descale": "Beverages Since Descale",
    "total_beverages": "Total Beverages",
    "total_espressos": "Total Espressos",
    "total_coffees": "Total Coffees",
    "total_cappuccinos": "Total Cappuccinos",
}

_JSON_ADAPTER: TypeAdapter[Any] = TypeAdapter(Any)


def _truncate(value: object, max_len: int = 80) -> str:
    s = repr(value)
    return s if len(s) < max_len else s[: max_len - 3] + "..."


def format_devices(devices: list[DeviceInfo]) -> str:
    if not devices:
        return "No devices found on this account."

    lines = [f"Found {len(devices)} device(s):\n"]
    for d in devices:
        lines.append(f"  DSN: {d.dsn}")
        lines.append(f"  Product: {d.product_name}")
        lines.append(f"  Model: {d.model}")
        if d.oem_model:
            lines.append(f"  OEM Model: {d.oem_model}")
        lines.append(f"  Status: {d.connection_status}")
        if d.lan_ip:
            lines.append(f"  LAN IP: {d.lan_ip}")
        if d.connected_at:
            lines.append(f"  Last connected: {d.connected_at}")
        lines.append("")

    if len(devices) == 1:
        lines.append(f"Auto-selected device: {devices[0].dsn}")

    return "\n".join(lines)


def format_power_on(result: CommandResult) -> str:
    return f"Power-on command sent.\nResponse: {result.model_dump(exclude_none=True)}"


def format_status(status: MachineStatus) -> str:
    lines = ["Machine Status:\n"]
    for field, label in STATUS_LABELS.items():
        value = getattr(status, field)
        if value is None:
            lines.append(f"  {label}: (unavailable)")
        elif field == "descaling_progress_pct" and isinstance(value, int):
            if value > 100:
                lines.append(
                    f"  {label}: {value}% — DESCALING OVERDUE "
                    f"({value - 100}% past threshold)"
                )
            else:
                lines.append(f"  {label}: {value}%")
        else:
            lines.append(f"  {label}: {value}")
    return "\n".join(lines)


def format_properties(props: list[DeviceProperty]) -> str:
    if not props:
        return "No properties found on this device."

    inputs = [p for p in props if p.direction == "input"]
    outputs = [p for p in props if p.direction == "output"]
    others = [p for p in props if p.direction not in ("input", "output")]

    lines = [f"Device properties ({len(props)} total):\n"]

    if outputs:
        lines.append(f"--- Status properties (readable, {len(outputs)}) ---")
        for p in outputs:
            lines.append(f"  {p.name} = {_truncate(p.value)}  [{p.type}]")
        lines.append("")

    if inputs:
        lines.append(f"--- Command properties (writable, {len(inputs)}) ---")
        for p in inputs:
            lines.append(f"  {p.name} = {_truncate(p.value)}  [{p.type}]")
        lines.append("")

    if others:
        lines.append(f"--- Other properties ({len(others)}) ---")
        for p in others:
            lines.append(f"  {p.name} = {_truncate(p.value)}  [{p.type}]")
        lines.append("")

    return "\n".join(lines)


def format_brew_result(result: BrewResult) -> str:
    return (
        f"Brewing {result.beverage_name}!\n"
        f"Command sent successfully.\nResponse: {result.result.model_dump(exclude_none=True)}"
    )


def format_beverages(beverages: dict[int, str]) -> str:
    lines = ["Available beverages:\n"]
    for recipe_id, name in beverages.items():
        lines.append(f"  {name} (ID 0x{recipe_id:02X})")
    lines.append(f"\n{len(beverages)} beverages ready to brew.")
    return "\n".join(lines)


def beverages_to_json_payload(beverages: dict[int, str]) -> list[dict[str, Any]]:
    """Convert ``{recipe_id: name}`` to JSON-friendly list of records."""
    return [
        {"recipe_id": rid, "recipe_id_hex": f"0x{rid:02X}", "name": name}
        for rid, name in beverages.items()
    ]


def status_to_json_payload(status: MachineStatus) -> dict[str, Any]:
    """Flatten status to ``{label: value_or_null}``."""
    return {label: getattr(status, field) for field, label in STATUS_LABELS.items()}


def properties_to_json_payload(
    props: list[DeviceProperty],
) -> dict[str, dict[str, Any]]:
    """Group properties by direction."""
    payload: dict[str, dict[str, Any]] = {
        "outputs": {p.name: p.value for p in props if p.direction == "output"},
        "inputs": {p.name: p.value for p in props if p.direction == "input"},
    }
    other = {p.name: p.value for p in props if p.direction not in ("input", "output")}
    if other:
        payload["other"] = other
    return payload


def to_json(obj: Any) -> str:
    """Serialize API return values to an indented JSON string."""
    return _JSON_ADAPTER.dump_json(obj, indent=2).decode("utf-8")
