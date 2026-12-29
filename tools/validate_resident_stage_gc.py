"""Check GC relocation and boot copying of the resident stage runner."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256


RUNNER_RAM = 0x20171400
RUNNER_OFFSET = 8192
RUNNER_LENGTH = 836


def active_hashes(flash: bytes) -> Counter[str]:
    result: Counter[str] = Counter()
    for entry in entries(flash):
        if entry.status != 255:
            continue
        result[hashlib.sha256(
            flash[16 + entry.data:16 + entry.header + 44]).hexdigest()] += 1
    return result


def hook(flash: bytes):
    found = [entry for entry in entries(flash)
             if entry.name == "GCFIXB" and entry.status == 255]
    if len(found) != 1 or found[0].length != 12288:
        raise RuntimeError("missing unique resident GCFIXB")
    return found[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path,
                        help="output directory of probe_resident_first_tile_stage.py")
    parser.add_argument("--case", choices=("retired_checkpoint", "valid"),
                        default="retired_checkpoint")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    source = args.fixture.resolve()
    output = Path(tempfile.mkdtemp(prefix="resident-stage-gc-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(source / f"{args.case}.flash", flash)
    before = flash.read_bytes()
    before_hook = hook(before)
    resident = before[16 + before_hook.data + RUNNER_OFFSET:
                      16 + before_hook.data + RUNNER_OFFSET + RUNNER_LENGTH]
    if len(resident) != RUNNER_LENGTH:
        raise RuntimeError("short runner in source record")
    before_hashes = active_hashes(before)
    before_free = host_chain(before)[2]
    staged_before = sum(value != 255 for value in
                        before[16 + before_free - 6144:16 + before_free])
    menu_state = output / "menu.state"
    menu_screen = output / "menu.png"
    menu_report = run(output / "menu.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state",
                      str(source / f"{args.case}.state"),
                      "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                      "--max-cycles", "2400000000", "--save-state", str(menu_state),
                      "--screenshot", str(menu_screen))
    if ("resets: 0 " not in menu_report or
            hashlib.sha256(menu_screen.read_bytes()).hexdigest() != GC_MENU_SHA256):
        raise RuntimeError("GarbageCollect menu did not open")
    done_state = output / "done.state"
    done_screen = output / "done.png"
    done_report = run(output / "done.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(menu_state),
                      "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                      "--save-state", str(done_state), "--screenshot", str(done_screen))
    compacted = flash.read_bytes()
    (output / "compacted.flash").write_bytes(compacted)
    after_free = host_chain(compacted)[2]
    staged_after = sum(value != 255 for value in
                       compacted[16 + after_free - 6144:16 + after_free])
    after_hook = hook(compacted)
    same_runner = compacted[
        16 + after_hook.data + RUNNER_OFFSET:
        16 + after_hook.data + RUNNER_OFFSET + RUNNER_LENGTH] == resident
    if ("resets: 0 " not in done_report or
            hashlib.sha256(done_screen.read_bytes()).hexdigest() != GC_DONE_SHA256 or
            compacted[16 + 0x380000:16 + 0x680000] !=
            before[16 + 0x380000:16 + 0x680000] or
            active_hashes(compacted) != before_hashes or not same_runner):
        raise RuntimeError("GC reset or changed active Archive / signed images")
    cold_state = output / "cold.state"
    cold_screen = output / "cold.png"
    cold_report = run(output / "cold.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--keys", "wait=300",
                      "--max-cycles", "700000000", "--save-state", str(cold_state),
                      "--screenshot", str(cold_screen))
    ram = read_ram(cli, bundle, flash, cold_state,
                   {"runner": (RUNNER_RAM, RUNNER_LENGTH),
                    "marker": (0x2014065c, 4),
                    "checkpoint": (0x20140658, 4)})
    cold_flash = flash.read_bytes()
    marker = int.from_bytes(ram["marker"], "little")
    checkpoint = int.from_bytes(ram["checkpoint"], "little")
    cold_changes = [at for at in range(0x380000, 0x1000000)
                    if cold_flash[16 + at] != compacted[16 + at]]
    if ("resets: 0 " not in cold_report or
            hashlib.sha256(cold_screen.read_bytes()).hexdigest() != HOME_SHA256 or
            ram["runner"] != resident or
            (args.case == "retired_checkpoint" and (marker != 0 or checkpoint != 0x57)) or
            (args.case == "valid" and (marker != 0x5b or checkpoint != 0x02002e0f)) or
            cold_changes):
        raise RuntimeError(f"post-GC cold boot differs: marker={marker:#x}, "
                           f"checkpoint={checkpoint:#x}, changes={cold_changes[:8]}")
    summary = {"active_records": sum(before_hashes.values()),
               "runner_bytes": RUNNER_LENGTH,
               "hook_before": f"0x{before_hook.header:08x}",
               "hook_after": f"0x{after_hook.header:08x}",
               "runner_copied_after_gc": True,
               "signed_images_and_active_records_preserved": True,
               "post_gc_home_normal": True,
               "case": args.case,
               "post_gc_marker": f"0x{marker:08x}",
               "post_gc_checkpoint": f"0x{checkpoint:08x}",
               "post_gc_flash_unchanged": not cold_changes,
               "unheaded_staging_non_ff_before_gc": staged_before,
               "unheaded_staging_non_ff_after_gc": staged_after,
               "scope": "host-relocated disposable emulator fixture"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
