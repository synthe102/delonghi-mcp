"""Tests for the binary protocol module."""

from __future__ import annotations

import base64
import struct

import pytest

from delonghi_mcp.protocol import (
    BrewParams,
    ParamType,
    build_brew_command,
    build_connect_command,
    crc16_ccitt,
    extract_device_suffix,
    parse_stored_recipe,
    parse_tv_pairs,
    stored_to_brew_params,
)

CAPTURED_BREW_PARAMS: dict[int, bytes] = {
    0x01: bytes(
        [0x01, 0x00, 0x28, 0x02, 0x04, 0x08, 0x00, 0x1B, 0x01, 0x27, 0x01, 0x06]
    ),
    0x02: bytes([0x01, 0x00, 0xB4, 0x02, 0x02, 0x1B, 0x01, 0x27, 0x01, 0x06]),
}


def test_crc16_ccitt_known_recipe() -> None:
    data = base64.b64decode("0BKm8AEBCAABACgbAQIEGQFnbg==")
    crc_stored = struct.unpack(">H", data[-2:])[0]
    crc_calc = crc16_ccitt(data[:-2])
    assert crc_calc == crc_stored


def test_crc16_ccitt_regular_recipe() -> None:
    data = base64.b64decode("0BCm8AECGQEbAQEAtAICL7A=")
    crc_stored = struct.unpack(">H", data[-2:])[0]
    crc_calc = crc16_ccitt(data[:-2])
    assert crc_calc == crc_stored


def test_parse_stored_recipe_espresso() -> None:
    recipe = parse_stored_recipe("0BKm8AEBCAABACgbAQIEGQFnbg==")
    assert recipe.profile_id == 0x01
    assert recipe.recipe_id == 0x01
    assert len(recipe.params) > 0


def test_parse_stored_recipe_regular() -> None:
    recipe = parse_stored_recipe("0BCm8AECGQEbAQEAtAICL7A=")
    assert recipe.profile_id == 0x01
    assert recipe.recipe_id == 0x02


def test_parse_stored_recipe_rejects_short_packet() -> None:
    short = base64.b64encode(b"\xd0\x03\xa6\xf0").decode("ascii")
    with pytest.raises(ValueError, match="too short"):
        parse_stored_recipe(short)


def test_parse_stored_recipe_rejects_wrong_start_marker() -> None:
    raw = bytearray(base64.b64decode("0BCm8AECGQEbAQEAtAICL7A="))
    raw[0] = 0x0D
    with pytest.raises(ValueError, match="start marker"):
        parse_stored_recipe(base64.b64encode(raw).decode("ascii"))


def test_parse_stored_recipe_rejects_wrong_length_byte() -> None:
    raw = bytearray(base64.b64decode("0BCm8AECGQEbAQEAtAICL7A="))
    raw[1] = 0xFF
    with pytest.raises(ValueError, match="length"):
        parse_stored_recipe(base64.b64encode(raw).decode("ascii"))


def test_parse_stored_recipe_rejects_wrong_type_marker() -> None:
    raw = bytearray(base64.b64decode("0BCm8AECGQEbAQEAtAICL7A="))
    raw[2] = 0x83
    with pytest.raises(ValueError, match="type marker"):
        parse_stored_recipe(base64.b64encode(raw).decode("ascii"))


def test_parse_stored_recipe_rejects_bad_crc() -> None:
    raw = bytearray(base64.b64decode("0BCm8AECGQEbAQEAtAICL7A="))
    raw[-1] ^= 0xFF
    with pytest.raises(ValueError, match="CRC"):
        parse_stored_recipe(base64.b64encode(raw).decode("ascii"))


def test_extract_device_suffix() -> None:
    suffix = extract_device_suffix("adEoVgAZp6k=")
    assert suffix == bytes([0x00, 0x19, 0xA7, 0xA9])


def test_extract_device_suffix_rejects_short_payload() -> None:
    short = base64.b64encode(b"\x01\x02").decode("ascii")
    with pytest.raises(ValueError, match="too short"):
        extract_device_suffix(short)


def test_build_commands_reject_invalid_suffix_length() -> None:
    recipe = parse_stored_recipe("0BKm8AEBCAABACgbAQIEGQFnbg==")
    brew = stored_to_brew_params(recipe.params)
    with pytest.raises(ValueError, match="4 bytes"):
        build_brew_command(0x01, brew, b"\x00\x19")
    with pytest.raises(ValueError, match="4 bytes"):
        build_connect_command(b"\x00\x19")


def test_build_brew_command_crc_valid() -> None:
    recipe = parse_stored_recipe("0BKm8AEBCAABACgbAQIEGQFnbg==")
    brew = stored_to_brew_params(recipe.params)
    suffix = bytes([0x00, 0x19, 0xA7, 0xA9])
    timestamp = 1775315296

    cmd_b64 = build_brew_command(0x01, brew, suffix, timestamp)
    cmd = base64.b64decode(cmd_b64)

    assert cmd[0] == 0x0D

    n = cmd[1]
    crc_input = cmd[: n - 1]
    crc_stored = struct.unpack(">H", cmd[n - 1 : n + 1])[0]
    crc_calc = crc16_ccitt(crc_input)
    assert crc_calc == crc_stored

    trailer = cmd[n + 1 :]
    ts = struct.unpack(">I", trailer[:4])[0]
    assert ts == timestamp
    assert trailer[4:] == suffix


def test_build_brew_command_reproduces_captured_espresso() -> None:
    recipe = parse_stored_recipe("0BKm8AEBCAABACgbAQIEGQFnbg==")
    brew = stored_to_brew_params(recipe.params)
    suffix = bytes([0x00, 0x19, 0xA7, 0xA9])
    timestamp = 1775315296

    cmd_b64 = build_brew_command(0x01, brew, suffix, timestamp)
    assert cmd_b64 == "DROD8AEDAQAoAgQIABsBJwEGNT9p0SlgABmnqQ=="


def test_build_brew_command_reproduces_captured_regular() -> None:
    recipe = parse_stored_recipe("0BCm8AECGQEbAQEAtAICL7A=")
    brew = stored_to_brew_params(recipe.params)
    suffix = bytes([0x00, 0x19, 0xA7, 0xA9])
    timestamp = 1775315400

    cmd_b64 = build_brew_command(0x02, brew, suffix, timestamp)
    assert cmd_b64 == "DRGD8AIDAQC0AgIbAScBBhKpadEpyAAZp6k="


def test_parse_tv_pairs_espresso() -> None:
    recipe = parse_stored_recipe("0BKm8AEBCAABACgbAQIEGQFnbg==")
    pairs = parse_tv_pairs(recipe.params)
    assert len(pairs) == 5
    assert pairs[0] == (0x08, b"\x00")
    assert pairs[1] == (ParamType.COFFEE_ML, b"\x00\x28")
    assert pairs[2] == (0x1B, b"\x01")
    assert pairs[3] == (ParamType.INTENSITY, b"\x04")
    assert pairs[4] == (ParamType.STORED_META, b"\x01")


def test_parse_tv_pairs_rejects_truncated_quantity() -> None:
    with pytest.raises(ValueError, match="Truncated TV pair"):
        parse_tv_pairs(bytes([ParamType.COFFEE_ML, 0x00]))


def test_parse_tv_pairs_rejects_truncated_single_byte() -> None:
    with pytest.raises(ValueError, match="Truncated TV pair"):
        parse_tv_pairs(bytes([ParamType.INTENSITY]))


def test_stored_to_brew_params_espresso() -> None:
    recipe = parse_stored_recipe("0BKm8AEBCAABACgbAQIEGQFnbg==")
    assert stored_to_brew_params(recipe.params).to_bytes() == CAPTURED_BREW_PARAMS[0x01]


def test_stored_to_brew_params_regular() -> None:
    recipe = parse_stored_recipe("0BCm8AECGQEbAQEAtAICL7A=")
    assert stored_to_brew_params(recipe.params).to_bytes() == CAPTURED_BREW_PARAMS[0x02]


@pytest.mark.parametrize(
    "b64,expected_recipe_id",
    [
        ("0Bem8AEHCwIcAhkBAQBBGwECAwkA0340", 0x07),
        ("0BCm8AEQHAEZAQ8AlhsB3AU=", 0x10),
        ("0BKm8AEWHAEZAQ8AlhsBDQEtxQ==", 0x16),
        ("0BOm8AEyGQEBACgPAFobAQIBvk0=", 0x32),
        ("0BOm8AFQG/8ZAQEAXw8BBAIBouM=", 0x50),
        ("0BCm8AF4GQEBAHgbAQIBcEs=", 0x78),
    ],
)
def test_stored_to_brew_params_various(b64: str, expected_recipe_id: int) -> None:
    recipe = parse_stored_recipe(b64)
    assert recipe.recipe_id == expected_recipe_id
    brew = stored_to_brew_params(recipe.params)
    raw = brew.to_bytes()
    assert raw[-1:] == b"\x06"
    assert b"\x27\x01" in raw
    types = [t for t, _ in brew.pairs]
    assert ParamType.STORED_META not in types
    assert ParamType.BREW_FLAG in types
    assert types == sorted(types)


def _espresso_brew_params() -> BrewParams:
    recipe = parse_stored_recipe("0BKm8AEBCAABACgbAQIEGQFnbg==")
    return stored_to_brew_params(recipe.params)


def test_brew_params_with_overrides_coffee_quantity() -> None:
    original = _espresso_brew_params()
    modified = original.with_overrides({ParamType.COFFEE_ML: 60})
    qty_pair = next(v for t, v in modified.pairs if t == ParamType.COFFEE_ML)
    assert qty_pair == b"\x00\x3c"
    orig_qty = next(v for t, v in original.pairs if t == ParamType.COFFEE_ML)
    assert orig_qty == b"\x00\x28"


def test_brew_params_with_overrides_intensity() -> None:
    original = _espresso_brew_params()
    modified = original.with_overrides({ParamType.INTENSITY: 2})
    intensity_pair = next(v for t, v in modified.pairs if t == ParamType.INTENSITY)
    assert intensity_pair == b"\x02"


def test_brew_params_with_overrides_milk_quantity() -> None:
    recipe = parse_stored_recipe("0Bem8AEHCwIcAhkBAQBBGwECAwkA0340")
    brew = stored_to_brew_params(recipe.params)
    modified = brew.with_overrides({ParamType.MILK_ML: 150})
    milk_pair = next(v for t, v in modified.pairs if t == ParamType.MILK_ML)
    assert milk_pair == b"\x00\x96"


def test_brew_params_with_overrides_multiple() -> None:
    original = _espresso_brew_params()
    modified = original.with_overrides(
        {ParamType.COFFEE_ML: 50, ParamType.INTENSITY: 3}
    )
    qty = next(v for t, v in modified.pairs if t == ParamType.COFFEE_ML)
    intensity = next(v for t, v in modified.pairs if t == ParamType.INTENSITY)
    assert qty == b"\x00\x32"
    assert intensity == b"\x03"


def test_brew_params_with_overrides_absent_type_raises() -> None:
    original = _espresso_brew_params()
    with pytest.raises(ValueError, match="0x09"):
        original.with_overrides({ParamType.MILK_ML: 100})


def test_brew_params_with_overrides_preserves_structure() -> None:
    original = _espresso_brew_params()
    modified = original.with_overrides({ParamType.COFFEE_ML: 80})
    raw = modified.to_bytes()
    assert raw[-1:] == b"\x06"
    assert b"\x27\x01" in raw
    types = [t for t, _ in modified.pairs]
    assert types == sorted(types)
