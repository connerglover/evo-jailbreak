"""Run a second guest Archive compaction with an unsigned App installed.

Input is a completed validate_archive_mutations.py evidence directory. All
writes occur in disposable emulator flash copies; this does not test hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import HOME_SHA256, run
from validate_unsigned_archive_app import HEADER, RECORD, START, launcher_pointer


GC_PROMPT_SHA256 = "154139665ba87b21c24df848a2d204cba0f3706bdcd7668b403a697e807657a4"
GC_DONE_SHA256 = "bf34d3e0b04d7100f9da2c8a0cae8619d95accf0811bc54c3d3268bb023fd356"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    source, bundle, target = args.evidence_dir.resolve(), args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    prior = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    if not prior.get("compacted_fresh_boot_registered_app"):
        parser.error("input evidence lacks a completed first compaction")
    app = json.loads((Path(prior["source_evidence_dir"]) / "summary.json").read_text(encoding="utf-8"))
    callback = int(app["image_manifest"]["callback_vma"], 16) & ~1
    expected_open = prior["compacted_open_sha256"]
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"missing emulator tool: {binary}")

    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="repeat-compaction-", dir=output_root))
    original = (source / "gc-cold.flash").read_bytes()
    if original[:8] != b"EVOFLASH":
        raise RuntimeError("unexpected source flash format")
    protected = original[16 + START:16 + HEADER + 44]
    signed = original[16 + 0x380000:16 + 0x680000]
    flash = output / "working.flash"
    flash.write_bytes(original)
    program = output / "CYCLETWO.py"
    program.write_bytes(b"# SECOND COMPACTION\n" + b"C" * 23980 + b"\n")
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "CYCLETWO", str(output / "sent.state"), "--archive")
    listing_flash = output / "before-delete-directory.flash"
    shutil.copyfile(flash, listing_flash)
    listing = run(output / "before-delete-directory.txt", str(sender), str(bundle),
                  str(listing_flash), str(output / "before-delete-directory.cbor"),
                  "UNUSED", str(output / "before-delete-directory.state"),
                  "--app-directory")
    if (listing.splitlines().count("APPIMG type=15 archived=true") != 1 or
            listing.splitlines().count("CYCLETWO type=15 archived=true") != 1):
        raise RuntimeError("second-cycle variable was not visible in Archive")
    before_delete = flash.read_bytes()
    run(output / "delete.txt", str(sender), str(bundle), str(flash),
        "UNUSED", "CYCLETWO", str(output / "deleted.state"), "--delete-python")
    deleted = flash.read_bytes()
    changed_at_delete = [address for address in range(0x680000, 0x1000000)
                         if before_delete[16 + address] != deleted[16 + address]]
    if (len(changed_at_delete) != 1 or
            before_delete[16 + changed_at_delete[0]] != 0xff or
            deleted[16 + changed_at_delete[0]] != 0 or
            deleted[16 + START:16 + HEADER + 44] != protected or
            deleted[16 + 0x380000:16 + 0x680000] != signed):
        raise RuntimeError("second-cycle deletion changed more than its Archive status byte")
    home_flash = output / "home.flash"
    shutil.copyfile(flash, home_flash)
    home_state = output / "home.state"
    home_screen = output / "home.png"
    home = run(output / "home.txt", str(cli), "run", str(bundle),
               "--flash-file", str(home_flash), "--max-cycles", "700000000",
               "--save-state", str(home_state), "--screenshot", str(home_screen))
    if ("resets: 0" not in home or
            hashlib.sha256(home_screen.read_bytes()).hexdigest() != HOME_SHA256 or
            launcher_pointer(cli, bundle, home_flash, home_state) != RECORD):
        raise RuntimeError("unsigned App did not survive deletion before second compaction")

    menu_flash = output / "gc-menu.flash"
    shutil.copyfile(home_flash, menu_flash)
    menu_state = output / "gc-menu.state"
    menu_screen = output / "gc-menu.png"
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(menu_flash), "--load-state", str(home_state),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(menu_state),
               "--screenshot", str(menu_screen))
    if ("resets: 0" not in menu or
            hashlib.sha256(menu_screen.read_bytes()).hexdigest() != GC_PROMPT_SHA256):
        raise RuntimeError("second GarbageCollect prompt did not appear")
    done_flash = output / "gc-done.flash"
    shutil.copyfile(menu_flash, done_flash)
    done_screen = output / "gc-done.png"
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(done_flash), "--load-state", str(menu_state),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--screenshot", str(done_screen))
    if ("resets: 0" not in done or
            hashlib.sha256(done_screen.read_bytes()).hexdigest() != GC_DONE_SHA256):
        raise RuntimeError("second GarbageCollect did not finish")
    compacted = done_flash.read_bytes()
    moved = sum(a != b for a, b in zip(home_flash.read_bytes()[16 + 0x680000:16 + START],
                                       compacted[16 + 0x680000:16 + START]))
    if (moved < 1000 or compacted[16 + START:16 + HEADER + 44] != protected or
            compacted[16 + 0x380000:16 + 0x680000] != signed):
        raise RuntimeError("second compaction did not reclaim bytes safely")
    cold_flash = output / "cold.flash"
    shutil.copyfile(done_flash, cold_flash)
    cold_state = output / "cold.state"
    cold_screen = output / "cold.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(cold_flash), "--max-cycles", "700000000",
               "--save-state", str(cold_state), "--screenshot", str(cold_screen))
    if ("resets: 0" not in cold or
            hashlib.sha256(cold_screen.read_bytes()).hexdigest() != HOME_SHA256 or
            launcher_pointer(cli, bundle, cold_flash, cold_state) != RECORD):
        raise RuntimeError("unsigned App did not register after second compaction")
    directory_flash = output / "directory.flash"
    shutil.copyfile(cold_flash, directory_flash)
    directory = run(output / "directory.txt", str(sender), str(bundle),
                    str(directory_flash), str(output / "directory.cbor"),
                    "UNUSED", str(output / "directory.state"), "--app-directory")
    if (directory.splitlines().count("APPIMG type=15 archived=true") != 1 or
            "CYCLETWO type=15 archived=true" in directory.splitlines()):
        raise RuntimeError("Archive directory changed after second compaction")
    launch_flash = output / "launch.flash"
    shutil.copyfile(cold_flash, launch_flash)
    launched = run(output / "launch.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(launch_flash), "--load-state", str(cold_state),
                   "--keys", "down down down down enter wait=300",
                   "--break", f"{callback:08x}", "--max-cycles", "300000000")
    if ("resets: 0" not in launched or
            f"stop: breakpoint pc=0x{callback:08x}" not in launched):
        raise RuntimeError("unsigned App callback failed after second compaction")
    open_flash = output / "open.flash"
    shutil.copyfile(cold_flash, open_flash)
    open_screen = output / "open.png"
    opened = run(output / "open.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(open_flash), "--load-state", str(cold_state),
                 "--keys", "down down down down enter wait=300",
                 "--max-cycles", "300000000", "--screenshot", str(open_screen))
    if ("resets: 0" not in opened or
            hashlib.sha256(open_screen.read_bytes()).hexdigest() != expected_open):
        raise RuntimeError("unsigned App opening screen changed after second compaction")
    summary = {"first_cycle_evidence_dir": str(source), "app_source": app["app_source"],
               "second_delete_status_vma": f"0x{changed_at_delete[0]:08x}",
               "second_compaction_changed_lower_archive_bytes": moved,
               "fresh_boot_registered_app": True, "callback_reached": True,
               "open_sha256": expected_open, "evidence_dir": str(output),
               "scope": "two guest GarbageCollect cycles on disposable emulator flash; no hardware"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
