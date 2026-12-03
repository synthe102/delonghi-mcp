"""Binary protocol for De'Longhi Eletta Explore (DL-striker-cb).

Packet format:
    [0x0D] [len] [payload] [CRC16] [4B timestamp BE] [4B device suffix BE]

Where:
    - len = len(payload) + 3 (includes len byte itself + 2 CRC bytes)
    - CRC16 = CRC-16/CCITT (init=0x1D0F) over bytes [0:len-1]
    - timestamp = unix timestamp (uint32 big-endian)
    - device suffix = constant per-device identifier (from app_device_connected)
"""

from __future__ import annotations

import base64
import struct
import time
from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum


class ParamType(IntEnum):
    COFFEE_ML = 0x01
    INTENSITY = 0x02
    MILK_ML = 0x09
    WATER_ML = 0x0F
    STORED_META = 0x19
    BREW_FLAG = 0x27


QUANTITY_TYPES: frozenset[int] = frozenset(
    {ParamType.COFFEE_ML, ParamType.MILK_ML, ParamType.WATER_ML}
)


@dataclass(frozen=True, slots=True)
class StoredRecipe:
    profile_id: int
    recipe_id: int
    params: bytes


@dataclass(frozen=True, slots=True)
class BrewParams:
    pairs: tuple[tuple[int, bytes], ...]

    def to_bytes(self) -> bytes:
        return b"".join(bytes([t]) + v for t, v in self.pairs) + b"\x06"

    def with_overrides(self, overrides: Mapping[int, int]) -> BrewParams:
        updated = list(self.pairs)
        type_index = {t: i for i, (t, _) in enumerate(updated)}
        for type_code, value in overrides.items():
            if type_code not in type_index:
                raise ValueError(
                    f"Parameter type 0x{type_code:02X} not present in this recipe"
                )
            if type_code in QUANTITY_TYPES:
                if not (0 <= value <= 0xFFFF):
                    raise ValueError(
                        f"Quantity value out of uint16 range for type 0x{type_code:02X}: {value}"
                    )
                encoded = struct.pack(">H", value)
            else:
                if not (0 <= value <= 0xFF):
                    raise ValueError(
                        f"Value out of uint8 range for type 0x{type_code:02X}: {value}"
                    )
                encoded = bytes([value])
            updated[type_index[type_code]] = (type_code, encoded)
        return BrewParams(pairs=tuple(updated))


def crc16_ccitt(data: bytes, init: int = 0x1D0F) -> int:
    """Calculate CRC-16/CCITT checksum."""
    crc = init
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ 0x1021
            else:
                crc = crc << 1
            crc &= 0xFFFF
    return crc


def _build_packet(
    payload: bytes,
    device_suffix: bytes,
    timestamp: int | None = None,
) -> str:
    if len(device_suffix) != 4:
        raise ValueError(f"Device suffix must be 4 bytes, got {len(device_suffix)}")
    if timestamp is None:
        timestamp = int(time.time())

    length = len(payload) + 3
    crc_input = bytes([0x0D, length]) + payload
    crc = crc16_ccitt(crc_input)
    packet = (
        crc_input
        + struct.pack(">H", crc)
        + struct.pack(">I", timestamp)
        + device_suffix
    )
    return base64.b64encode(packet).decode("ascii")


def build_brew_command(
    recipe_id: int,
    recipe_params: BrewParams,
    device_suffix: bytes,
    timestamp: int | None = None,
) -> str:
    """Build a base64-encoded brew command packet."""
    payload = bytes([0x83, 0xF0, recipe_id, 0x03]) + recipe_params.to_bytes()
    return _build_packet(payload, device_suffix, timestamp)


def build_power_on_command(device_suffix: bytes, timestamp: int | None = None) -> str:
    """Build the power-on command (0x840F) to wake the machine from standby."""
    payload = bytes([0x84, 0x0F, 0x02, 0x01])
    return _build_packet(payload, device_suffix, timestamp)


def build_init_command(device_suffix: bytes, timestamp: int | None = None) -> str:
    """Build the initialization command (0xE8F0) sent before brew commands."""
    payload = bytes([0xE8, 0xF0, 0x00, 0xED, 0x7C])
    return _build_packet(payload, device_suffix, timestamp)


def build_connect_command(device_suffix: bytes, timestamp: int | None = None) -> str:
    """Build a connection handshake for app_device_connected."""
    if len(device_suffix) != 4:
        raise ValueError(f"Device suffix must be 4 bytes, got {len(device_suffix)}")
    if timestamp is None:
        timestamp = int(time.time())
    packet = struct.pack(">I", timestamp) + device_suffix
    return base64.b64encode(packet).decode("ascii")


def parse_stored_recipe(recipe_b64: str) -> StoredRecipe:
    """Parse and validate a stored per-profile recipe (d059-d231 properties)."""
    data = base64.b64decode(recipe_b64, validate=True)
    if len(data) < 8:
        raise ValueError(f"Stored recipe packet too short: {len(data)} bytes")
    if data[0] != 0xD0:
        raise ValueError(f"Invalid recipe start marker: 0x{data[0]:02X}")
    if data[1] != len(data) - 1:
        raise ValueError(
            f"Invalid recipe length: header={data[1]}, actual={len(data) - 1}"
        )
    if data[2:4] != b"\xa6\xf0":
        raise ValueError(f"Invalid recipe type marker: 0x{data[2:4].hex().upper()}")
    expected_crc = struct.unpack(">H", data[-2:])[0]
    actual_crc = crc16_ccitt(data[:-2])
    if actual_crc != expected_crc:
        raise ValueError(
            f"Invalid recipe CRC: expected 0x{expected_crc:04X}, got 0x{actual_crc:04X}"
        )
    return StoredRecipe(profile_id=data[4], recipe_id=data[5], params=data[6:-2])


def parse_tv_pairs(data: bytes) -> list[tuple[int, bytes]]:
    """Parse Type-Value pairs from recipe parameter bytes."""
    pairs: list[tuple[int, bytes]] = []
    i = 0
    while i < len(data):
        t = data[i]
        vlen = 2 if t in QUANTITY_TYPES else 1
        end = i + 1 + vlen
        if end > len(data):
            raise ValueError(f"Truncated TV pair for type 0x{t:02X}")
        pairs.append((t, data[i + 1 : end]))
        i = end
    return pairs


def stored_to_brew_params(stored_params: bytes) -> BrewParams:
    """Convert stored recipe parameters to sorted brew command parameters."""
    pairs = [
        (t, v)
        for t, v in parse_tv_pairs(stored_params)
        if t != ParamType.STORED_META
    ]
    pairs.append((int(ParamType.BREW_FLAG), b"\x01"))
    pairs.sort(key=lambda x: x[0])
    return BrewParams(pairs=tuple(pairs))


def extract_device_suffix(app_device_connected_b64: str) -> bytes:
    """Extract the 4-byte device suffix from app_device_connected."""
    data = base64.b64decode(app_device_connected_b64, validate=True)
    if len(data) < 4:
        raise ValueError(
            f"app_device_connected payload too short for suffix: {len(data)} bytes"
        )
    return data[-4:]


RECIPE_NAMES: dict[int, str] = {
    0x01: "Espresso",
    0x02: "Regular Coffee",
    0x03: "Long Coffee",
    0x04: "2x Espresso",
    0x05: "Doppio+",
    0x06: "Americano",
    0x07: "Cappuccino",
    0x08: "Latte Macchiato",
    0x09: "Caffe Latte",
    0x0A: "Flat White",
    0x0B: "Espresso Macchiato",
    0x0C: "Hot Milk",
    0x0D: "Cappuccino Doppio+",
    0x0F: "Cappuccino Reverse",
    0x10: "Hot Water",
    0x16: "Tea",
    0x17: "Coffee Pot",
    0x18: "Cortado",
    0x1B: "Brew Over Ice",
    0x32: "Iced Americano",
    0x33: "Iced Cappuccino",
    0x34: "Iced Latte Macchiato",
    0x35: "Iced Cappuccino Mix",
    0x36: "Iced Flat White",
    0x37: "Iced Cold Milk",
    0x38: "Iced Caffe Latte",
    0x39: "Over Ice Espresso",
    0x50: "Mug Americano",
    0x51: "Mug Cappuccino",
    0x52: "Mug Latte Macchiato",
    0x53: "Mug Caffe Latte",
    0x54: "Mug Cappuccino Mix",
    0x55: "Mug Flat White",
    0x56: "Mug Hot Milk",
    0x64: "Iced Mug Over Ice",
    0x65: "Iced Mug Americano",
    0x66: "Iced Mug Cappuccino",
    0x67: "Iced Mug Latte Macchiato",
    0x68: "Iced Mug Caffe Latte",
    0x69: "Iced Mug Cappuccino Mix",
    0x6A: "Iced Mug Flat White",
    0x6B: "Iced Mug Cold Milk",
    0x78: "Cold Brew Coffee",
    0x79: "Cold Brew Espresso",
    0x7A: "Cold Brew Coffee Pot",
    0x7B: "Cold Brew Latte",
    0x7C: "Cold Brew Cappuccino",
    0x8C: "Cold Brew Mug",
    0x8D: "Cold Brew Latte Mug",
    0x8E: "Cold Brew Cappuccino Mug",
}

RECIPE_IDS: dict[str, int] = {v.lower(): k for k, v in RECIPE_NAMES.items()}

STATUS_PROPERTIES: dict[str, str] = {
    "app_device_status": "Machine Status",
    "d510_ground_cnt_percentage": "Grounds Container (%)",
    "d512_percentage_to_deca": "Descaling Progress (%)",
    "d513_percentage_usage_fltr": "Filter Usage (%)",
    "d550_water_calc_qty": "Water Calc Quantity",
    "d551_cnt_coffee_fondi": "Coffee Grounds Count",
    "d556_water_hardness": "Water Hardness",
    "d558_bev_cnt_desc_on": "Beverages Since Descale",
    "d701_tot_bev_b": "Total Beverages",
    "d704_tot_bev_espressi": "Total Espressos",
    "d706_tot_id2_coffee": "Total Coffees",
    "d710_tot_id7_capp": "Total Cappuccinos",
}
