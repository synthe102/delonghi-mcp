"""Typer CLI for controlling a De'Longhi coffee machine."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

import typer

from delonghi_mcp.api import DeLonghiAPI
from delonghi_mcp.exceptions import DeLonghiMCPError
from delonghi_mcp.formatting import (
    beverages_to_json_payload,
    format_beverages,
    format_brew_result,
    format_devices,
    format_power_on,
    format_properties,
    format_status,
    properties_to_json_payload,
    status_to_json_payload,
    to_json,
)

app = typer.Typer(
    name="delonghi",
    help="Control a De'Longhi coffee machine from the shell.",
    no_args_is_help=True,
    add_completion=False,
)

DsnOption = Annotated[
    str | None,
    typer.Option("--dsn", help="Device serial number. Uses auto-selected device if omitted."),
]

JsonOption = Annotated[
    bool,
    typer.Option("--json", help="Emit JSON to stdout; errors become JSON on stderr."),
]


def _run_command[T](
    action: Callable[[DeLonghiAPI], Awaitable[T]],
    formatter: Callable[[T], str],
    *,
    json_output: bool = False,
    json_transform: Callable[[T], Any] | None = None,
) -> None:
    async def _impl() -> str:
        async with DeLonghiAPI.open() as api:
            data = await action(api)
        if json_output:
            payload = json_transform(data) if json_transform is not None else data
            return to_json(payload)
        return formatter(data)

    try:
        typer.echo(asyncio.run(_impl()))
    except (DeLonghiMCPError, ValueError) as e:
        if json_output:
            typer.echo(json.dumps({"error": str(e)}), err=True)
        else:
            typer.echo(f"ERROR: {e}", err=True)
        raise typer.Exit(code=1) from e


@app.command()
def devices(json_output: JsonOption = False) -> None:
    """List all De'Longhi coffee machines on the account."""
    _run_command(lambda api: api.list_devices(), format_devices, json_output=json_output)


@app.command("power-on")
def power_on(dsn: DsnOption = None, json_output: JsonOption = False) -> None:
    """Wake the coffee machine from standby."""
    _run_command(
        lambda api: api.power_on(dsn), format_power_on, json_output=json_output
    )


@app.command()
def status(dsn: DsnOption = None, json_output: JsonOption = False) -> None:
    """Show the machine's current status."""
    _run_command(
        lambda api: api.get_machine_status(dsn),
        format_status,
        json_output=json_output,
        json_transform=status_to_json_payload,
    )


@app.command()
def properties(dsn: DsnOption = None, json_output: JsonOption = False) -> None:
    """Dump every property the machine exposes."""
    _run_command(
        lambda api: api.get_all_properties(dsn),
        format_properties,
        json_output=json_output,
        json_transform=properties_to_json_payload,
    )


@app.command()
def beverages(dsn: DsnOption = None, json_output: JsonOption = False) -> None:
    """List beverages available on the machine."""
    _run_command(
        lambda api: api.list_beverages(dsn),
        format_beverages,
        json_output=json_output,
        json_transform=beverages_to_json_payload,
    )


@app.command()
def brew(
    beverage: Annotated[str, typer.Argument(help="Beverage name, e.g. 'espresso'.")],
    dsn: DsnOption = None,
    coffee_ml: Annotated[
        int | None,
        typer.Option("--coffee-ml", min=1, max=999, help="Coffee amount in ml (1-999)."),
    ] = None,
    milk_ml: Annotated[
        int | None,
        typer.Option("--milk-ml", min=1, max=999, help="Milk amount in ml (1-999)."),
    ] = None,
    water_ml: Annotated[
        int | None,
        typer.Option("--water-ml", min=1, max=999, help="Water amount in ml (1-999)."),
    ] = None,
    intensity: Annotated[
        int | None,
        typer.Option(
            "--intensity",
            min=1,
            max=5,
            help="Coffee strength from 1 (mild) to 5 (extra strong).",
        ),
    ] = None,
    json_output: JsonOption = False,
) -> None:
    """Brew a beverage, optionally overriding recipe parameters."""
    _run_command(
        lambda api: api.brew(
            beverage,
            dsn,
            coffee_quantity_ml=coffee_ml,
            milk_quantity_ml=milk_ml,
            water_quantity_ml=water_ml,
            intensity=intensity,
        ),
        format_brew_result,
        json_output=json_output,
    )


if __name__ == "__main__":
    app()
