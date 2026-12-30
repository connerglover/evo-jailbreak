"""Check that Reset RAM alone starts the resident archived GC upgrade.

Uses a disposable GCFIXD emulator fixture, never the calculator. The five
Archive wrappers are transferred while the checkpoint is absent; after the
checkpoint transfer, the OS Reset RAM menu is the only execution trigger.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256, run
from validate_ram_reset_menu import SCREENS


DEFAULT_SOURCE = ROOT / ".build/guest-resident-upgrade-ta8aqbsi/working.flash"
DEFAULT_PACKAGE = ROOT / ".build/resident-bundle-usb-v3"
DEFAULT_COMPLETE = ROOT / ".build/resident-bundle-wrappers-4yeuj4cb/working.flash"
OS_HOME_SHA256 = "aac93f5573a9ade9ca6a88fb0eee1b8be43879ef396eedce1967bff3959d82c1"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    parser.add_argument("--complete", type=Path, default=DEFAULT_COMPLETE,
                        help="independent cold-boot reference for exact Archive comparison")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    manifest = json.loads((args.package / "manifest.json").read_text(encoding="utf-8"))
    if manifest["transfer_order"] != ["EVSA", "EVSB", "EVSC", "EVSD", "EVCKPA"]:
        raise RuntimeError("unexpected resident wrapper order")
    output = Path(tempfile.mkdtemp(prefix="resident-reset-auto-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.source, flash)
    original = flash.read_bytes()
    old = [e for e in entries(original) if e.name == "GCFIXD" and e.status == 255]
    if (len(old) != 1 or old[0].length != 12288 or
            digest(original[16 + old[0].data:16 + old[0].header]) !=
            manifest["source_hook_data_sha256"] or
            digest(original[16 + old[0].header:16 + old[0].header + 44]) !=
            manifest["source_hook_header_sha256"]):
        raise RuntimeError("source lacks active resident GCFIXD")

    sent_state = None
    for item in manifest["records"]:
        name, wrapper = item["name"], Path(item["wrapper"])
        if digest(wrapper.read_bytes()) != item["wrapper_sha256"]:
            raise RuntimeError(f"{name} wrapper hash changed")
        sent_state = output / f"send-{name}.state"
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            str(wrapper), name, str(sent_state), "--native-file")
        current = flash.read_bytes()
        found = [e for e in entries(current) if e.name == name and e.status == 255]
        if (len(found) != 1 or found[0].length != item["archive_length"] or
                digest(current[16 + found[0].data:16 + found[0].data + found[0].length]) !=
                item["archive_data_sha256"] or
                digest(current[16 + found[0].header:16 + found[0].header + 44]) !=
                item["archive_header_sha256"] or
                current[16 + 0x380000:16 + 0x680000] !=
                original[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"{name} transfer differs")
        if name == "EVSD":
            (output / "pre-checkpoint.flash").write_bytes(current)
    staged = flash.read_bytes()
    if (len([e for e in entries(staged) if e.name == "EVCKPA" and e.status == 255]) != 1 or
            any(e.name == "GCFIXC" for e in entries(staged))):
        raise RuntimeError("transfer already executed resident upgrade")
    (output / "pre-reset.flash").write_bytes(staged)

    first = output / "first.state"
    report = run(output / "first.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent_state),
                 "--keys", "wait=300", "--max-cycles", "300000000",
                 "--save-state", str(first), "--screenshot", str(output / "first.png"))
    if ("resets: 0 " not in report or
            digest((output / "first.png").read_bytes()) != OS_HOME_SHA256 or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            staged[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("pre-reset Home already modified Archive")
    stages = (
        ("memory", "first", "wait=2500 2nd toggle wait=500", 850000000, 0),
        ("reset_menu", "memory", "7 wait=500", 300000000, 0),
        ("confirm", "reset_menu", "1 wait=500", 300000000, 0),
        ("cleared", "confirm", "2 wait=1000", 600000000, 1),
        ("home", "cleared", "enter wait=300", 300000000, 1),
    )
    for label, previous, keys, cycles, resets in stages:
        state, screen = output / f"{label}.state", output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state",
                     str(output / f"{previous}.state"), "--keys", keys,
                     "--max-cycles", str(cycles), "--save-state", str(state),
                     "--screenshot", str(screen))
        expected = HOME_SHA256 if label == "home" else SCREENS[label]
        if (f"resets: {resets} " not in report or digest(screen.read_bytes()) != expected):
            raise RuntimeError(f"Reset RAM stage {label} changed")
    final = flash.read_bytes()
    active = {e.name: e for e in entries(final) if e.status == 255}
    if ("GCFIXC" not in active or "GCFIXD" in active or
            final[16 + 0x380000:16 + 0x1000000] !=
            args.complete.read_bytes()[16 + 0x380000:16 + 0x1000000] or
            final[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("Reset RAM did not automatically finish resident install")
    ram = read_ram(cli, bundle, flash, output / "home.state",
                   {"marker": (0x2014065c, 4),
                    "checkpoint": (0x20140658, 4)})
    marker = int.from_bytes(ram["marker"], "little")
    checkpoint = int.from_bytes(ram["checkpoint"], "little")
    if (marker, checkpoint) != (0x55, 0x02002e0f):
        raise RuntimeError(f"resident callback marker changed: {marker:#x}, {checkpoint:#x}")
    result = {"trigger": "OS Reset RAM menu after archived wrappers/checkpoint",
              "GCFIXC_active": True, "GCFIXD_retired": True,
              "resident_callback_marker": f"0x{marker:02x}",
              "checkpoint_tag": f"0x{checkpoint:08x}",
              "home_ok": True, "signed_images_unchanged": True,
              "archive_identical_to_cold_boot_control": True,
              "scope": "disposable emulator fixture; no hardware test or direct DYRUN recovery",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
