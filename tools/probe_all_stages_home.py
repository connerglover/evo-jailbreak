"""Host-patched emulator trial for the 24 archived data stages on first Home."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import tempfile

from archive_checkpoint_scan import entries, python_source
from archive_stage_payload import decode_record, decode_source
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_dynamic_gc_stage import name_words
from build_gc_boot_record import build as build_record
from build_segmented_app_installer import fnv1a
from probe_launcher_capacity import read_ram
from probe_two_stage_restart import ORIGINAL_STAGES, RUNNER_RAM, stage_code, stage_metadata
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run

SOURCES = {
    "partial": ROOT / ".build/two-stage-restart-rlef2bwa/normal.flash",
    "after_gc": ROOT / ".build/two-stage-gc-restart-ezbusdwh/compacted.flash",
}


def append_replacement(patched: bytearray, entry, source: bytes) -> int:
    """Host-only replacement for an archived stage that outgrows its comment."""
    old_data = patched[16 + entry.data:16 + entry.data + entry.length]
    source_at = 25 + len(entry.name)
    data = bytearray(old_data[:source_at] + source + b"\0")
    struct.pack_into("<I", data, 12, len(data) - 8)
    struct.pack_into("<I", data, 21 + len(entry.name),
                     0x02000000 | len(source))
    header = bytearray(patched[16 + entry.header:16 + entry.header + 44])
    struct.pack_into("<I", header, 16, len(data))
    free = host_chain(patched)[2]
    padded = (len(data) + 3) & ~3
    if patched[16 + free - padded:16 + free + 44] != b"\xff" * (padded + 44):
        raise RuntimeError("replacement Archive target is occupied")
    patched[16 + entry.header + 4] = 0  # host-only retirement
    patched[16 + free - padded:16 + free] = data + b"\xff" * (padded - len(data))
    patched[16 + free:16 + free + 44] = header
    return len(data)


def strict_stage_code(output: Path, index: int, prefix_fnv: int,
                      record_data: bytes) -> bytes:
    source = (ORIGINAL_STAGES / f"DYSTG{index}.c").read_text(encoding="utf-8")
    old_data = (ORIGINAL_STAGES / "working.flash").read_bytes()
    old_paused = (ORIGINAL_STAGES / "paused.flash").read_bytes()
    old_at = host_chain(old_paused)[2] - 6144
    old_record = old_data[16 + old_at:16 + old_at + 6144]
    old_prefix = f"#define PREFIX_FNV 0x{fnv1a(old_record[:index * 256]):08x}u"
    new_prefix = f"#define PREFIX_FNV 0x{fnv1a(record_data[:index * 256]):08x}u"
    if source.count(old_prefix) != 1:
        raise RuntimeError(f"DYSTG{index} prefix guard changed")
    source = source.replace(old_prefix, new_prefix)
    block = record_data[index * 256:(index + 1) * 256]
    old_block = old_record[index * 256:(index + 1) * 256]
    for word, (old_value, new_value) in enumerate(zip(
            struct.unpack("<64I", old_block), struct.unpack("<64I", block))):
        old_line = f"wanted[{word}] = 0x{old_value:08x}u;"
        if source.count(old_line) != 1:
            raise RuntimeError(f"DYSTG{index} data word {word} changed")
        source = source.replace(old_line, f"wanted[{word}] = 0x{new_value:08x}u;")
    if (source.count("OLD_RECORD_FNV 0x3b3f6da3u") != 1 or
            source.count("length != 4096u") != 1 or
            source.count("fnv(cursor - length, length + 44u) != OLD_RECORD_FNV") != 1):
        raise RuntimeError("original stage guard changed")
    source = source.replace("OLD_RECORD_FNV 0x3b3f6da3u",
                            f"OLD_RECORD_FNV 0x{prefix_fnv:08x}u")
    source = source.replace("length != 4096u", "length != 12288u")
    source = source.replace("fnv(cursor - length, length + 44u) != OLD_RECORD_FNV",
                            "fnv(cursor - length, 8192u) != OLD_RECORD_FNV")
    path = output / f"DYSTG{index}.c"
    path.write_text(source, encoding="utf-8")
    payload, _ = compile_payload(path, output / f"native-DYSTG{index}")
    return payload


def prepare(output: Path, source: bytes, *, finalize: bool = False,
            stop_after: str | None = None, strict_stub: bool = False
            ) -> tuple[bytearray, bytes, int, dict, bytes]:
    patched = bytearray(source)
    archive = entries(patched)
    hook = next(e for e in archive if e.name == "GCFIXB" and e.status == 255)
    checkpoint = next(e for e in archive if e.name == "EVCKPA" and e.status == 255)
    if hook.length != 12288 or checkpoint.length < 50:
        raise RuntimeError("requires active experimental resident GCFIXB and checkpoint")
    prefix_fnv = fnv1a(patched[16 + hook.data:16 + hook.data + 8192])
    original_paused = (ORIGINAL_STAGES / "paused.flash").read_bytes()
    original_completed = (ORIGINAL_STAGES / "working.flash").read_bytes()
    canonical_at = host_chain(original_paused)[2] - 6144
    expected_data = original_completed[16 + canonical_at:16 + canonical_at + 6144]
    header = None
    if finalize:
        record, header, _ = build_record(output / "new-record", runner=True,
                                         restore_15=True,
                                         checkpoint_manifest=FIXTURE_MANIFEST,
                                         stub_gcfixc=strict_stub,
                                         retire_gcfixb_prefix_fnv=prefix_fnv
                                         if strict_stub else None)
        expected_data = bytearray(record)
        expected_data[20:28] = b"GCFIXC\0\0"
        if not strict_stub and expected_data != original_completed[
                16 + canonical_at:16 + canonical_at + 6144]:
            raise RuntimeError("new record builder differs from completed data fixture")
        expected_data = bytes(expected_data)
    names = {e.name: e for e in archive}
    table_words = []
    stage_bytes = {}
    replacements = []
    for index in range(24):
        name = f"DYSTG{index}"
        entry = names[name]
        if entry.status != 255:
            raise RuntimeError(f"{name} retired")
        old_code = decode_record(patched, entry)
        new_code = (strict_stage_code(output, index, prefix_fnv, expected_data)
                    if strict_stub else stage_code(output, index, prefix_fnv))
        if len(new_code) < 64 or len(new_code) > 1400 or len(new_code) % 4:
            raise RuntimeError(f"{name} payload size invalid")
        old_literal = bytes_literal(old_code).encode("ascii")
        source_code = python_source(patched, entry)
        if source_code.count(old_literal) != 1:
            raise RuntimeError(f"{name} source mismatch")
        new_literal = bytes_literal(new_code).encode("ascii")
        new_source = source_code.replace(old_literal, new_literal)
        append = False
        if len(new_source) != len(source_code):
            first, newline, rest = new_source.partition(b"\n")
            if not newline:
                raise RuntimeError(f"{name} has no source comment")
            desired = len(first) + len(source_code) - len(new_source)
            prefix = b"# Emulator-only staged module "
            if desired >= len(prefix):
                new_source = prefix + b"." * (desired - len(prefix)) + newline + rest
            else:
                append = True
        if not append and len(new_source) != len(source_code):
            raise RuntimeError(f"{name} source length changed")
        if not append and decode_source(new_source) != new_code:
            raise RuntimeError(f"{name} revised source did not decode")
        if append:
            replacements.append((entry, new_source))
            record_length = 25 + len(name) + len(new_source) + 1
        else:
            at = 16 + entry.data + 25 + len(name)
            patched[at:at + len(new_source)] = new_source
            record_length = entry.length
        values = stage_metadata(name, record_length, new_code)
        table_words.extend(values[key] for key in (
            "RECORD_LENGTH", "PAYLOAD_LENGTH", "PAYLOAD_FNV"))
        stage_bytes[name] = len(new_code)
    for entry, source_code in replacements:
        if (append_replacement(patched, entry, source_code) !=
                25 + len(entry.name) + len(source_code) + 1):
            raise RuntimeError("replacement record length mismatch")
    if replacements:
        current = entries(patched)
        for entry, source_code in replacements:
            active = [e for e in current if e.name == entry.name and e.status == 255]
            if (len(active) != 1 or decode_record(patched, active[0]) !=
                    decode_source(source_code)):
                raise RuntimeError("replacement record did not decode")
    template = (ROOT / "payload/archive_all_stage_runner.c.in").read_text(encoding="utf-8")
    if template.count("@METADATA_ASM@") != 1 or len(table_words) != 72:
        raise RuntimeError("runner template marker changed")
    finalizer = ""
    defines = []
    if finalize:
        data = expected_data
        header = bytearray(header)
        struct.pack_into("<8H", header, 28,
                         *(0xE800 + ord(ch) - ord("A") for ch in "GCFIXC"), 0, 0)
        finalizer = (ROOT / "payload/archive_resident_gc_finalize.c.in").read_text(
            encoding="utf-8")
        replacements = {
            "@DATA_FNV@": f"0x{fnv1a(data):08x}",
            "@OLD_PREFIX_FNV@": f"0x{prefix_fnv:08x}",
            "@HEADER_ASSIGNMENTS@": "\n".join(
                f"    wanted[{index}] = 0x{value:08x}u;"
                for index, value in enumerate(struct.unpack("<11I", header))),
        }
        for prefix, name in (("OLD", "GCFIXB"), ("CHECK", "EVCKPA"),
                             ("NEW", "GCFIXC")):
            for index, value in enumerate(name_words(name)):
                replacements[f"@{prefix}_WORD{index}@"] = f"0x{value:08x}"
        for key, value in replacements.items():
            if finalizer.count(key) != 1:
                raise RuntimeError(f"finalizer placeholder {key} changed")
            finalizer = finalizer.replace(key, value)
        defines.append("EVO_ENABLE_FINALIZE=1")
        if stop_after is not None:
            defines.append(f"EVO_STOP_AFTER_{stop_after.upper()}=1")
    if template.count("@FINALIZER_SOURCE@") != 1:
        raise RuntimeError("finalizer template marker changed")
    runner_source = output / "all-stage-runner.c"
    table_lines = "\n".join(
        f'        ".word 0x{table_words[index]:08x}, '
        f'0x{table_words[index + 1]:08x}, '
        f'0x{table_words[index + 2]:08x}\\n\\t"'
        for index in range(0, len(table_words), 3))
    runner_source.write_text(
        template.replace("@METADATA_ASM@", table_lines)
                .replace("@FINALIZER_SOURCE@", finalizer), encoding="utf-8")
    runner, _ = compile_payload(runner_source, output / "runner", tuple(defines))
    if len(runner) > 4096 or len(runner) % 4:
        raise RuntimeError(f"runner length {len(runner)} exceeds resident slot")
    slot = 16 + hook.data + 8192
    patched[slot:slot + 4096] = b"\xff" * 4096
    patched[slot:slot + len(runner)] = runner
    return patched, runner, prefix_fnv, stage_bytes, expected_data


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=tuple(SOURCES))
    parser.add_argument("--corrupt-stage", type=int, choices=range(24))
    parser.add_argument("--finalize", action="store_true")
    parser.add_argument("--stop-after", choices=("tail", "magic"))
    parser.add_argument("--strict-stub", action="store_true")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix=f"all-stage-{args.case}-", dir=ROOT / ".build"))
    original = SOURCES[args.case].read_bytes()
    if args.stop_after and not args.finalize:
        parser.error("--stop-after requires --finalize")
    if args.strict_stub and (not args.finalize or args.case != "after_gc"):
        parser.error("--strict-stub requires --finalize and after_gc")
    patched, runner, prefix_fnv, stage_bytes, expected = prepare(
        output, original, finalize=args.finalize, stop_after=args.stop_after,
        strict_stub=args.strict_stub)
    if args.corrupt_stage is not None:
        name = f"DYSTG{args.corrupt_stage}"
        entry = next(e for e in entries(patched) if e.name == name)
        source_code = python_source(patched, entry)
        offset = source_code.index(b"PAYLOAD = b'") + len(b"PAYLOAD = b'") + 2
        at = 16 + entry.data + 25 + len(name) + offset
        patched[at] = ord("1") if patched[at] != ord("1") else ord("2")
    free = host_chain(patched)[2]
    target = free - 6144
    original_paused = (ORIGINAL_STAGES / "paused.flash").read_bytes()
    original_completed = (ORIGINAL_STAGES / "working.flash").read_bytes()
    canonical_target = host_chain(original_paused)[2] - 6144
    if len(expected) != 6144 or b"\xff" * 256 in (expected[:256], expected[-256:]):
        raise RuntimeError("canonical completed stage data unavailable")
    before = bytes(patched)
    old_header = next(e.header for e in entries(before) if e.name == "GCFIXB" and e.status == 255)
    flash = output / "working.flash"
    flash.write_bytes(before)
    state = output / "cold.state"
    screen = output / "cold.png"
    report = run(output / "cold.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "3000000000", "--screenshot", str(screen),
                 "--save-state", str(state))
    after = flash.read_bytes()
    actual = after[16 + target:16 + target + 6144]
    changed = [at for at in range(0x380000, 0x1000000)
               if before[16 + at] != after[16 + at]]
    runner_chunks = {f"runner{index}": (RUNNER_RAM + index * 512,
                                          min(512, len(runner) - index * 512))
                     for index in range((len(runner) + 511) // 512)}
    ram = read_ram(cli, bundle, flash, state,
                   {**runner_chunks, "marker": (0x2014065c, 4),
                    "checkpoint": (0x20140658, 4)})
    resident = b"".join(ram[f"runner{index}"] for index in range(len(runner_chunks)))
    marker = int.from_bytes(ram["marker"], "little")
    corrupt = args.corrupt_stage is not None
    expected_marker = (0x67 if corrupt or args.stop_after == "tail" else
                       0x6b if args.stop_after == "magic" else 0x55)
    allowed = lambda at: (target <= at < target + 6144 or
                          args.finalize and free <= at < free + 44 or
                          args.finalize and at == old_header + 4)
    after_entries = entries(after)
    new_active = [e for e in after_entries if e.name == "GCFIXC" and e.status == 255]
    old_status = after[16 + old_header + 4]
    expected_new = 0 if not args.finalize or args.stop_after == "tail" or corrupt else 1
    expected_old_status = 0 if args.finalize and not args.stop_after and not corrupt else 255
    if ("resets: 0 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256 or
            resident != runner or marker != expected_marker or
            int.from_bytes(ram["checkpoint"], "little") != 0x02002e0f or
            len(new_active) != expected_new or old_status != expected_old_status or
            (corrupt and (changed or actual != before[16 + target:16 + target + 6144])) or
            (not corrupt and (actual != expected or not changed or
                              any(not allowed(at) for at in changed)))):
        details = {"output": str(output), "marker": hex(marker),
                   "changed_bytes": len(changed), "data_match": actual == expected,
                   "screen_hash": hashlib.sha256(screen.read_bytes()).hexdigest(),
                   "report_tail": report[-1000:]}
        raise RuntimeError(json.dumps(details, indent=2))
    result = {"output": str(output), "case": args.case,
              "runner_bytes": len(runner), "stage_count": len(stage_bytes),
              "prefix_fnv": f"0x{prefix_fnv:08x}", "target": f"0x{target:08x}",
              "changed_bytes": len(changed), "staged_data_match": actual == expected,
              "corrupt_stage": args.corrupt_stage,
              "finalize": args.finalize, "stop_after": args.stop_after,
              "strict_stub": args.strict_stub,
              "new_active": len(new_active), "old_status": old_status,
              "resets": 0, "home_screen_match": True,
              "scope": "host-patched disposable emulator only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
