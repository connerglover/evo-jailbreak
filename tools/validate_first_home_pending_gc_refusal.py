"""Emulator-only GarbageCollect during an unfinished raw first-Home install.

The paired Home state is made by deferring one callback in guest RAM only.
This control checks that moving the fixed-address stage records causes a
refusal, without running another installer stage or touching hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_checkpoint_journal import _token, SLOTS_AT
from probe_evop_archive_record import GC_DONE_PIXELS, GC_MENU_PIXELS, screen_pixels
from validate_archive_wrap import HOME_SHA256, run
from validate_combined_hook_install_guest import (
    HOOK, HOOK_DATA_SHA256, HOOK_HEADER_SHA256, sha,
)
from validate_combined_journal_archive_guest import INNER_AT
from validate_combined_journal_two_stage_resume_guest import PERSISTENT, SIGNED
from validate_first_home_pending_reset_same_flash import WRAPPER, gdb_defer
from validate_first_home_raw_three_guest import boot_case, load_fixture


def active_records(image: bytes) -> list[tuple[int, str, str]]:
    return sorted((row.type_id, row.name,
                   hashlib.sha256(image[16 + row.data:16 + row.header + 44]).hexdigest())
                  for row in entries(image) if row.status == 255)


def main() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--case", choices=("progress1", "torn1"), default="progress1")
    args = parser.parse_args()
    fixture = args.fixture.resolve()
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    if (sha(hook_data), sha(hook_header)) != (HOOK_DATA_SHA256, HOOK_HEADER_SHA256):
        raise RuntimeError("pinned GCFIXC hook differs")
    seeded, _, journal_data, digest, targets, _, _, _ = load_fixture(
        fixture, hook_data, hook_header)
    wrapper = (fixture / "final/wrapper-build/payload.bin").read_bytes()
    if not 0 < len(wrapper) <= 112:
        raise RuntimeError("saved first-Home wrapper differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    if not cli.is_file():
        raise RuntimeError("emulator CLI missing")
    output = Path(tempfile.mkdtemp(prefix="pending-gc-refusal-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    image = bytearray(seeded)
    address, part = targets[0]
    image[16 + address:16 + address + len(part)] = part
    slot = journal_data + INNER_AT + SLOTS_AT
    image[16 + slot:16 + slot + 8] = _token(digest, 0)
    if args.case == "torn1":
        address, part = targets[1]
        image[16 + address:16 + address + len(part)] = part
        image[16 + slot + 8:16 + slot + 12] = _token(digest, 1)[:4]
    pending = bytes(image)
    flash = output / "pending.flash"
    flash.write_bytes(pending)
    before = output / "wrapper.state"
    report = run(output / "wrapper.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--break", f"{WRAPPER:08x}",
                 "--max-cycles", "700000000", "--save-state", str(before))
    if (f"stop: breakpoint pc=0x{WRAPPER:08x}" not in report or
            "resets: 0 " not in report or
            flash.read_bytes()[PERSISTENT] != pending[PERSISTENT]):
        raise RuntimeError("pending cold boot changed flash or missed wrapper")
    deferred = output / "deferred.state"
    gdb_defer(cli, bundle, flash, before, deferred, wrapper)
    if flash.read_bytes()[PERSISTENT] != pending[PERSISTENT]:
        raise RuntimeError("RAM-only callback deferral changed persistent flash")
    home = output / "pending-home.state"
    screen = output / "pending-home.png"
    home_report = run(output / "pending-home.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(deferred),
                      "--keys", "wait=300", "--max-cycles", "700000000",
                      "--save-state", str(home), "--screenshot", str(screen))
    if ("resets: 0 " not in home_report or
            hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256 or
            flash.read_bytes()[PERSISTENT] != pending[PERSISTENT]):
        raise RuntimeError("pending Home did not preserve paired flash")

    menu_state = output / "gc-menu.state"
    menu_screen = output / "gc-menu.png"
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(home),
               "--keys", "2nd 0 " + "down " * 94 +
               "enter enter wait=300", "--max-cycles", "2400000000",
               "--save-state", str(menu_state), "--screenshot", str(menu_screen))
    if "resets: 0 " not in menu or screen_pixels(menu_screen) != GC_MENU_PIXELS:
        raise RuntimeError("GC confirmation screen differed; no GC executed")
    if flash.read_bytes()[PERSISTENT] != pending[PERSISTENT]:
        raise RuntimeError("GC menu changed pending flash")
    done_screen = output / "gc-done.png"
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(menu_state),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--save-state", str(output / "gc-done.state"),
               "--screenshot", str(done_screen))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in done or screen_pixels(done_screen) != GC_DONE_PIXELS or
            active_records(compacted) != active_records(pending) or
            compacted[SIGNED] != pending[SIGNED]):
        raise RuntimeError("GC did not preserve active records and signed images")
    old_journal = next(row.data for row in entries(pending) if row.name == "EVJOUR")
    new_journal = next(row.data for row in entries(compacted) if row.name == "EVJOUR")
    if old_journal == new_journal:
        raise RuntimeError("GC did not relocate the pending journal")
    case = boot_case(output, "post-gc-cold", compacted, cli, bundle)
    after = (output / "post-gc-cold.flash").read_bytes()
    if (case["guest_resets"] != 0 or case["home_source"] != "1100" or
            case["marker"] not in (91, 99) or
            after[PERSISTENT] != compacted[PERSISTENT] or
            after[SIGNED] != compacted[SIGNED]):
        raise RuntimeError(f"post-GC first-Home callback did not refuse without writes: {case}")
    result = {"scope": "host-seeded pending-install GC refusal; emulator only",
              "output": str(output), "case": args.case, "progress_before_gc": 1,
              "journal_moved": True,
              "active_archive_records_identical": True,
              "signed_images_identical": True,
              "post_gc_callback_marker": case["marker"],
              "post_gc_guest_resets": case["guest_resets"],
              "post_gc_persistent_writes": False,
              "hardware": False, "guest_installer": False}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2), flush=True)
    return result


if __name__ == "__main__":
    main()
