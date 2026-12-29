"""Emulator trial: resume stage 12 or restart stage 0 after GC from Home."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

from archive_checkpoint_scan import entries, python_source
from archive_stage_payload import decode_record
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a
from probe_first_tile_stage import words
from probe_launcher_capacity import read_ram
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256


SOURCE = ROOT / ".build/resident-first-stage-okav7nkl/retired_checkpoint.flash"
ORIGINAL_STAGES = ROOT / ".build/dynamic-gc-one-reset-1oedglj2"
RUNNER_RAM = 0x20171400


def stage_metadata(name: str, record_length: int, payload: bytes) -> dict[str, int]:
    ascii_words = struct.unpack("<2I", name.encode("ascii").ljust(8, b"\0"))
    values = (*words(name), *ascii_words, len(name), record_length,
              len(payload), fnv1a(payload))
    keys = ("WORD0", "WORD1", "WORD2", "WORD3", "ASCII_WORD0", "ASCII_WORD1",
            "NAME_LENGTH", "RECORD_LENGTH", "PAYLOAD_LENGTH", "PAYLOAD_FNV")
    return dict(zip(keys, values))


def stage_code(output: Path, index: int, prefix_fnv: int) -> bytes:
    source = (ORIGINAL_STAGES / f"DYSTG{index}.c").read_text(encoding="utf-8")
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


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="two-stage-restart-", dir=ROOT / ".build"))
    patched = bytearray(SOURCE.read_bytes())
    archive = entries(patched)
    hook = next(e for e in archive if e.name == "GCFIXB" and e.status == 255)
    checkpoint = next(e for e in archive if e.name == "EVCKPA")
    if hook.length != 12288 or checkpoint.status != 0:
        raise RuntimeError("source is not the resident runner fixture")
    patched[16 + checkpoint.header + 4] = 255  # host-only checkpoint control
    record_build = ROOT / ".build/dynamic-gc-one-reset-cs0du82e/record-build"
    tick = (ROOT / ".build/first-tile-restore-2x3wzttc/native-tick/payload.bin").read_bytes()
    provider = (record_build / "provider/payload.bin").read_bytes()
    app_runner = (record_build / "runner/payload.bin").read_bytes()
    selector = (record_build / "selector/payload.bin").read_bytes()
    boot_defines = (
        f"EVO_GC_TICK_WORDS={len(tick) // 4}",
        f"EVO_GC_PROVIDER_WORDS={len(provider) // 4}",
        "EVO_GC_TITLE_OFFSET=6900", "EVO_GC_TICK_OFFSET=5000",
        "EVO_GC_PROVIDER_OFFSET=1360",
        f"EVO_GC_RUNNER_WORDS={len(app_runner) // 4}",
        "EVO_HOME_RESTORE_15=1",
        f"EVO_GC_SELECTOR_WORDS={len(selector) // 4}",
        "EVO_GC_SELECTOR_OFFSET=5800", "EVO_GC_SELECTOR_RAM=0x20170000",
        "EVO_GC_RECOVERY_RESTORE_OFFSET=4096",
        "EVO_GC_RECOVERY_RESTORE_WORDS=98",
        "EVO_GC_RECOVERY_RESTORE_RAM=0x20171000",
        "EVO_GC_RECOVERY_WRAPPER_OFFSET=4552",
        "EVO_GC_RECOVERY_WRAPPER_WORDS=23",
        "EVO_GC_RECOVERY_WRAPPER_RAM=0x20171200",
        "EVO_GC_RECOVERY_STAGE_OFFSET=8192",
        "EVO_GC_RECOVERY_STAGE_WORDS=1024",
        f"EVO_GC_RECOVERY_STAGE_RAM=0x{RUNNER_RAM:08x}",
    )
    boot, _ = compile_payload(ROOT / "payload/archive_gc_boot.S",
                              output / "boot", boot_defines)
    if len(boot) > 1248:
        raise RuntimeError("boot hook overlaps the provider")
    patched[16 + hook.data + 112:16 + hook.data + 112 + len(boot)] = boot
    prefix_fnv = fnv1a(patched[16 + hook.data:16 + hook.data + 8192])
    stage_payloads = {}
    stage_sources = {}
    for index in (0, 12):
        name = f"DYSTG{index}"
        entry = next(e for e in archive if e.name == name and e.status == 255)
        old_code = decode_record(patched, entry)
        new_code = stage_code(output, index, prefix_fnv)
        if len(new_code) != len(old_code):
            raise RuntimeError(f"{name} changed Archive record length")
        source = python_source(patched, entry)
        old_literal = bytes_literal(old_code).encode()
        if source.count(old_literal) != 1:
            raise RuntimeError(f"cannot patch {name}")
        new_source = source.replace(old_literal, bytes_literal(new_code).encode())
        source_at = 16 + entry.data + 25 + len(name)
        patched[source_at:source_at + len(new_source)] = new_source
        stage_payloads[index] = new_code
        stage_sources[index] = (source_at, new_source)
    completed = (ORIGINAL_STAGES / "working.flash").read_bytes()
    # The completed record occupies the original interrupted free span.
    original_start = host_chain(SOURCE.read_bytes())[2] + 8192 - 6144
    expected_block0 = completed[16 + original_start:16 + original_start + 256]
    if len(expected_block0) != 256 or expected_block0 == b"\xff" * 256:
        raise RuntimeError("missing canonical first block")
    defines = [f"EVO_STAGE0_BLOCK_FNV=0x{fnv1a(expected_block0):08x}u"]
    for index in (0, 12):
        entry = next(e for e in archive if e.name == f"DYSTG{index}")
        for key, value in stage_metadata(entry.name, entry.length,
                                         stage_payloads[index]).items():
            defines.append(f"EVO_STAGE{index}_{key}=0x{value:x}u")
    runner, _ = compile_payload(ROOT / "payload/archive_two_stage_runner.c",
                                output / "runner", tuple(defines))
    if len(runner) > 4096 or len(runner) % 4:
        raise RuntimeError("two-stage runner does not fit resident slot")
    patched[16 + hook.data + 8192:16 + hook.data + 12288] = b"\xff" * 4096
    patched[16 + hook.data + 8192:16 + hook.data + 8192 + len(runner)] = runner
    free = host_chain(patched)[2]
    target0, target12 = free - 6144, free - 6144 + 12 * 256
    if patched[16 + target12:16 + target12 + 256] != b"\xff" * 256:
        raise RuntimeError("stage-12 target not erased")
    expected_block12 = completed[16 + target12 + 8192:16 + target12 + 8192 + 256]
    if len(expected_block12) != 256 or expected_block12 == b"\xff" * 256:
        raise RuntimeError("missing canonical stage-12 block")
    cases = {"normal": patched, "bad_stage0": bytearray(patched),
             "bad_stage12": bytearray(patched)}
    for index, label in ((0, "bad_stage0"), (12, "bad_stage12")):
        source_at, source = stage_sources[index]
        marker = source.index(b"PAYLOAD = b'") + len(b"PAYLOAD = b'")
        cases[label][source_at + marker + 2] ^= 1
    results = {}
    for label, seed in cases.items():
        flash = output / f"{label}.flash"
        flash.write_bytes(seed)
        before = flash.read_bytes()
        screen = output / f"{label}.png"
        state = output / f"{label}.state"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--keys", "wait=300",
                     "--max-cycles", "700000000", "--screenshot", str(screen),
                     "--save-state", str(state))
        after = flash.read_bytes()
        changed = [at for at in range(0x380000, 0x1000000)
                   if before[16 + at] != after[16 + at]]
        ram = read_ram(cli, bundle, flash, state,
                       {"runner": (RUNNER_RAM, len(runner)),
                        "marker": (0x2014065c, 4),
                        "checkpoint": (0x20140658, 4)})
        marker = int.from_bytes(ram["marker"], "little")
        if ("resets: 0 " not in report or
                hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256 or
                ram["runner"] != runner or
                int.from_bytes(ram["checkpoint"], "little") != 0x02002e0f):
            raise RuntimeError(f"{label}: cold boot or resident copy changed")
        if label == "normal":
            if (marker != 0x55 or not changed or min(changed) < target12 or
                    max(changed) >= target12 + 256 or
                    after[16 + target12:16 + target12 + 256] != expected_block12):
                raise RuntimeError("normal path did not advance stage 12")
        elif marker != 0x67 or changed:
            raise RuntimeError(f"{label}: corrupt stage changed flash")
        results[label] = {"marker": f"0x{marker:08x}",
                          "changed_bytes": len(changed), "state": str(state)}

    summary = {"boot_bytes": len(boot), "runner_bytes": len(runner),
               "stage0_bytes": len(stage_payloads[0]),
               "stage12_bytes": len(stage_payloads[12]),
               "prefix_fnv": f"0x{prefix_fnv:08x}",
               "target0": f"0x{target0:08x}",
               "target12": f"0x{target12:08x}",
               "normal_and_corrupt_controls": results,
               "scope": "host-patched disposable emulator only"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
