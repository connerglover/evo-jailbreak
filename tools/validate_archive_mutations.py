"""Check unsigned Archive App after replacement, deletion, and OS compaction.

Requires a completed validate_unsigned_archive_app.py evidence directory.
All writes and boots use disposable emulator flash copies; emulator only.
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
from validate_unsigned_archive_app import (HEADER, IMAGE_VMA, RECORD, START,
                                           SMARTPAD_OPEN_SHA256, launcher_pointer)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    source, bundle, target = args.evidence_dir.resolve(), args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    prior = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    if (not prior.get("guest_installed_unsigned_image") or
            not prior.get("post_transfer_variable_listed_in_directory")):
        parser.error("evidence directory lacks an installed App and archived PADTEST")
    callback = int(prior["image_manifest"]["callback_vma"], 16) & ~1
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"missing emulator tool: {binary}")

    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="archive-mutations-", dir=output_root))
    original = (source / "archive-pressure.flash").read_bytes()
    if original[:8] != b"EVOFLASH":
        raise RuntimeError("unexpected source flash format")
    signed_images = original[16 + 0x380000:16 + 0x680000]
    protected = original[16 + START:16 + HEADER + 44]
    if protected == b"\xff" * len(protected):
        raise RuntimeError("source has no Archive boot hook or App holder")

    cases = (("replace", "PADTEST", b"# REPLACED\n" + b"B" * 8990 + b"\n"),
             ("large", "BIGPAD", b"# LARGE\n" + b"C" * 39990 + b"\n"))
    flash = output / "working.flash"
    flash.write_bytes(original)
    results = []
    for label, name, contents in cases:
        program = output / f"{label}.py"
        program.write_bytes(contents)
        state = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), name, str(state), "--archive")
        current = flash.read_bytes()
        if contents[:10].strip(b"# \n") not in current[16 + 0xE00000:]:
            raise RuntimeError(f"{label} payload marker missing from Archive flash")
        if (current[16 + START:16 + HEADER + 44] != protected or
                current[16 + 0x380000:16 + 0x680000] !=
                signed_images):
            raise RuntimeError(f"{label} transfer changed the App hook, holder, or signed images")
        listing_flash = output / f"{label}-directory.flash"
        shutil.copyfile(flash, listing_flash)
        listing = run(output / f"{label}-directory.txt", str(sender), str(bundle),
                      str(listing_flash), str(output / f"{label}-directory.cbor"),
                      "UNUSED", str(output / f"{label}-directory.state"),
                      "--app-directory")
        lines = listing.splitlines()
        if (lines.count("APPIMG type=15 archived=true") != 1 or
                lines.count("PADTEST type=15 archived=true") != 1 or
                (label == "large" and lines.count("BIGPAD type=15 archived=true") != 1)):
            raise RuntimeError(f"{label} transfer changed Archive directory: {listing[-500:]}")
        results.append({"case": label, "program_bytes": len(contents),
                        "directory_has_app_and_variables": True,
                        "app_and_signed_image_bytes_preserved": True})

    deletions = []
    for name in ("PADTEST", "BIGPAD"):
        label = f"delete-{name.lower()}"
        before = flash.read_bytes()
        run(output / f"{label}.txt", str(sender), str(bundle), str(flash),
            "UNUSED", name, str(output / f"{label}.state"), "--delete-python")
        current = flash.read_bytes()
        archive_changes = [address for address in range(0x680000, 0x1000000)
                           if before[16 + address] != current[16 + address]]
        if (len(archive_changes) != 1 or
                before[16 + archive_changes[0]] != 0xff or
                current[16 + archive_changes[0]] != 0):
            raise RuntimeError(f"deleting {name} changed more than its Archive status byte")
        if (current[16 + START:16 + HEADER + 44] != protected or
                current[16 + 0x380000:16 + 0x680000] != signed_images):
            raise RuntimeError(f"deleting {name} changed the App hook, holder, or signed images")
        listing_flash = output / f"{label}-directory.flash"
        shutil.copyfile(flash, listing_flash)
        listing = run(output / f"{label}-directory.txt", str(sender), str(bundle),
                      str(listing_flash), str(output / f"{label}-directory.cbor"),
                      "UNUSED", str(output / f"{label}-directory.state"),
                      "--app-directory")
        lines = listing.splitlines()
        if (lines.count("APPIMG type=15 archived=true") != 1 or
                f"{name} type=15 archived=true" in lines or
                (name == "PADTEST" and "BIGPAD type=15 archived=true" not in lines) or
                (name == "BIGPAD" and "PADTEST type=15 archived=true" in lines)):
            raise RuntimeError(f"deleting {name} left an unexpected Archive directory: {listing[-500:]}")
        deletions.append({"name": name, "absent_from_directory": True,
                          "app_and_signed_image_bytes_preserved": True,
                          "archive_status_byte_vma": f"0x{archive_changes[0]:08x}"})

    boot_flash = output / "cold.flash"
    shutil.copyfile(flash, boot_flash)
    boot_state = output / "cold.state"
    boot = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(boot_flash), "--max-cycles", "700000000",
               "--save-state", str(boot_state))
    if ("resets: 0" not in boot or "stop: cycle-limit" not in boot or
            launcher_pointer(cli, bundle, boot_flash, boot_state) != RECORD):
        raise RuntimeError("unsigned App did not register after Archive mutations")
    launch_flash = output / "launch.flash"
    shutil.copyfile(boot_flash, launch_flash)
    launched = run(output / "launch.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(launch_flash), "--load-state", str(boot_state),
                   "--keys", "down down down down enter wait=300",
                   "--break", f"{callback:08x}", "--max-cycles", "300000000")
    if "resets: 0" not in launched or f"stop: breakpoint pc=0x{callback:08x}" not in launched:
        raise RuntimeError("unsigned App callback not reached after Archive mutations")
    screen_flash = output / "open.flash"
    shutil.copyfile(boot_flash, screen_flash)
    screenshot = output / "open.png"
    opened = run(output / "open.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(screen_flash), "--load-state", str(boot_state),
                 "--keys", "down down down down enter wait=300",
                 "--max-cycles", "300000000", "--screenshot", str(screenshot))
    open_sha256 = hashlib.sha256(screenshot.read_bytes()).hexdigest()
    expected_open = prior["fresh_boots"][0].get("open_sha256")
    if expected_open is None and prior.get("app_source") == "relocated_stock_smartpad":
        expected_open = SMARTPAD_OPEN_SHA256
    if expected_open is None:
        parser.error("source evidence lacks a pinned App opening screenshot hash")
    if "resets: 0" not in opened or open_sha256 != expected_open:
        raise RuntimeError("unsigned App opening screen changed after Archive mutations")

    gc_flash = output / "gc-menu.flash"
    shutil.copyfile(boot_flash, gc_flash)
    gc_menu_state = output / "gc-menu.state"
    gc_menu_screen = output / "gc-menu.png"
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(gc_flash), "--load-state", str(boot_state),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(gc_menu_state),
               "--screenshot", str(gc_menu_screen))
    if ("resets: 0" not in menu or
            hashlib.sha256(gc_menu_screen.read_bytes()).hexdigest() !=
            "154139665ba87b21c24df848a2d204cba0f3706bdcd7668b403a697e807657a4"):
        raise RuntimeError("GarbageCollect confirmation menu did not appear")
    gc_done_flash = output / "gc-done.flash"
    shutil.copyfile(gc_flash, gc_done_flash)
    gc_done_screen = output / "gc-done.png"
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(gc_done_flash), "--load-state", str(gc_menu_state),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--screenshot", str(gc_done_screen))
    if ("resets: 0" not in done or
            hashlib.sha256(gc_done_screen.read_bytes()).hexdigest() !=
            "bf34d3e0b04d7100f9da2c8a0cae8619d95accf0811bc54c3d3268bb023fd356"):
        raise RuntimeError("GarbageCollect did not reach its Done screen")
    before_gc, after_gc = boot_flash.read_bytes(), gc_done_flash.read_bytes()
    changed = sum(a != b for a, b in zip(before_gc[16 + 0x680000:16 + START],
                                         after_gc[16 + 0x680000:16 + START]))
    if (changed < 1000 or after_gc[16 + START:16 + HEADER + 44] != protected or
            after_gc[16 + 0x380000:16 + 0x680000] != signed_images):
        raise RuntimeError("Archive compaction did not move lower records safely")
    gc_cold_flash = output / "gc-cold.flash"
    shutil.copyfile(gc_done_flash, gc_cold_flash)
    gc_cold_state = output / "gc-cold.state"
    gc_cold_screen = output / "gc-cold.png"
    gc_boot = run(output / "gc-cold.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(gc_cold_flash), "--max-cycles", "700000000",
                  "--save-state", str(gc_cold_state), "--screenshot", str(gc_cold_screen))
    if ("resets: 0" not in gc_boot or "stop: cycle-limit" not in gc_boot or
            hashlib.sha256(gc_cold_screen.read_bytes()).hexdigest() != HOME_SHA256 or
            launcher_pointer(cli, bundle, gc_cold_flash, gc_cold_state) != RECORD):
        raise RuntimeError("unsigned App did not register after a compacted cold boot")
    gc_directory_flash = output / "gc-directory.flash"
    shutil.copyfile(gc_cold_flash, gc_directory_flash)
    gc_directory = run(output / "gc-directory.txt", str(sender), str(bundle),
                       str(gc_directory_flash), str(output / "gc-directory.cbor"),
                       "UNUSED", str(output / "gc-directory.state"), "--app-directory")
    gc_lines = gc_directory.splitlines()
    if (gc_lines.count("APPIMG type=15 archived=true") != 1 or
            any(f"{name} type=15 archived=true" in gc_lines for name in ("PADTEST", "BIGPAD"))):
        raise RuntimeError("compacted Archive directory lost the App or retained deleted variables")
    gc_launch_flash = output / "gc-launch.flash"
    shutil.copyfile(gc_cold_flash, gc_launch_flash)
    gc_launch = run(output / "gc-launch.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(gc_launch_flash), "--load-state", str(gc_cold_state),
                    "--keys", "down down down down enter wait=300",
                    "--break", f"{callback:08x}", "--max-cycles", "300000000")
    if ("resets: 0" not in gc_launch or
            f"stop: breakpoint pc=0x{callback:08x}" not in gc_launch):
        raise RuntimeError("unsigned App callback was not reached after compaction")
    gc_open_flash = output / "gc-open.flash"
    shutil.copyfile(gc_cold_flash, gc_open_flash)
    gc_open_screen = output / "gc-open.png"
    gc_open = run(output / "gc-open.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(gc_open_flash), "--load-state", str(gc_cold_state),
                  "--keys", "down down down down enter wait=300",
                  "--max-cycles", "300000000", "--screenshot", str(gc_open_screen))
    if ("resets: 0" not in gc_open or
            hashlib.sha256(gc_open_screen.read_bytes()).hexdigest() != expected_open):
        raise RuntimeError("unsigned App opening screen changed after compaction")
    summary = {"source_evidence_dir": str(source), "app_image_vma": f"0x{IMAGE_VMA:08x}",
               "cases": results, "deletions": deletions,
               "fresh_boot_registered_app": True,
               "fresh_boot_reached_callback": True, "open_sha256": open_sha256,
               "garbage_collect_changed_lower_archive_bytes": changed,
               "compacted_fresh_boot_registered_app": True,
               "compacted_fresh_boot_reached_callback": True,
               "compacted_open_sha256": expected_open,
               "flash_sha256": hashlib.sha256(flash.read_bytes()).hexdigest(),
               "compacted_flash_sha256": hashlib.sha256(after_gc).hexdigest(),
               "evidence_dir": str(output),
               "scope": "disposable emulator flash only; one explicit GarbageCollect after two deletions; no hardware test"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
