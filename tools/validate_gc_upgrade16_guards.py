"""Exercise GC migration refusal and partial-retirement paths in emulator."""

from __future__ import annotations

import hashlib
import json
import argparse
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_boot_record import build as build_record
from build_gc_upgrade16 import HEADER, DATA_SIZE, OLD_BOOTS, build
from probe_current_icon_gc import SOURCE
from validate_archive_wrap import KEYS, run
from validate_layout_app_installer import INSTALL_SHA256, STALE_SHA256
from validate_segmented_app_installer import PARTIAL_STAGE_SHA256


def trial(output: Path, label: str, fixture: bytes, program: Path,
          expected_changed: tuple[int, ...], expected_screen: str) -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    flash = output / f"{label}.flash"
    flash.write_bytes(fixture)
    sent = output / f"{label}-sent.state"
    run(output / f"{label}-send.txt", str(target / "evo-jailbreak.exe"),
        str(bundle), str(flash), str(program), "INSTALL", str(sent))
    before = flash.read_bytes()
    if before[16 + 0x380000:16 + 0x1000000] != fixture[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError(f"{label}: transfer changed flash")
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(target / "evo-cli.exe"),
                 "run", str(bundle), "--flash-file", str(flash),
                 "--load-state", str(sent), "--keys", KEYS,
                 "--max-cycles", "650000000", "--screenshot", str(screen))
    after = flash.read_bytes()
    changes = tuple(address for address in range(0x380000, 0x1000000)
                    if before[16 + address] != after[16 + address])
    screenshot_hash = hashlib.sha256(screen.read_bytes()).hexdigest()
    if ("resets: 0 " not in report or changes != expected_changed or
            screenshot_hash != expected_screen):
        raise RuntimeError(f"{label}: unexpected reset or flash mutation {changes[:8]}")
    return {"changed_bytes": len(changes),
            "first_changed_vmas": [f"0x{address:08x}" for address in changes[:3]],
            "screenshot_sha256": screenshot_hash}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", action="store_true")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-sdk16-guards-" if args.runner else
                                   "gc-upgrade16-guards-", dir=ROOT / ".build"))
    manifest = build(output / "candidate", runner=args.runner)
    programs = [Path(stage["program"]) for stage in manifest["stages"]]
    source = SOURCE.read_bytes()
    data, meta, _ = build_record(output / "record-build", runner=args.runner)
    size = len(data)
    header_stage = size // 1024
    retire_stage = header_stage + 1
    start = HEADER - size
    cases = {}

    changed_header = bytearray(source)
    changed_header[16 + 0x00FC3F98 + 43] ^= 1
    cases["existing_header_changed"] = trial(
        output, "existing-header-changed", bytes(changed_header), programs[0], (),
        STALE_SHA256)

    occupied_target = bytearray(source)
    occupied_target[16 + start] = 0
    cases["target_occupied"] = trial(
        output, "target-occupied", bytes(occupied_target), programs[0], (),
        PARTIAL_STAGE_SHA256)

    cases["header_before_data"] = trial(
        output, "header-before-data", source, programs[header_stage], (), STALE_SHA256)
    cases["retire_before_new_hook"] = trial(
        output, "retire-before-new-hook", source, programs[retire_stage], (), STALE_SHA256)

    prefix = bytearray(source)
    prefix[16 + start:16 + start + 512] = data[:512]
    expected_remainder = tuple(start + index for index in range(512, 1024)
                               if data[index] != 255)
    cases["word_aligned_prefix_resumed"] = trial(
        output, "word-aligned-prefix-resumed", bytes(prefix), programs[0],
        expected_remainder, INSTALL_SHA256)

    complete = bytearray(source)
    complete[16 + start:16 + start + 1024] = data[:1024]
    cases["completed_stage_noop"] = trial(
        output, "completed-stage-noop", bytes(complete), programs[0], (),
        INSTALL_SHA256)

    damaged_word = bytearray(source)
    damaged_word[16 + start] = data[0]
    cases["partial_word_refused"] = trial(
        output, "partial-word-refused", bytes(damaged_word), programs[0], (),
        PARTIAL_STAGE_SHA256)

    installed = bytearray(source)
    installed[16 + start:16 + HEADER] = data
    installed[16 + HEADER:16 + HEADER + 44] = meta
    installed[16 + OLD_BOOTS[0] + 4] = 0
    cases["partial_retirement_resume"] = trial(
        output, "partial-retirement-resume", bytes(installed), programs[retire_stage],
        tuple(sorted(address + 4 for address in OLD_BOOTS[1:])), INSTALL_SHA256)

    damaged = bytearray(installed)
    damaged[16 + start + 600] ^= 1
    cases["damaged_new_hook_refused"] = trial(
        output, "damaged-new-hook-refused", bytes(damaged), programs[retire_stage], (),
        STALE_SHA256)

    result = {"cases": cases, "scope": "synthetic emulator flash only",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
