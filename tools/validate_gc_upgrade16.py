"""Run the guarded GCBOOT migration as guest Python, then guest GC twice.

Only the two synthetic user variable names are host-adjusted so the emulator
USB sender can delete them by name. The App migration itself uses the five
generated Python programs, with each Archive mutation checked byte for byte.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_boot_record import build as build_record
from build_gc_upgrade16 import (DATA_SIZE, HEADER, OLD_BOOTS,
                                REQUIRED_HEADERS, build)
from build_segmented_app_installer import fnv1a
from probe_current_icon_gc import SOURCE, records
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches
from validate_unsigned_archive_app import launcher_pointer


def rename_synthetic_users(image: bytearray) -> None:
    for header, name in ((0x00FFFFD4, "USERAAAA"),
                         (0x00FF9FD0, "USERBBBB")):
        size = struct.unpack_from("<I", image, 16 + header + 16)[0]
        start = header - ((size + 3) & ~3)
        image[16 + start + 20:16 + start + 28] = name.encode("ascii")
        struct.pack_into("<8H", image, 16 + header + 28,
                         *(0xE800 + ord(char) - ord("A") for char in name))


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-upgrade16-validator-", dir=ROOT / ".build"))
    manifest = build(output / "candidate")
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    image = bytearray(flash.read_bytes())
    rename_synthetic_users(image)
    flash.write_bytes(image)
    original = flash.read_bytes()
    start = HEADER - DATA_SIZE
    if original[16 + start:16 + HEADER + 44] != b"\xff" * (DATA_SIZE + 44):
        raise RuntimeError("synthetic migration target is not fully erased")
    for address, expected in REQUIRED_HEADERS:
        if fnv1a(original[16 + address:16 + address + 44]) != expected:
            raise RuntimeError(f"existing header at {address:#x} changed")
    expected_data, expected_meta, _ = build_record(output / "expected-build")
    changed_stages = []
    for stage in manifest["stages"]:
        index = stage["index"]
        program = Path(stage["program"])
        if hashlib.sha256(program.read_bytes()).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"generated stage {index} changed")
        before = flash.read_bytes()
        sent_state = output / f"stage-{index:02d}-sent.state"
        run(output / f"stage-{index:02d}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "INSTALL", str(sent_state))
        if flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != (
                before[16 + 0x680000:16 + 0x1000000]):
            raise RuntimeError(f"sending stage {index} changed Archive")
        report = run(output / f"stage-{index:02d}.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(flash), "--load-state",
                     str(sent_state), "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(output / f"stage-{index:02d}.png"))
        after = flash.read_bytes()
        if ("resets: 0 " not in report or
                not screenshot_matches(output / f"stage-{index:02d}.png",
                                       INSTALL_SHA256) or
                after[16 + 0x380000:16 + 0x680000] !=
                original[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"stage {index} did not complete normally")
        differences = [address for address in range(0x680000, 0x1000000)
                       if before[16 + address] != after[16 + address]]
        if index < 3:
            at = start + index * 1024
            expected = expected_data[index * 1024:(index + 1) * 1024]
            if (after[16 + at:16 + at + 1024] != expected or
                    any(address < at or address >= at + 1024 for address in differences)):
                raise RuntimeError(f"stage {index} changed an unexpected Archive byte")
        elif index == 3:
            if (after[16 + HEADER:16 + HEADER + 44] != expected_meta or
                    any(address < HEADER or address >= HEADER + 44
                        for address in differences)):
                raise RuntimeError("GCBOOT header stage changed unexpected Archive bytes")
            intermediate_state = output / "header-only-cold.state"
            intermediate = run(output / "header-only-cold.txt", str(cli), "run",
                               str(bundle), "--flash-file", str(flash),
                               "--max-cycles", "700000000", "--save-state",
                               str(intermediate_state), "--screenshot",
                               str(output / "header-only-cold.png"))
            if ("resets: 0 " not in intermediate or
                    hashlib.sha256((output / "header-only-cold.png").read_bytes()).hexdigest()
                    != HOME_SHA256 or
                    launcher_pointer(cli, bundle, flash, intermediate_state) != 0x20140600):
                raise RuntimeError("new hook did not boot before old hooks were retired")
        else:
            expected_changes = [address + 4 for address in OLD_BOOTS]
            if differences != sorted(expected_changes) or any(
                    before[16 + address] != 255 or after[16 + address] != 0
                    for address in differences):
                raise RuntimeError("retirement changed unexpected Archive bytes")
        changed_stages.append({"index": index, "changed_bytes": len(differences)})
    installed = flash.read_bytes()
    archive = records(installed)
    if (archive["GCBOOT"]["status"] != 255 or
            any(archive[name]["status"] != 0
                for name in ("BOOTMARK", "BOOTEVCA", "BOOTICON"))):
        raise RuntimeError("migration left the wrong boot hooks active")
    gc_report = run(output / "gc-validation.txt", "python",
                    str(ROOT / "tools/probe_gc_boot_app.py"),
                    "--installed-flash", str(flash))
    gc_summary = json.loads(gc_report)
    if (not gc_summary.get("post_gc_reset_ram_preserved_both_unsigned_apps_and_icon") or
            not gc_summary.get("second_post_gc_live_launcher_rebased")):
        raise RuntimeError("guest-installed migration failed GC validation")
    summary = {"stages": changed_stages,
               "installed_flash_sha256": hashlib.sha256(installed).hexdigest(),
               "signed_images_preserved": installed[16 + 0x380000:16 + 0x680000] ==
                   original[16 + 0x380000:16 + 0x680000],
               "guest_gc_summary": gc_summary,
               "scope": "guest-installed migration on synthetic emulator flash; no hardware",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
