"""Minimal protobuf reader/writer for Willow player saves."""

from __future__ import annotations

import io
import struct
from typing import Any


class ProtoError(ValueError):
    pass


def read_varint(buf: io.BytesIO) -> int:
    value = 0
    offset = 0
    while True:
        raw = buf.read(1)
        if not raw:
            raise ProtoError("truncated varint")
        byte = raw[0]
        value |= (byte & 0x7F) << offset
        if (byte & 0x80) == 0:
            return value
        offset += 7
        if offset > 63:
            raise ProtoError("varint too long")


def write_varint(buf: io.BytesIO, value: int) -> None:
    number = int(value)
    if number < 0:
        number &= (1 << 64) - 1
    while number > 0x7F:
        buf.write(bytes([0x80 | (number & 0x7F)]))
        number >>= 7
    buf.write(bytes([number]))


def read_value(buf: io.BytesIO, wire_type: int) -> Any:
    if wire_type == 0:
        return read_varint(buf)
    if wire_type == 1:
        data = buf.read(8)
        if len(data) != 8:
            raise ProtoError("truncated fixed64")
        return struct.unpack("<Q", data)[0]
    if wire_type == 2:
        length = read_varint(buf)
        data = buf.read(length)
        if len(data) != length:
            raise ProtoError("truncated length-delimited field")
        return data
    if wire_type == 5:
        data = buf.read(4)
        if len(data) != 4:
            raise ProtoError("truncated fixed32")
        return struct.unpack("<I", data)[0]
    raise ProtoError(f"unsupported wire type {wire_type}")


def write_value(buf: io.BytesIO, wire_type: int, value: Any) -> None:
    if wire_type == 0:
        write_varint(buf, int(value))
        return
    if wire_type == 1:
        buf.write(struct.pack("<Q", int(value)))
        return
    if wire_type == 2:
        raw = value.encode("utf-8") if isinstance(value, str) else bytes(value)
        write_varint(buf, len(raw))
        buf.write(raw)
        return
    if wire_type == 5:
        buf.write(struct.pack("<I", int(value)))
        return
    raise ProtoError(f"unsupported wire type {wire_type}")


def read_fields(data: bytes) -> list[tuple[int, int, Any]]:
    buf = io.BytesIO(data)
    fields: list[tuple[int, int, Any]] = []
    end = len(data)
    while buf.tell() < end:
        key = read_varint(buf)
        field_number = key >> 3
        wire_type = key & 7
        fields.append((field_number, wire_type, read_value(buf, wire_type)))
    return fields


def write_fields(fields: list[tuple[int, int, Any]]) -> bytes:
    buf = io.BytesIO()
    for field_number, wire_type, value in fields:
        write_varint(buf, (int(field_number) << 3) | int(wire_type))
        write_value(buf, int(wire_type), value)
    return buf.getvalue()


def first_value(fields: list[tuple[int, int, Any]], field_number: int, default: Any = None) -> Any:
    for number, _wire, value in fields:
        if number == field_number:
            return value
    return default


def replace_first(fields: list[tuple[int, int, Any]], field_number: int, wire_type: int, value: Any) -> None:
    for index, (number, _wire, _value) in enumerate(fields):
        if number == field_number:
            fields[index] = (field_number, wire_type, value)
            return
    fields.append((field_number, wire_type, value))


def read_packed_varints(data: bytes) -> list[int]:
    buf = io.BytesIO(data)
    values: list[int] = []
    while buf.tell() < len(data):
        values.append(read_varint(buf))
    return values


def write_packed_varints(values: list[int]) -> bytes:
    buf = io.BytesIO()
    for value in values:
        write_varint(buf, int(value))
    return buf.getvalue()
