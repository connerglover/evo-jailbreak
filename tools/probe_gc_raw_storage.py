"""Measure whether guest GarbageCollect preserves unused raw Archive bytes.

Markers are written only to a disposable emulator flash copy, outside the
fixture's Archive records. This is a storage experiment, not an installer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_update_package import INSTALL_SHA256
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256


LOW_SITES = (0x700000, 0x900000, 0xB00000)
SITES = (0xD00000, 0xE00000, 0xF00000, 0xFF0000, 0xFFF000)


def screenshot_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefilled_evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path, default=ROOT /
                        "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent /
                        "ti84evo-emu/target/release")
    args = parser.parse_args()
    fixture, bundle, target = (args.prefilled_evidence_dir.resolve(),
                               args.bundle.resolve(), args.target.resolve())
    audit(bundle)
    prior = json.loads((fixture / "summary.json").read_text(encoding="utf-8"))
    if prior.get("preexisting_archive_programs") != ["USERKEEP", "USERNEXT", "USERTHRD"]:
        parser.error("expected the guest-created three-program Archive fixture")
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    if not cli.is_file() or not sender.is_file():
        parser.error("missing emulator CLI or sender")
    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="gc-raw-storage-", dir=output_root))
    flash = output / "working.flash"
    shutil.copyfile(fixture / "user-programs.flash", flash)
    before_delete = flash.read_bytes()
    run(output / "delete.txt", str(sender), str(bundle), str(flash),
        "UNUSED", "USERNEXT", str(output / "delete.state"), "--delete-python")
    deleted = flash.read_bytes()
    archive_changes = [i for i in range(0x680000, 0x1000000)
                       if before_delete[16 + i] != deleted[16 + i]]
    if (archive_changes != [0x00ffff68] or
            deleted[16 + 0x00ffff68] != 0):
        raise RuntimeError("guest deletion changed unexpected Archive bytes")
    lower_boots = {}
    for site in LOW_SITES:
        marker = b"EVOR" + struct.pack("<I", site)
        raw = bytearray(deleted)
        offset = 16 + site
        if raw[offset:offset + 8] != b"\xff" * 8:
            raise RuntimeError(f"lower marker site {site:#x} is occupied")
        raw[offset:offset + 8] = marker
        lower_flash = output / f"lower-{site:06x}.flash"
        lower_screen = output / f"lower-{site:06x}.png"
        lower_flash.write_bytes(raw)
        lower_report = run(output / f"lower-{site:06x}.txt", str(cli), "run",
                           str(bundle), "--flash-file", str(lower_flash),
                           "--max-cycles", "700000000", "--screenshot",
                           str(lower_screen))
        digest = screenshot_hash(lower_screen)
        if "resets: 0 " not in lower_report or digest != INSTALL_SHA256:
            raise RuntimeError(f"unexpected boot response to lower marker {site:#x}")
        lower_boots[f"0x{site:06x}"] = "Install OS & Apps"
    marked = bytearray(deleted)
    markers = {site: b"EVOR" + struct.pack("<I", site) for site in SITES}
    for site, marker in markers.items():
        offset = 16 + site
        if marked[offset:offset + len(marker)] != b"\xff" * len(marker):
            raise RuntimeError(f"marker site {site:#x} is occupied")
        marked[offset:offset + len(marker)] = marker
    flash.write_bytes(marked)
    home_state = output / "home.state"
    home_screen = output / "home.png"
    home = run(output / "home.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--max-cycles", "700000000",
               "--save-state", str(home_state), "--screenshot", str(home_screen))
    booted = flash.read_bytes()
    if ("resets: 0 " not in home or screenshot_hash(home_screen) != HOME_SHA256):
        raise RuntimeError("marked stock fixture failed its cold boot")
    if booted[16 + 0x380000:16 + 0x680000] != deleted[16 + 0x380000:16 + 0x680000]:
        raise RuntimeError("cold boot changed signed images")
    after_boot = {f"0x{site:06x}":
                  booted[16 + site:16 + site + 8] == marker
                  for site, marker in markers.items()}
    menu_state = output / "gc-menu.state"
    menu_screen = output / "gc-menu.png"
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(home_state),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(menu_state),
               "--screenshot", str(menu_screen))
    if "resets: 0 " not in menu or screenshot_hash(menu_screen) != GC_MENU_SHA256:
        raise RuntimeError("GarbageCollect confirmation menu was not reached")
    done_screen = output / "gc-done.png"
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(menu_state),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--screenshot", str(done_screen))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in done or screenshot_hash(done_screen) != GC_DONE_SHA256 or
            compacted[16 + 0x380000:16 + 0x680000] !=
            deleted[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("stock GarbageCollect did not finish cleanly")
    after_gc = {f"0x{site:06x}":
                compacted[16 + site:16 + site + 8] == marker
                for site, marker in markers.items()}
    relocated = {f"0x{site:06x}":
                 (f"0x{found - 16:06x}" if (found := compacted.find(
                     marker, 16 + 0x680000, 16 + 0x1000000)) >= 0 else None)
                 for site, marker in markers.items()}
    summary = {"lower_single_marker_boot_screens": lower_boots,
               "sites": [f"0x{site:06x}" for site in SITES],
               "marker_survived_cold_boot": after_boot,
               "marker_survived_guest_garbage_collect": after_gc,
               "marker_location_anywhere_after_gc": relocated,
               "signed_image_region_preserved": True,
               "evidence_dir": str(output),
               "scope": "host-placed raw markers on disposable emulator flash; guest OS GarbageCollect; no hardware test"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
