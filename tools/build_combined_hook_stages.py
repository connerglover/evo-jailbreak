"""Build guarded Archive stages from an explicit combined hook and measured flash.

This produces source and Python stage programs only. It does not transfer them.
The caller must supply an independently measured layout for the exact source
flash; guest and hardware behavior remain unvalidated by this builder.

Layout JSON fields: source_sha256, free_header, old_data, old_header,
old_length, old_record_fnv1a32, required_headers (all Archive headers as
[address, FNV-1a32] pairs), and required_spans ([address, size, FNV-1a32]
triples covering every other Archive payload). Addresses and hashes may be
integers or hex strings. An explicit mutable_journal_data address permits one
active wrapped EVJOUR whose digest, CRC and commit slots are excluded from
stage fingerprints; the controller must authenticate that journal separately.
An opt-in excluded_installer_payloads list may name the exact data address,
length, and Archive name of the COMBA/COMBB pair or COMBA/COMBB/COMBC trio.
An emulator-only first-Home control may also exclude one bounded COMBHS
manifest payload with the trio. This manifest is not an authenticated trust
root; the exception must never be used for a hardware installer.
Their headers remain guarded; an external controller must authenticate every
complete record before executing any carrier.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct
import sys

from archive_checkpoint_scan import ARCHIVE_FLOOR, ARCHIVE_TOP, entries
from build_combined_checkpoint_journal import DATA_BYTES as JOURNAL_BYTES, SLOTS_AT, SLOT_BYTES, MAX_STAGES
from build_gc_fix14 import Layout, retire_source
from build_segmented_app_installer import fnv1a, make_stage
from validate_archive_wrap import run
from audit_launcher_registry import ROOT


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class MeasuredLayout:
    source_sha256: str
    free_header: int
    old_data: int
    old_header: int
    old_length: int
    old_record_fnv1a32: int
    required_headers: tuple[tuple[int, int], ...]
    required_spans: tuple[tuple[int, int, int], ...] = ()
    mutable_journal_data: int | None = None
    excluded_installer_payloads: tuple[tuple[int, int, str], ...] = ()

    @classmethod
    def from_json(cls, raw: dict) -> "MeasuredLayout":
        def number(value: int | str) -> int:
            return int(value, 0) if isinstance(value, str) else value

        return cls(raw["source_sha256"], number(raw["free_header"]),
                   number(raw["old_data"]), number(raw["old_header"]),
                   number(raw["old_length"]), number(raw["old_record_fnv1a32"]),
                   tuple((number(a), number(h)) for a, h in raw["required_headers"]),
                   tuple((number(a), number(n), number(h))
                         for a, n, h in raw.get("required_spans", ())),
                   number(raw["mutable_journal_data"])
                   if raw.get("mutable_journal_data") is not None else None,
                   tuple((number(a), number(n), name) for a, n, name in
                         raw.get("excluded_installer_payloads", ())))


def validate(source: bytes, data: bytes, header: bytes,
             layout: MeasuredLayout, chunk_size: int) -> tuple[int, bytes, bytes]:
    if (not 4 <= chunk_size <= 1024 or chunk_size % 4 or
            not data or len(data) % 4 or len(header) != 44 or
            header[:5] != b"2TE#\xff" or
            struct.unpack_from("<I", header, 16)[0] != len(data) or
            struct.unpack_from("<6H", header, 28) !=
            tuple(0xE800 + ord(c) - ord("A") for c in "GCFIXC") or
            header[40:44] != b"\0" * 4 or
            data[20:28] != b"GCFIXC\0\0"):
        raise ValueError("combined GCFIXC data/header pair is malformed")
    if len(layout.source_sha256) != 64 or sha(source) != layout.source_sha256:
        raise ValueError("source flash does not match measured SHA-256")
    records = entries(source)
    old = [item for item in records if item.name == "GCFIXC" and item.status == 255]
    if (len(old) != 1 or any(item.name == "GCFIXC" for item in records if item != old[0]) or
            (old[0].data, old[0].header, old[0].length) !=
            (layout.old_data, layout.old_header, layout.old_length) or
            old[0].data % 4 or old[0].length % 4 or
            records[-1].data - 44 != layout.free_header):
        raise ValueError("measured old hook or free Archive boundary differs")
    old_record = source[16 + layout.old_data:16 + layout.old_header + 44]
    if fnv1a(old_record) != layout.old_record_fnv1a32:
        raise ValueError("measured old hook record differs")
    # The OS may reserve all eight UTF-16 name slots even for a shorter name.
    # Preserve the exact metadata of the active record being replaced.
    if header[24:44] != source[16 + layout.old_header + 24:16 + layout.old_header + 44]:
        raise ValueError("combined GCFIXC name metadata differs from active record")
    addresses = [address for address, _ in layout.required_headers]
    if len(addresses) != len(set(addresses)) or set(addresses) != {item.header for item in records}:
        raise ValueError("required headers must cover every measured Archive record")
    for address, fingerprint in layout.required_headers:
        if fnv1a(source[16 + address:16 + address + 44]) != fingerprint:
            raise ValueError(f"measured header differs at {address:#x}")
    start = layout.free_header - len(data)
    if (start < ARCHIVE_FLOOR or layout.free_header > ARCHIVE_TOP or
            start % 4 or layout.free_header % 4 or
            source[16 + start:16 + layout.free_header + 44] !=
            b"\xff" * (len(data) + 44)):
        raise ValueError("combined hook target is outside Archive or occupied")
    for address, size, fingerprint in layout.required_spans:
        if (size <= 0 or address < ARCHIVE_FLOOR or address + size > ARCHIVE_TOP + 44 or
                address <= layout.old_header + 4 < address + size or
                not (address + size <= start or address >= layout.free_header + 44) or
                fnv1a(source[16 + address:16 + address + size]) != fingerprint):
            raise ValueError(f"measured protected span differs or includes mutable status at {address:#x}")
    journal = None
    if layout.mutable_journal_data is not None:
        candidates = [item for item in records
                      if item.name == "EVJOUR" and item.status == 255 and
                      item.type_id == 17 and item.length == 36 + JOURNAL_BYTES + 4 and
                      item.data == layout.mutable_journal_data]
        if len(candidates) != 1 or sum(item.name == "EVJOUR" for item in records) != 1:
            raise ValueError("one active wrapped EVJOUR record is required")
        journal = candidates[0]
        body = source[16 + journal.data:16 + journal.data + journal.length]
        journal_signature = (body[36:44], struct.unpack_from("<I", body, 44)[0])
        if (journal_signature not in ((b"EVJRNL1\0", 1), (b"EVJRNL2\0", 2)) or
                not 1 <= struct.unpack_from("<I", body, 48)[0] <= MAX_STAGES):
            raise ValueError("wrapped EVJOUR static prefix differs")
        count = struct.unpack_from("<I", body, 48)[0]
        static = {(journal.data, 52), (journal.data + 88, 12),
                  (journal.data + 36 + SLOTS_AT + count * SLOT_BYTES,
                   journal.length - 36 - SLOTS_AT - count * SLOT_BYTES)}
        guarded = {(address, size) for address, size, _ in layout.required_spans}
        if not static <= guarded or any(
                address < journal.data + journal.length and address + size > journal.data
                and (address, size) not in static
                for address, size, _ in layout.required_spans):
            raise ValueError("EVJOUR mutable windows must remain outside static guards")
    required_payloads = {(item.data, item.length) for item in records
                         if item != old[0] and item != journal and item.length}
    guarded_payloads = {(address, size) for address, size, _ in layout.required_spans}
    excluded = layout.excluded_installer_payloads
    if excluded:
        names = {name for _, _, name in excluded}
        carrier_count = len(names) - ("COMBHS" in names)
        expected_carriers = {"COMB" + (chr(ord("A") + i) if i < 26 else
                                       "B" + chr(ord("A") + i - 26))
                             for i in range(carrier_count)}
        if (not 2 <= carrier_count <= 41 or
                names != expected_carriers | ({"COMBHS"} if "COMBHS" in names else set()) or
                len(excluded) != len(names) or
                len({(address, size) for address, size, _ in excluded}) != len(names)):
            raise ValueError("exact contiguous COMB carrier set required")
        for address, size, name in excluded:
            matches = [item for item in records if item.name == name]
            if (len(matches) != 1 or matches[0].type_id != 17 or
                    matches[0].status != 255 or
                    (matches[0].data, matches[0].length) != (address, size) or
                    (address, size) in guarded_payloads):
                raise ValueError(f"installer carrier identity differs: {name}")
            if name == "COMBHS" and not 256 <= size <= (512 if carrier_count <= 4 else 4096):
                raise ValueError("emulator-only COMBHS manifest geometry differs")
            required_payloads.remove((address, size))
    if not required_payloads <= guarded_payloads:
        raise ValueError("required spans must cover every other Archive payload")
    return start, old_record, source[16 + layout.old_header:16 + layout.old_header + 44]


def build(output: Path, source: bytes, data: bytes, header: bytes,
          layout: MeasuredLayout, *, chunk_size: int = 256,
          compact_header_loop: bool = False) -> dict:
    if output.exists():
        raise ValueError("output exists; use a fresh directory")
    start, old_record, old_header = validate(source, data, header, layout, chunk_size)
    output.mkdir(parents=True)
    required = layout.required_headers
    protected = ((layout.old_data, len(old_record), fnv1a(old_record)),
                 *layout.required_spans)
    stages = []
    index = 0
    for offset in range(0, len(data), chunk_size):
        part = data[offset:offset + chunk_size]
        if part == b"\xff" * len(part):
            continue
        suffix = b"\xff" * (len(data) - offset - len(part) + 44)
        stages.append(make_stage(
            output, index, "data", start + offset, part,
            preflight=(start, offset, fnv1a(data[:offset])) if offset else None,
            required_headers=required,
            compact_header_loop=compact_header_loop,
            required_spans=(*protected,
                            (start + offset + len(part), len(suffix), fnv1a(suffix)))))
        index += 1
    # The tail is invisible to the Archive scanner until the final magic word.
    stages.append(make_stage(output, index, "header-tail", layout.free_header + 4,
                             header[4:], preflight=(start, len(data), fnv1a(data)),
                             required_headers=required,
                             compact_header_loop=compact_header_loop,
                             required_spans=(*protected,
                                             (layout.free_header, 4,
                                              fnv1a(b"\xff" * 4)))))
    index += 1
    staged_header = b"\xff" * 4 + header[4:]
    retire_layout = Layout(free_header=layout.free_header,
                           old_header=layout.old_header,
                           old_record_fnv=layout.old_record_fnv1a32,
                           required_headers=required, old_name="GCFIXC",
                           new_name="GCFIXC")
    retirement = retire_source(
        start, fnv1a(data), retire_layout, new_data_size=len(data),
        old_data_size=layout.old_length,
        staged_header_fingerprint=fnv1a(staged_header),
        extra_required_spans=layout.required_spans)
    retire_file = output / f"stage-{index:02d}-retire.S"
    retire_program = output / f"stage-{index:02d}-retire.py"
    retire_file.write_text(retirement, encoding="utf-8")
    run(output / f"stage-{index:02d}-retire-build.txt", sys.executable,
        str(ROOT / "tools/build.py"), str(retire_file), "--output", str(retire_program))
    stages.append({"index": index, "label": "retire-old-GCFIXC",
                   "target_vma": f"0x{layout.old_header + 4:08x}", "bytes": 1,
                   "source": str(retire_file), "source_sha256": sha(retire_file.read_bytes()),
                   "program": str(retire_program),
                   "program_sha256": sha(retire_program.read_bytes())})
    index += 1
    retired_header = bytearray(old_header)
    retired_header[4] = 0
    retired_record = bytearray(old_record)
    retired_record[layout.old_length + 4] = 0
    retired_required = tuple((address, fnv1a(retired_header) if address == layout.old_header
                              else fingerprint) for address, fingerprint in required)
    stages.append(make_stage(
        output, index, "header-magic", layout.free_header, header[:4],
        preflight=(start, len(data) + 44, fnv1a(data + staged_header)),
        completed_preflight=(start, len(data) + 44, fnv1a(data + header)),
        required_headers=retired_required,
        compact_header_loop=compact_header_loop,
        required_spans=((layout.old_data, len(retired_record), fnv1a(retired_record)),
                        *layout.required_spans)))
    for stage in stages:
        if "source_sha256" not in stage:
            source_file = Path(stage["program"]).with_suffix(".S")
            stage["source"] = str(source_file)
            stage["source_sha256"] = sha(source_file.read_bytes())
    layout_result = {"old_header": f"0x{layout.old_header:08x}",
                     "old_length": layout.old_length,
                     "required_headers": [[f"0x{address:08x}", f"0x{fingerprint:08x}"]
                                          for address, fingerprint in required],
                     "required_spans": [[f"0x{address:08x}", size,
                                         f"0x{fingerprint:08x}"]
                                        for address, size, fingerprint in layout.required_spans]}
    if layout.mutable_journal_data is not None:
        layout_result["mutable_journal_data"] = f"0x{layout.mutable_journal_data:08x}"
    if layout.excluded_installer_payloads:
        layout_result["excluded_installer_payloads"] = [
            [f"0x{address:08x}", size, name]
            for address, size, name in layout.excluded_installer_payloads]
    if compact_header_loop:
        layout_result["compact_header_loop"] = True
    result = {"scope": "source-built guarded stages; guest and hardware validation pending",
              "source_sha256": layout.source_sha256,
              "new_data_vma": f"0x{start:08x}",
              "new_header_vma": f"0x{layout.free_header:08x}",
              "old_record_vma": f"0x{layout.old_data:08x}",
              "data_sha256": sha(data), "header_sha256": sha(header),
              "layout": layout_result,
              "stages": stages}
    (output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n",
                                           encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    parser.add_argument("combined_data", type=Path)
    parser.add_argument("combined_header", type=Path)
    parser.add_argument("measured_layout", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--chunk-size", type=int, default=256)
    args = parser.parse_args()
    layout = MeasuredLayout.from_json(json.loads(args.measured_layout.read_text()))
    print(json.dumps(build(args.output, args.source_flash.read_bytes(),
                           args.combined_data.read_bytes(), args.combined_header.read_bytes(),
                           layout, chunk_size=args.chunk_size), indent=2))
