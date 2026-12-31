"""Build an emulator-only terminal EVJOUR intent and hook activator.

The writer commits slot 42 first and writes the new GCFIXC magic last. It is
bound to one measured pre-terminal flash and cannot be used as a generic
calculator installer.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import struct

from archive_checkpoint_scan import ARCHIVE_FLOOR, ARCHIVE_TOP, entries
from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_combined_checkpoint_journal import SLOTS_AT, binding, read as read_journal, _token
from build_segmented_app_installer import fnv1a
from validate_combined_journal_archive_guest import INNER_AT


TEMPLATE = ROOT / "payload/combined_journal_terminal_guest.c.in"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _check_span(address: int, size: int) -> None:
    if (not isinstance(address, int) or not isinstance(size, int) or
            size <= 0 or size > ARCHIVE_TOP + 44 - ARCHIVE_FLOOR or
            address < ARCHIVE_FLOOR or address > ARCHIVE_TOP + 44 - size):
        raise ValueError("terminal guard span is outside Archive")


def _checked_constants(journal_header: int, journal_bytes: int, hook_data: int,
                       hook_bytes: int, hook_header: int, old_data: int,
                       old_length: int, old_header: int, slot_word: int,
                       *, stale_probe: bool = False) -> None:
    """Reject malformed generated C constants before any payload is built."""
    for label, address in (("journal", journal_header), ("hook data", hook_data),
                           ("hook header", hook_header), ("old data", old_data),
                           ("old header", old_header)):
        if (not isinstance(address, int) or address % 4 or
                address < ARCHIVE_FLOOR or address > ARCHIVE_TOP):
            raise ValueError(f"{label} address is outside aligned Archive")
    for label, size in (("journal", journal_bytes), ("hook", hook_bytes),
                        ("old", old_length)):
        if (not isinstance(size, int) or size <= 0 or size % 4 or
                size > ARCHIVE_TOP - ARCHIVE_FLOOR):
            raise ValueError(f"{label} size is outside aligned Archive")
    if (journal_header < ARCHIVE_FLOOR + journal_bytes + 44 or
            hook_data > ARCHIVE_TOP - hook_bytes or
            hook_header > ARCHIVE_TOP or
            old_data > ARCHIVE_TOP - old_length or
            old_header > ARCHIVE_TOP or
            hook_header != hook_data + hook_bytes or
            old_header != old_data + old_length or
            not isinstance(slot_word, int) or slot_word < 0 or
            slot_word + 1 >= journal_bytes // 4):
        raise ValueError("terminal constant geometry differs")
    slot_address = journal_header - journal_bytes + 4 * slot_word
    if ((not stale_probe and hook_header > slot_address - 4) or
            slot_address > ARCHIVE_TOP + 44 - 8):
        raise ValueError("terminal hash span geometry differs")


def build(output: Path, name: str, flash: bytes, manifest: dict,
          hook_data: bytes, hook_header: bytes, *, stop: int = 0,
          journal_header_override: int | None = None) -> dict:
    if not output.is_dir() or stop not in (0, 1, 2):
        raise ValueError("fresh output directory or stop boundary differs")
    digest, targets = binding(manifest, hook_data, hook_header)
    if len(targets) != 43 or manifest["stages"][-1]["label"] != "header-magic":
        raise ValueError("terminal stage geometry differs")
    journal_records = [item for item in entries(flash)
                       if item.name == "EVJOUR" and item.status == 255]
    if len(journal_records) != 1 or journal_records[0].type_id != 17 or journal_records[0].length != 1064:
        raise ValueError("one active wrapped EVJOUR is required")
    item = journal_records[0]
    journal_header = flash[16 + item.header:16 + item.header + 44]
    record = flash[16 + item.data:16 + item.data + item.length]
    model_header = bytearray(journal_header)
    struct.pack_into("<I", model_header, 16, 1024)
    progress = read_journal(record[INNER_AT:INNER_AT + 1024], bytes(model_header),
                            manifest, hook_data, hook_header)
    if (progress.completed, progress.pending) != (42, "terminal-erased"):
        raise ValueError("pre-terminal journal progress differs")
    hook_start = int(manifest["new_data_vma"], 16)
    hook_head = int(manifest["new_header_vma"], 16)
    old_header = int(manifest["layout"]["old_header"], 16)
    old_data = int(manifest["old_record_vma"], 16)
    old_length = int(manifest["layout"]["old_length"])
    slot_word = (INNER_AT + SLOTS_AT + 42 * 8) // 4
    _checked_constants(item.header, item.length, hook_start, len(hook_data),
                       hook_head, old_data, old_length, old_header, slot_word)
    if journal_header_override is not None:
        _checked_constants(journal_header_override, item.length, hook_start,
                           len(hook_data), hook_head, old_data, old_length,
                           old_header, slot_word, stale_probe=True)
    if (hook_start < ARCHIVE_FLOOR or hook_head != hook_start + len(hook_data) or
            hook_head + 44 != item.data or old_header != old_data + old_length or
            old_header + 44 > ARCHIVE_TOP + 44 or
            flash[16 + hook_start:16 + hook_head] != hook_data or
            flash[16 + hook_head:16 + hook_head + 4] != b"\xff" * 4 or
            flash[16 + hook_head + 4:16 + hook_head + 44] != hook_header[4:] or
            flash[16 + old_header + 4] != 0):
        raise ValueError("staged hook data, retired old hook, or erased magic differs")
    old_orig = bytearray(flash[16 + old_header:16 + old_header + 44])
    old_orig[4] = 255
    required = {int(address, 16): int(expected, 16)
                for address, expected in manifest["layout"]["required_headers"]}
    seen = {entry.header for entry in entries(flash)}
    if set(required) != seen:
        raise ValueError("Archive header chain differs from manifest")
    for address, expected in required.items():
        raw = flash[16 + address:16 + address + 44]
        if address == old_header:
            if fnv1a(bytes(old_orig)) != expected:
                raise ValueError("original old-hook header differs")
            expected = fnv1a(raw)
        elif fnv1a(raw) != expected:
            raise ValueError("existing Archive header differs")
        _check_span(address, 44)
    for address_s, size, expected_s in manifest["layout"]["required_spans"]:
        address, expected = int(address_s, 16), int(expected_s, 16)
        if fnv1a(flash[16 + address:16 + address + size]) != expected:
            raise ValueError("existing Archive payload differs")
        _check_span(address, size)
    old_record = flash[16 + old_data:16 + old_header + 44]
    _check_span(old_data, len(old_record))
    if record[4 * slot_word:4 * slot_word + 8] != b"\xff" * 8:
        raise ValueError("terminal slot is not erased")
    token = _token(digest, 42)
    slot_address = item.header - item.length + 4 * slot_word
    between = flash[16 + hook_head + 4:16 + slot_address]
    above = flash[16 + slot_address + 8:16 + ARCHIVE_TOP + 44]
    replacements = {
        "@JOURNAL_HEADER@": f"0x{item.header if journal_header_override is None else journal_header_override:08x}",
        "@JOURNAL_BYTES@": str(item.length),
        "@JOURNAL_WORDS@": str(item.length // 4),
        "@SLOT_WORD@": str(slot_word),
        "@HOOK_DATA@": f"0x{hook_start:08x}",
        "@HOOK_BYTES@": str(len(hook_data)),
        "@HOOK_DATA_FNV@": f"0x{fnv1a(hook_data):08x}",
        "@HOOK_HEADER@": f"0x{hook_head:08x}",
        "@BETWEEN_FNV@": f"0x{fnv1a(between):08x}",
        "@ABOVE_FNV@": f"0x{fnv1a(above):08x}",
        "@HOOK_MAGIC@": f"0x{int.from_bytes(hook_header[:4], 'little'):08x}",
        "@OLD_STATUS@": f"0x{old_header + 4:08x}",
        "@TOKEN0@": f"0x{int.from_bytes(token[:4], 'little'):08x}",
        "@TOKEN1@": f"0x{int.from_bytes(token[4:], 'little'):08x}",
    }
    code = TEMPLATE.read_text("utf-8")
    for marker, value in replacements.items():
        if code.count(marker) != 1:
            raise RuntimeError(f"terminal template marker differs: {marker}")
        code = code.replace(marker, value)
    source = output / f"{name}.c"
    source.write_text(code, encoding="utf-8")
    defines = (() if stop == 0 else ("STOP_AFTER_WORD0",) if stop == 1
               else ("STOP_AFTER_WORD1",))
    payload, _ = compile_payload(source, output / f"{name}-build", defines)
    loader = (ROOT / "loader/template.py").read_text("utf-8")
    if loader.count("    print('NATIVE', entry())") != 1:
        raise RuntimeError("native loader template differs")
    program = output / f"{name}.py"
    program.write_text("# Disposable emulator terminal writer; never use on hardware.\n" +
                       loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                             .replace("    print('NATIVE', entry())",
                                      "    print('TERM', entry())"), encoding="utf-8")
    return {"program": str(program), "sha256": sha(program.read_bytes()),
            "token": token.hex(), "journal_header": f"0x{item.header:08x}",
            "hook_header": f"0x{hook_head:08x}", "stop": stop}
