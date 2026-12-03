# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
uv sync --all-groups        # Install all dependencies
uv run pytest -v            # Run all tests
uv run pytest tests/test_protocol.py -v  # Run a single test file
uv run pytest -k "test_crc" -v           # Run tests matching a pattern
uv run mcp dev src/delonghi_mcp/server.py  # Launch MCP Inspector for interactive testing
uv run delonghi-mcp         # Run the MCP server (stdio transport)
```

### Nix

The project includes a flake using [uv2nix](https://github.com/pyproject-nix/uv2nix).

```bash
nix develop                 # Dev shell with all deps + uv
nix build                   # Build the package
nix run                     # Run the MCP server
```

## Architecture

This is an MCP server that controls a De'Longhi Eletta Explore coffee maker through the Ayla Networks IoT cloud. The machine uses a proprietary binary protocol tunneled as base64 strings through Ayla device properties.

**Data flow:** Claude -> MCP (stdio) -> `server.py` -> `api.py` -> `ayla_client.py` -> httpx -> Ayla Cloud API -> Coffee Machine (WiFi)

### Key modules

- **`protocol.py`** — Binary packet construction and boundary validation: CRC-16/CCITT, brew/init/connect/power-on commands, `ParamType`, `StoredRecipe`, `BrewParams`, and recipe ID mappings. All commands go through `app_data_request` as base64-encoded binary. `stored_to_brew_params()` converts stored TV pairs into typed `BrewParams`; `BrewParams.with_overrides()` applies quantity/intensity overrides without re-parsing bytes.

- **`ayla_client.py`** — Async HTTP client for Ayla's REST API (stateless with respect to device selection; requires explicit `dsn`). Auth fallback chain: persisted refresh token -> email/password via Gigya (SAP Customer Data Cloud) -> raw SSO token. Persists the refresh token atomically (`0600`) to `$XDG_CACHE_HOME/delonghi-mcp/token.json` (configurable via `DELONGHI_TOKEN_FILE`) and evicts stale tokens on refresh failure. Translates `httpx` and malformed-payload errors into `AylaAPIError`.

- **`api.py`** — High-level async API (`DeLonghiAPI`) opened via `async with DeLonghiAPI.open()` or constructed with an `AylaClient`. Owns lazy DSN resolution, per-DSN suffix/recipe caching, the 3-step connection flow (handshake -> init -> command), recipe resolution, and brewing. Returns typed Pydantic models (`models.py`) and raises `DeLonghiMCPError` / `ValueError`.

- **`server.py` / `cli.py` / `formatting.py`** — Thin MCP (`MCPServer`) and Typer CLI shells over `DeLonghiAPI` sharing formatters and JSON serialization (`formatting.py`). MCP tools raise `ToolError` on domain/validation failures.

- **`config.py`** — Pydantic-settings loading credentials from env vars prefixed `DELONGHI_` into typed `GigyaCredentials | SsoCredentials | None`. `ayla_app_id` and `ayla_app_secret` ship with defaults extracted from the Coffee Link app, so users only need to supply `DELONGHI_EMAIL` and `DELONGHI_PASSWORD`.

### Binary protocol essentials

Packet: `[0x0D] [len] [payload] [CRC16] [4B timestamp BE] [4B device suffix BE]`

- `len = len(payload) + 3`
- CRC-16/CCITT (init 0x1D0F) over `[0x0D, len, ...payload]`
- Device suffix: constant 4 bytes extracted from `app_device_connected` property
- Stored recipe params (d059_rec_1_* properties) use **TV pairs** with different ordering than brew commands — `stored_to_brew_params()` handles the conversion (drop type 0x19, add type 0x27, sort ascending, append 0x06). Types 0x01/0x09/0x0F have 2-byte values (quantities in ml), others have 1-byte values. `override_brew_params()` can modify specific TV pair values (quantity/intensity) in the converted brew params before sending.
- Known TV pair types: `0x01` (coffee ml), `0x09` (milk ml), `0x0F` (water ml), `0x02` (intensity 1-5). Not all types are present in every recipe (e.g., espresso has no milk type).
- Known command opcodes: `0x83F0` (brew), `0xE8F0` (init), `0x840F` (power on), `0x950F` (read machine setting — sent by Coffee Link app when opening settings, not a write).

### Testing

Tests use `respx` to mock `httpx` requests. The `ayla_client` fixture in `conftest.py` uses an isolated temp-dir token file to avoid interfering with real credentials. Protocol tests verify CRC and reproduce captured commands byte-for-byte.
