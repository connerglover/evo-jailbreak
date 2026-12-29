"""Verify GC erases staging and the resident runner restarts stage 0."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_stage_gc import active_hashes, hook


SOURCE = ROOT / ".build/two-stage-restart-rlef2bwa"
RUNNER_RAM = 0x20171400
RUNNER_LENGTH = 1016


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="two-stage-gc-restart-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE / "normal.flash", flash)
    before = flash.read_bytes()
    active = active_hashes(before)
    resident = before[16 + hook(before).data + 8192:
                      16 + hook(before).data + 8192 + RUNNER_LENGTH]
    before_free = host_chain(before)[2]
    staged_before = sum(value != 255 for value in
                        before[16 + before_free - 6144:16 + before_free])
    menu_state = output / "menu.state"
    menu_screen = output / "menu.png"
    menu_report = run(output / "menu.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state",
                      str(SOURCE / "normal.state"),
                      "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                      "--max-cycles", "2400000000", "--save-state", str(menu_state),
                      "--screenshot", str(menu_screen))
    if ("resets: 0 " not in menu_report or
            hashlib.sha256(menu_screen.read_bytes()).hexdigest() != GC_MENU_SHA256):
        raise RuntimeError("GC menu did not open")
    done_screen = output / "done.png"
    done_report = run(output / "done.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(menu_state),
                      "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                      "--screenshot", str(done_screen))
    compacted = flash.read_bytes()
    (output / "compacted.flash").write_bytes(compacted)
    free = host_chain(compacted)[2]
    staged_after = sum(value != 255 for value in
                       compacted[16 + free - 6144:16 + free])
    new_hook = hook(compacted)
    if ("resets: 0 " not in done_report or
            hashlib.sha256(done_screen.read_bytes()).hexdigest() != GC_DONE_SHA256 or
            active_hashes(compacted) != active or
            compacted[16 + 0x380000:16 + 0x680000] !=
            before[16 + 0x380000:16 + 0x680000] or
            compacted[16 + new_hook.data + 8192:
                      16 + new_hook.data + 8192 + RUNNER_LENGTH] != resident or
            staged_before == 0 or staged_after != 0):
        raise RuntimeError("GC did not preserve active records and clear staging")

    target = free - 6144
    paused = (ROOT / ".build/dynamic-gc-one-reset-1oedglj2/paused.flash").read_bytes()
    completed = (ROOT / ".build/dynamic-gc-one-reset-1oedglj2/working.flash").read_bytes()
    old_target = host_chain(paused)[2] - 6144
    expected = completed[16 + old_target:16 + old_target + 256]
    if len(expected) != 256 or expected == b"\xff" * 256:
        raise RuntimeError("missing canonical stage-0 bytes")
    cold_state = output / "cold.state"
    cold_screen = output / "cold.png"
    cold_report = run(output / "cold.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--keys", "wait=300",
                      "--max-cycles", "700000000", "--save-state", str(cold_state),
                      "--screenshot", str(cold_screen))
    after = flash.read_bytes()
    changed = [at for at in range(0x380000, 0x1000000)
               if compacted[16 + at] != after[16 + at]]
    ram = read_ram(cli, bundle, flash, cold_state,
                   {"runner": (RUNNER_RAM, RUNNER_LENGTH),
                    "marker": (0x2014065c, 4),
                    "checkpoint": (0x20140658, 4)})
    if ("resets: 0 " not in cold_report or
            hashlib.sha256(cold_screen.read_bytes()).hexdigest() != HOME_SHA256 or
            ram["runner"] != resident or
            int.from_bytes(ram["marker"], "little") != 0x55 or
            int.from_bytes(ram["checkpoint"], "little") != 0x02002e0f or
            not changed or min(changed) < target or max(changed) >= target + 256 or
            after[16 + target:16 + target + 256] != expected):
        raise RuntimeError("cold boot did not restart with exact stage-0 write")
    summary = {"active_records_preserved": sum(active.values()),
               "hook_before": f"0x{hook(before).header:08x}",
               "hook_after": f"0x{new_hook.header:08x}",
               "staged_non_ff_before_gc": staged_before,
               "staged_non_ff_after_gc": staged_after,
               "post_gc_stage0_changed_bytes": len(changed),
               "post_gc_target": f"0x{target:08x}",
               "post_gc_runner_ram_match": True,
               "scope": "host-patched disposable emulator fixture"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
