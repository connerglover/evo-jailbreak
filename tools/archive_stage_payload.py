"""Decode a staged native payload from an archived Python module on the host.

This parser is deliberately narrow. It is a fixture oracle for recovery work,
not a calculator-side installer or a general Python interpreter.
"""

from __future__ import annotations

import ast
import re

from archive_checkpoint_scan import ArchiveEntry, python_source


STAGE_SOURCE = re.compile(
    rb"# Emulator-only (?:layout-relative stage; never use on hardware\."
    rb"|staged module \.*)\r?\n"
    rb"PAYLOAD = (b'(?:\\x[0-9a-fA-F]{2})+')\r?\n\Z"
)


def decode_source(source: bytes) -> bytes:
    match = STAGE_SOURCE.fullmatch(source)
    if match is None:
        raise ValueError("invalid staged payload source")
    payload = ast.literal_eval(match.group(1).decode("ascii"))
    if not 64 <= len(payload) <= 8192 or len(payload) % 4:
        raise ValueError("invalid staged payload length")
    return payload


def decode_record(flash: bytes, entry: ArchiveEntry) -> bytes:
    if not re.fullmatch(r"DYSTG(?:[0-9]|1[0-9]|2[0-3])", entry.name):
        raise ValueError("not a data stage")
    return decode_source(python_source(flash, entry))
