"""Host-patch a disposable GCFIXB fixture to run stage 12 from first Home.

This experiment writes code below the Archive free pointer without a record
header. It is not a transferable or GarbageCollect-safe installer.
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
from probe_launcher_capacity import read_ram
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run


SOURCE = ROOT / ".build/first-tile-restore-2x3wzttc/working.flash"
STAGE_SOURCE = ROOT / ".build/dynamic-gc-one-reset-1oedglj2/DYSTG12.c"


def words(name: str) -> tuple[int, int, int, int]:
    tokens = [0xe800 + ord(ch) - 65 if ch.isalpha() else
              0xe401 + ord(ch) - 48 for ch in name]
    tokens.extend([0] * (8 - len(tokens)))
    return struct.unpack("<4I", struct.pack("<8H", *tokens))


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="first-tile-stage-", dir=ROOT / ".build"))
    original = SOURCE.read_bytes()
    chain = host_chain(original)
    if chain[:2] != (44, 41):
        raise RuntimeError("wrong interrupted Archive fixture")
    free = chain[2]
    archive = entries(original)
    hook = next(item for item in archive if item.name == "GCFIXB" and item.status == 255)
    stage = next(item for item in archive if item.name == "DYSTG12" and item.status == 255)
    checkpoint = next(item for item in archive if item.name == "EVCKPA" and item.status == 255)
    if hook.length != 8192 or stage.length != 4831:
        raise RuntimeError("unexpected hook or stage length")
    target = free - 6144 + 12 * 256
    runner_at = free - 6144 - 2048
    if (original[16 + target:16 + target + 256] != b"\xff" * 256 or
            original[16 + runner_at:16 + runner_at + 1024] != b"\xff" * 1024):
        raise RuntimeError("stage or runner target is occupied")
    patched = bytearray(original)
    wrapper, _ = compile_payload(
        ROOT / "payload/archive_restore_home_wrapper.c", output / "wrapper",
        (f"EVO_RESTORE_ENTRY=0x{runner_at + 1:08x}u",
         "EVO_REQUIRED_CHECKPOINT=0x02002e0fu"))
    if len(wrapper) > 92:
        raise RuntimeError("replacement first-tile wrapper no longer fits boot copy")
    at = 16 + hook.data + 4552
    patched[at:at + len(wrapper)] = wrapper
    hook_fnv = fnv1a(patched[16 + hook.data:16 + hook.header + 44])
    source = STAGE_SOURCE.read_text(encoding="utf-8")
    if source.count("OLD_RECORD_FNV 0x3b3f6da3u") != 1 or \
            source.count("length != 4096u") != 1:
        raise RuntimeError("stage guard source changed")
    source = source.replace("OLD_RECORD_FNV 0x3b3f6da3u",
                            f"OLD_RECORD_FNV 0x{hook_fnv:08x}u")
    source = source.replace("length != 4096u", "length != 8192u")
    c_file = output / "stage.c"
    c_file.write_text(source, encoding="utf-8")
    stage_code, _ = compile_payload(c_file, output / "stage")
    old_code = decode_record(original, stage)
    if len(stage_code) != len(old_code):
        raise RuntimeError("fixture-specific stage changed record length")
    py_source = python_source(original, stage)
    old_literal, new_literal = bytes_literal(old_code).encode(), bytes_literal(stage_code).encode()
    if py_source.count(old_literal) != 1 or len(old_literal) != len(new_literal):
        raise RuntimeError("cannot replace archived stage payload in place")
    new_source = py_source.replace(old_literal, new_literal)
    source_at = 16 + stage.data + 25 + len(stage.name)
    patched[source_at:source_at + len(new_source)] = new_source
    ascii_words = struct.unpack("<2I", stage.name.encode("ascii").ljust(8, b"\0"))
    keys = ("WORD0", "WORD1", "WORD2", "WORD3", "ASCII_WORD0", "ASCII_WORD1",
            "NAME_LENGTH", "RECORD_LENGTH", "PAYLOAD_LENGTH", "PAYLOAD_FNV")
    values = (*words(stage.name), *ascii_words, len(stage.name), stage.length,
              len(stage_code), fnv1a(stage_code))
    definitions = tuple(f"EVO_STAGE_{key}=0x{value:x}u"
                        for key, value in zip(keys, values)) + ("EVO_STAGE_EXECUTE=1",)
    runner, _ = compile_payload(ROOT / "payload/archive_stage_decode_probe.c",
                                output / "runner", definitions)
    if len(runner) > 1024:
        raise RuntimeError("runner exceeds the disposable fixture slot")
    patched[16 + runner_at:16 + runner_at + len(runner)] = runner
    # The source fixture moved all later Archive records 4096 bytes down.
    original_target = target + 4096
    expected = (ROOT / ".build/dynamic-gc-one-reset-1oedglj2/working.flash").read_bytes()[
        16 + original_target:16 + original_target + 256]
    if len(expected) != 256 or expected == b"\xff" * 256:
        raise RuntimeError("missing completed stage block")
    cases = {"valid": patched, "bad_stage": bytearray(patched),
             "retired_checkpoint": bytearray(patched)}
    payload_marker = new_source.index(b"PAYLOAD = b'") + len(b"PAYLOAD = b'")
    cases["bad_stage"][source_at + payload_marker + 2] ^= 1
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
        if "resets: 0 " not in report:
            raise RuntimeError(f"{label}: guest reset")
        ram = read_ram(cli, bundle, flash, state,
                       {"marker": (0x2014065c, 4),
                        "checkpoint": (0x20140658, 4),
                        "callback": (0x200e638c, 4)})
        marker, selected, callback = (int.from_bytes(ram[key], "little")
                                       for key in ("marker", "checkpoint", "callback"))
        expected_marker = {"valid": 0x55, "bad_stage": 0x67,
                           "retired_checkpoint": 0}[label]
        expected_checkpoint = (0x57 if label == "retired_checkpoint" else
                               0x02002e0f)
        if (marker != expected_marker or selected != expected_checkpoint or
                callback != 0x20171201 or
                hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256):
            raise RuntimeError(f"{label}: Home callback state differs")
        if label == "valid":
            if (not changed or min(changed) < target or max(changed) >= target + 256 or
                    after[16 + target:16 + target + 256] != expected):
                raise RuntimeError("Home callback did not write the exact stage block")
        elif changed:
            raise RuntimeError(f"{label}: refusal changed flash")
        results[label] = {"changed_bytes": len(changed),
                          "marker": f"0x{marker:08x}",
                          "checkpoint": f"0x{selected:08x}",
                          "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
                          "screen": str(screen), "state": str(state),
                          "report": report.strip()}
    valid_flash = output / "valid.flash"
    before_nav = valid_flash.read_bytes()
    nav_screen = output / "valid-nav.png"
    nav_report = run(output / "valid-nav.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(valid_flash), "--load-state",
                     str(output / "valid.state"), "--keys", "right left wait=300",
                     "--max-cycles", "500000000", "--screenshot", str(nav_screen))
    if ("resets: 0 " not in nav_report or
            valid_flash.read_bytes() != before_nav or
            hashlib.sha256(nav_screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("Home navigation after stage write changed")
    summary = {"hook_fnv": f"0x{hook_fnv:08x}", "runner_bytes": len(runner),
               "stage_bytes": len(stage_code), "target": f"0x{target:08x}",
               "runner_location": f"0x{runner_at:08x}", "cases": results,
               "scope": "host-patched disposable emulator fixture only"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
