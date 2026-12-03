"""Tests for the Typer CLI."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import respx
from httpx import Response
from typer.testing import CliRunner

from delonghi_mcp.cli import app
from delonghi_mcp.exceptions import DeLonghiMCPError
from delonghi_mcp.models import (
    BrewResult,
    CommandResult,
    DeviceInfo,
    DeviceProperty,
    MachineStatus,
)

runner = CliRunner()


@pytest.fixture
def mock_api() -> Iterator[MagicMock]:
    api = MagicMock()
    api.list_devices = AsyncMock()
    api.get_machine_status = AsyncMock()
    api.get_all_properties = AsyncMock()
    api.power_on = AsyncMock()
    api.list_beverages = AsyncMock()
    api.brew = AsyncMock()

    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=api)
    context.__aexit__ = AsyncMock(return_value=None)

    with patch("delonghi_mcp.cli.DeLonghiAPI.open", return_value=context):
        yield api


def test_devices_prints_formatted_list(mock_api: MagicMock) -> None:
    mock_api.list_devices.return_value = [
        DeviceInfo(
            dsn="AC000W123456",
            device_id=42,
            product_name="DeLonghi Eletta Explore",
            model="ECAM550.65.S",
            connection_status="Online",
        )
    ]
    result = runner.invoke(app, ["devices"])
    assert result.exit_code == 0
    assert "AC000W123456" in result.output
    assert "DeLonghi Eletta Explore" in result.output
    assert "Auto-selected device: AC000W123456" in result.output


def test_devices_empty_list(mock_api: MagicMock) -> None:
    mock_api.list_devices.return_value = []
    result = runner.invoke(app, ["devices"])
    assert result.exit_code == 0
    assert "No devices found" in result.output


def test_status_formats_properties(mock_api: MagicMock) -> None:
    mock_api.get_machine_status.return_value = MachineStatus(descaling_progress_pct=42)
    result = runner.invoke(app, ["status", "--dsn", "AC000W123"])
    assert result.exit_code == 0
    assert "42%" in result.output
    mock_api.get_machine_status.assert_awaited_once_with("AC000W123")


def test_status_flags_descaling_overdue(mock_api: MagicMock) -> None:
    mock_api.get_machine_status.return_value = MachineStatus(descaling_progress_pct=120)
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0
    assert "DESCALING OVERDUE" in result.output
    assert "20% past threshold" in result.output


def test_properties_split_input_output_and_other(mock_api: MagicMock) -> None:
    mock_api.get_all_properties.return_value = [
        DeviceProperty(name="app_device_status", value="RUN", direction="output"),
        DeviceProperty(name="app_data_request", value="", direction="input"),
        DeviceProperty(name="mystery_prop", value=123, direction="unknown"),
    ]
    result = runner.invoke(app, ["properties"])
    assert result.exit_code == 0
    assert "Status properties" in result.output
    assert "Command properties" in result.output
    assert "Other properties" in result.output
    assert "app_device_status" in result.output
    assert "app_data_request" in result.output
    assert "mystery_prop" in result.output


def test_power_on(mock_api: MagicMock) -> None:
    mock_api.power_on.return_value = CommandResult(value="ok")
    result = runner.invoke(app, ["power-on"])
    assert result.exit_code == 0
    assert "Power-on command sent" in result.output


def test_beverages(mock_api: MagicMock) -> None:
    mock_api.list_beverages.return_value = {0x01: "espresso", 0x07: "cappuccino"}
    result = runner.invoke(app, ["beverages"])
    assert result.exit_code == 0
    assert "espresso (ID 0x01)" in result.output
    assert "cappuccino (ID 0x07)" in result.output
    assert "2 beverages ready to brew" in result.output


def test_brew_forwards_overrides(mock_api: MagicMock) -> None:
    mock_api.brew.return_value = BrewResult(
        beverage_name="espresso",
        recipe_id=0x01,
        result=CommandResult(value="ok"),
    )
    result = runner.invoke(
        app,
        [
            "brew",
            "espresso",
            "--coffee-ml",
            "40",
            "--intensity",
            "4",
        ],
    )
    assert result.exit_code == 0
    assert "Brewing espresso" in result.output
    mock_api.brew.assert_awaited_once_with(
        "espresso",
        None,
        coffee_quantity_ml=40,
        milk_quantity_ml=None,
        water_quantity_ml=None,
        intensity=4,
    )


def test_brew_rejects_out_of_bounds_at_cli_edge(mock_api: MagicMock) -> None:
    result = runner.invoke(app, ["brew", "espresso", "--intensity", "9"])
    assert result.exit_code == 2
    mock_api.brew.assert_not_awaited()


def test_brew_unknown_beverage_exits_nonzero(mock_api: MagicMock) -> None:
    mock_api.brew.side_effect = ValueError("Unknown beverage 'flatwhitemocha'.")
    result = runner.invoke(app, ["brew", "flatwhitemocha"])
    assert result.exit_code == 1
    assert "ERROR" in result.output
    assert "Unknown beverage" in result.output


def test_delonghi_error_exits_nonzero(mock_api: MagicMock) -> None:
    mock_api.list_devices.side_effect = DeLonghiMCPError("Not authenticated")
    result = runner.invoke(app, ["devices"])
    assert result.exit_code == 1
    assert "ERROR" in result.stderr
    assert "Not authenticated" in result.stderr


def test_devices_json(mock_api: MagicMock) -> None:
    mock_api.list_devices.return_value = [
        DeviceInfo(
            dsn="AC000W123456",
            device_id=42,
            product_name="DeLonghi Eletta Explore",
            model="ECAM550.65.S",
            connection_status="Online",
        )
    ]
    result = runner.invoke(app, ["devices", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert isinstance(payload, list)
    assert payload[0]["dsn"] == "AC000W123456"
    assert payload[0]["product_name"] == "DeLonghi Eletta Explore"
    assert payload[0]["connection_status"] == "Online"


def test_beverages_json(mock_api: MagicMock) -> None:
    mock_api.list_beverages.return_value = {0x01: "espresso", 0x07: "cappuccino"}
    result = runner.invoke(app, ["beverages", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert isinstance(payload, list)
    assert payload == [
        {"recipe_id": 1, "recipe_id_hex": "0x01", "name": "espresso"},
        {"recipe_id": 7, "recipe_id_hex": "0x07", "name": "cappuccino"},
    ]


def test_error_json_emits_stderr_object(mock_api: MagicMock) -> None:
    mock_api.list_devices.side_effect = DeLonghiMCPError("Not authenticated")
    result = runner.invoke(app, ["devices", "--json"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert json.loads(result.stderr) == {"error": "Not authenticated"}


def test_status_json_flattens_to_label_value(mock_api: MagicMock) -> None:
    mock_api.get_machine_status.return_value = MachineStatus(
        machine_status="RUN",
        descaling_progress_pct=42,
    )
    result = runner.invoke(app, ["status", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["Machine Status"] == "RUN"
    assert payload["Descaling Progress (%)"] == 42
    assert payload["Filter Usage (%)"] is None


def test_properties_json_groups_by_direction(mock_api: MagicMock) -> None:
    mock_api.get_all_properties.return_value = [
        DeviceProperty(name="app_device_status", value="RUN", direction="output"),
        DeviceProperty(name="d510_ground_cnt_percentage", value=71, direction="output"),
        DeviceProperty(name="app_data_request", value="", direction="input"),
    ]
    result = runner.invoke(app, ["properties", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload == {
        "outputs": {"app_device_status": "RUN", "d510_ground_cnt_percentage": 71},
        "inputs": {"app_data_request": ""},
    }


@respx.mock
def test_cli_status_end_to_end_without_api_mock(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DELONGHI_AYLA_SSO_TOKEN", "test-sso-token")
    monkeypatch.setenv("DELONGHI_EMAIL", "")
    monkeypatch.setenv("DELONGHI_PASSWORD", "")
    monkeypatch.setenv("DELONGHI_AYLA_AUTH_BASE_URL", "https://auth.test.example.com")
    monkeypatch.setenv("DELONGHI_AYLA_ADS_BASE_URL", "https://ads.test.example.com")
    monkeypatch.setenv("DELONGHI_TOKEN_FILE", str(tmp_path / "token.json"))

    respx.post("https://auth.test.example.com/api/v1/token_sign_in").mock(
        return_value=Response(200, json={"access_token": "tok", "refresh_token": "ref"})
    )
    respx.get("https://ads.test.example.com/apiv1/devices.json").mock(
        return_value=Response(
            200,
            json=[
                {
                    "device": {
                        "dsn": "DSN001",
                        "id": 1,
                        "product_name": "Eletta Explore",
                        "model": "ECAM450",
                    }
                }
            ],
        )
    )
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
                        "value": 35,
                        "direction": "output",
                    }
                },
            ],
        )
    )

    result = runner.invoke(app, ["status", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["Machine Status"] == "RUN"
    assert payload["Descaling Progress (%)"] == 35
