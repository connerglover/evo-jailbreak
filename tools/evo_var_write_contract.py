"""Host reference model for the proposed EVOP typed RAM-write request.

This module validates a wire format and models all-or-nothing decisions. It
does not call an OS allocator, mutate guest RAM, or enable an EVOP callback.
"""

from __future__ import annotations

from dataclasses import dataclass
import struct
from typing import Mapping


MAGIC = 0x52575645  # b"EVWR" as little-endian uint32
VERSION = 1
HEADER = struct.Struct("<I6H2I2H4B8s")
MAX_OBJECT = 1024
MAX_REQUEST = HEADER.size + 2 * MAX_OBJECT
RAM = 1
LIST = 1
APPVAR = 8
ABSENT = 1
EXACT = 2
CREATE_LIST = 1
REPLACE_LIST_ONE = 2
REPLACE_APPVAR_ONE = 3


class Conflict(ValueError):
    """Current variable, Archive name, or expected body differs."""


@dataclass(frozen=True)
class Request:
    operation: int
    type_id: int
    name: str
    expected_mode: int
    expected: bytes
    replacement: bytes
    offset: int = 0
    storage: int = RAM

    def encode(self) -> bytes:
        validate_shape(self)
        name = self.name.encode("ascii")
        head = HEADER.pack(MAGIC, VERSION, HEADER.size, self.operation,
                           self.type_id, self.storage, self.expected_mode,
                           len(self.replacement), self.offset,
                           len(self.expected), len(self.replacement),
                           len(name), 0, 0, 0, name.ljust(8, b"\0"))
        return head + self.expected + self.replacement


@dataclass(frozen=True)
class Variable:
    type_id: int
    storage: int
    body: bytes


def _list_values(body: bytes) -> tuple[int, ...]:
    if len(body) not in range(2, 17, 2):
        raise ValueError("small List must contain 1..8 uint16 values")
    values = struct.unpack("<" + "H" * (len(body) // 2), body)
    if any(value > 999 for value in values):
        raise ValueError("small List value exceeds 999")
    return values


def validate_shape(request: Request) -> None:
    if request.storage != RAM or not isinstance(request.name, str):
        raise ValueError("only named RAM requests are defined")
    try:
        name = request.name.encode("ascii")
    except UnicodeEncodeError as error:
        raise ValueError("name must be ASCII") from error
    if not 1 <= len(name) <= 8 or b"\0" in name:
        raise ValueError("name length or terminator differs")
    if (len(request.expected) > MAX_OBJECT or
            len(request.replacement) > MAX_OBJECT):
        raise ValueError("object exceeds 1024 bytes")
    if request.operation in (CREATE_LIST, REPLACE_LIST_ONE):
        if (request.type_id != LIST or len(name) != 5 or
                any(not 65 <= char <= 90 for char in name)):
            raise ValueError("List type or five-uppercase-letter name differs")
        replacement = _list_values(request.replacement)
        if request.operation == CREATE_LIST:
            if request.expected_mode != ABSENT or request.expected or request.offset:
                raise ValueError("List creation requires absent and no expected body")
        else:
            if request.expected_mode != EXACT:
                raise ValueError("List replacement requires exact expected body")
            expected = _list_values(request.expected)
            if len(expected) != len(replacement) or request.offset >= len(expected):
                raise ValueError("List shape or element offset differs")
            changed = [i for i, (old, new) in enumerate(zip(expected, replacement))
                       if old != new]
            if changed not in ([], [request.offset]) or any(
                    (old == 0) != (new == 0) for old, new in zip(expected, replacement)):
                raise ValueError("List request changes shape or multiple values")
    elif request.operation == REPLACE_APPVAR_ONE:
        if (request.type_id != APPVAR or request.expected_mode != EXACT or
                not 33 <= len(request.expected) == len(request.replacement) <= MAX_OBJECT or
                not 32 <= request.offset < len(request.expected) or
                not 65 <= name[0] <= 90 and not 97 <= name[0] <= 122 or
                any(not (65 <= char <= 90 or 97 <= char <= 122 or
                             48 <= char <= 57 or char == 95) for char in name)):
            raise ValueError("AppVar type, name, size, or body offset differs")
        changed = [i for i, (old, new) in enumerate(zip(request.expected,
                                                          request.replacement)) if old != new]
        if changed not in ([], [request.offset]):
            raise ValueError("AppVar request changes multiple bytes")
    else:
        raise ValueError("unsupported typed operation")


def decode(raw: bytes) -> Request:
    if not HEADER.size <= len(raw) <= MAX_REQUEST:
        raise ValueError("request byte count differs")
    (magic, version, header_bytes, operation, type_id, storage, expected_mode,
     object_bytes, offset, expected_bytes, replacement_bytes, name_length,
     r0, r1, r2, name_field) = HEADER.unpack_from(raw)
    if (magic != MAGIC or version != VERSION or header_bytes != HEADER.size or
            r0 or r1 or r2 or not 1 <= name_length <= 8 or
            any(name_field[name_length:]) or object_bytes != replacement_bytes or
            expected_bytes > MAX_OBJECT or replacement_bytes > MAX_OBJECT or
            len(raw) != HEADER.size + expected_bytes + replacement_bytes):
        raise ValueError("request header, reserved bytes, or length differs")
    try:
        name = name_field[:name_length].decode("ascii")
    except UnicodeDecodeError as error:
        raise ValueError("name must be ASCII") from error
    request = Request(operation, type_id, name, expected_mode,
                      raw[HEADER.size:HEADER.size + expected_bytes],
                      raw[HEADER.size + expected_bytes:], offset, storage)
    validate_shape(request)
    return request


def apply(request: Request, ram: Mapping[str, Variable],
          archived_names: set[str] | frozenset[str] = frozenset()
          ) -> tuple[dict[str, Variable], str]:
    """Plan and publish one host-model operation after all checks pass."""
    validate_shape(request)
    if request.name in archived_names:
        raise Conflict("Archive name collision")
    current = ram.get(request.name)
    wanted = Variable(request.type_id, RAM, request.replacement)
    if request.expected_mode == ABSENT:
        if current is not None:
            if current == wanted:
                return dict(ram), "already"
            raise Conflict("RAM name collision")
    else:
        if current is None or current.type_id != request.type_id or current.storage != RAM:
            raise Conflict("expected RAM type is absent")
        if current.body == request.replacement:
            return dict(ram), "already"
        if current.body != request.expected:
            raise Conflict("expected RAM value differs")
    result = dict(ram)
    result[request.name] = wanted
    return result, "changed"
