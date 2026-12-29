"""Test a boot-copied, Archive-resident first-Home stage runner in emulator.

The 12 KiB boot record and the relocated Archive are host-built fixtures.
No calculator installer is produced by this script.
"""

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
from probe_first_tile_stage import STAGE_SOURCE, words
from probe_launcher_capacity import read_ram
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run


SOURCE = ROOT / ".build/first-tile-restore-2x3wzttc/working.flash"
OLD_LENGTH = 8192
NEW_LENGTH = 12288
SHIFT = NEW_LENGTH - OLD_LENGTH
RUNNER_OFFSET = 8192
RUNNER_RAM = 0x20171400
WRAPPER_RAM = 0x20171200


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-first-stage-", dir=ROOT / ".build"))
    original = SOURCE.read_bytes()
    original_entries = entries(original)
    hook = next(e for e in original_entries if e.name == "GCFIXB" and e.status == 255)
    if hook.length != OLD_LENGTH or host_chain(original)[:2] != (44, 41):
        raise RuntimeError("wrong input fixture")
    old_free = original_entries[-1].data - 44
    old_staged_start = old_free - 6144
    if original[16 + old_staged_start - SHIFT:16 + old_staged_start] != b"\xff" * SHIFT:
        raise RuntimeError("relocation space is occupied")
    new_data = hook.header - NEW_LENGTH
    patched = bytearray(original)
    patched[16 + old_staged_start - SHIFT:16 + hook.data - SHIFT] = \
        original[16 + old_staged_start:16 + hook.data]
    patched[16 + new_data:16 + hook.header] = b"\xff" * NEW_LENGTH
    patched[16 + new_data:16 + new_data + OLD_LENGTH] = \
        original[16 + hook.data:16 + hook.header]
    struct.pack_into("<I", patched, 16 + hook.header + 16, NEW_LENGTH)

    wrapper, _ = compile_payload(
        ROOT / "payload/archive_restore_home_wrapper.c", output / "wrapper",
        (f"EVO_RESTORE_ENTRY=0x{RUNNER_RAM + 1:08x}u",
         "EVO_REQUIRED_CHECKPOINT=0x02002e0fu"))
    if len(wrapper) > 448 or len(wrapper) % 4:
        raise RuntimeError("wrapper exceeds its boot-record slot")
    patched[16 + new_data + 4552:16 + new_data + 4552 + len(wrapper)] = wrapper
    tick = (ROOT / ".build/first-tile-restore-2x3wzttc/native-tick/payload.bin").read_bytes()
    record_build = ROOT / ".build/dynamic-gc-one-reset-cs0du82e/record-build"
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
        f"EVO_GC_RECOVERY_WRAPPER_WORDS={len(wrapper) // 4}",
        f"EVO_GC_RECOVERY_WRAPPER_RAM=0x{WRAPPER_RAM:08x}",
        f"EVO_GC_RECOVERY_STAGE_OFFSET={RUNNER_OFFSET}",
        "EVO_GC_RECOVERY_STAGE_WORDS=209",
        f"EVO_GC_RECOVERY_STAGE_RAM=0x{RUNNER_RAM:08x}",
    )
    boot, _ = compile_payload(ROOT / "payload/archive_gc_boot.S",
                              output / "boot", boot_defines)
    if len(boot) > 1248:
        raise RuntimeError("boot hook overlaps the provider")
    patched[16 + new_data + 112:16 + new_data + 112 + len(boot)] = boot
    prefix_fnv = fnv1a(patched[16 + new_data:16 + new_data + 8192])

    source = STAGE_SOURCE.read_text(encoding="utf-8")
    if (source.count("OLD_RECORD_FNV 0x3b3f6da3u") != 1 or
            source.count("length != 4096u") != 1 or
            source.count("fnv(cursor - length, length + 44u) != OLD_RECORD_FNV") != 1):
        raise RuntimeError("stage guard source changed")
    source = source.replace("OLD_RECORD_FNV 0x3b3f6da3u",
                            f"OLD_RECORD_FNV 0x{prefix_fnv:08x}u")
    source = source.replace("length != 4096u", "length != 12288u")
    source = source.replace("fnv(cursor - length, length + 44u) != OLD_RECORD_FNV",
                            "fnv(cursor - length, 8192u) != OLD_RECORD_FNV")
    c_file = output / "stage.c"
    c_file.write_text(source, encoding="utf-8")
    stage_code, _ = compile_payload(c_file, output / "stage")

    relocated = entries(patched)
    if len(relocated) != len(original_entries) or relocated[-1].data - 44 != old_free - SHIFT:
        raise RuntimeError("Archive relocation changed record count or free pointer")
    stage = next(e for e in relocated if e.name == "DYSTG12" and e.status == 255)
    checkpoint = next(e for e in relocated if e.name == "EVCKPA" and e.status == 255)
    old_code = decode_record(patched, stage)
    if len(stage_code) != len(old_code):
        raise RuntimeError("fixture-specific stage changed record length")
    py_source = python_source(patched, stage)
    old_literal, new_literal = bytes_literal(old_code).encode(), bytes_literal(stage_code).encode()
    if py_source.count(old_literal) != 1:
        raise RuntimeError("cannot patch archived stage payload")
    new_source = py_source.replace(old_literal, new_literal)
    source_at = 16 + stage.data + 25 + len(stage.name)
    patched[source_at:source_at + len(new_source)] = new_source
    ascii_words = struct.unpack("<2I", stage.name.encode("ascii").ljust(8, b"\0"))
    keys = ("WORD0", "WORD1", "WORD2", "WORD3", "ASCII_WORD0", "ASCII_WORD1",
            "NAME_LENGTH", "RECORD_LENGTH", "PAYLOAD_LENGTH", "PAYLOAD_FNV")
    values = (*words(stage.name), *ascii_words, len(stage.name), stage.length,
              len(stage_code), fnv1a(stage_code))
    defines = tuple(f"EVO_STAGE_{key}=0x{value:x}u" for key, value in zip(keys, values))
    runner, _ = compile_payload(ROOT / "payload/archive_stage_decode_probe.c",
                                output / "runner", defines + ("EVO_STAGE_EXECUTE=1",))
    if len(runner) != 836:
        raise RuntimeError("runner copy length in boot hook is stale")
    patched[16 + new_data + RUNNER_OFFSET:16 + new_data + RUNNER_OFFSET + len(runner)] = runner
    free = old_free - SHIFT
    target = free - 6144 + 12 * 256
    if patched[16 + target:16 + target + 256] != b"\xff" * 256:
        raise RuntimeError("stage target occupied after relocation")
    expected_target = target + 2 * SHIFT
    expected = (ROOT / ".build/dynamic-gc-one-reset-1oedglj2/working.flash").read_bytes()[
        16 + expected_target:16 + expected_target + 256]
    if len(expected) != 256 or expected == b"\xff" * 256:
        raise RuntimeError("missing completed stage block")
    cases = {"valid": patched, "bad_stage": bytearray(patched),
             "retired_checkpoint": bytearray(patched)}
    marker = new_source.index(b"PAYLOAD = b'") + len(b"PAYLOAD = b'")
    cases["bad_stage"][source_at + marker + 2] ^= 1
    cases["retired_checkpoint"][16 + checkpoint.header + 4] = 0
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
        changed = [vma for vma in range(0x380000, 0x1000000)
                   if before[16 + vma] != after[16 + vma]]
        ram = read_ram(cli, bundle, flash, state,
                       {"marker": (0x2014065c, 4),
                        "checkpoint": (0x20140658, 4),
                        "runner": (RUNNER_RAM, len(runner))})
        mark = int.from_bytes(ram["marker"], "little")
        selected = int.from_bytes(ram["checkpoint"], "little")
        expected_mark = {"valid": 0x55, "bad_stage": 0x67,
                         "retired_checkpoint": 0}[label]
        expected_selected = 0x57 if label == "retired_checkpoint" else 0x02002e0f
        if ("resets: 0 " not in report or mark != expected_mark or
                selected != expected_selected or ram["runner"] != runner or
                hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256):
            raise RuntimeError(f"{label}: boot copy or Home callback differs")
        if label == "valid":
            if (not changed or min(changed) < target or max(changed) >= target + 256 or
                    after[16 + target:16 + target + 256] != expected):
                raise RuntimeError("resident runner did not write the exact stage block")
        elif changed:
            raise RuntimeError(f"{label}: refusal changed flash")
        results[label] = {"changed_bytes": len(changed),
                          "marker": f"0x{mark:08x}",
                          "checkpoint": f"0x{selected:08x}",
                          "screen": str(screen), "state": str(state),
                          "report": report.strip()}
    summary = {"boot_bytes": len(boot), "runner_bytes": len(runner),
               "stage_bytes": len(stage_code), "wrapper_bytes": len(wrapper),
               "prefix_fnv": f"0x{prefix_fnv:08x}",
               "record_length": NEW_LENGTH, "target": f"0x{target:08x}",
               "cases": results, "scope": "host-relocated disposable emulator only"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
