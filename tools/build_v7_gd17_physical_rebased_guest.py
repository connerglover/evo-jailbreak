"""Rebase one saved GD17 guest user byte to its physical USB export value."""

from __future__ import annotations

import json
from pathlib import Path
import shutil

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from audit_v7_gd17_backup_match import BACKUPS, NAMES, compare, digest
from build_v7_gd17_dual_migration import SOURCE, SOURCE_SHA
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from run_v7_dynamic_guest_batch import usb_exports
from validate_archive_wrap import HOME_SHA256, run


SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)


def build(output: Path, *, verify_usb: bool = True) -> dict:
    if output.exists():
        raise RuntimeError("choose a new output folder")
    original = SOURCE.read_bytes()
    prior = compare(original)
    differences = prior["physical_payload_mismatches"]
    if differences != {"EzDcSave": [{"offset": 92, "guest": 1, "physical": 0}]}:
        raise RuntimeError(f"physical/guest payload divergence changed: {differences}")
    record = prior["records"]["EzDcSave"]
    header = int(record["guest_archive_header_vma"], 16)
    ez = [e for e in entries(original) if e.header == header]
    if len(ez) != 1 or ez[0].length != 500:
        raise RuntimeError("EzDcSave Archive layout changed")
    address = ez[0].data + 8 + 92
    revised = bytearray(original)
    if revised[16 + address] != 1:
        raise RuntimeError("pinned guest byte differs")
    revised[16 + address] = 0
    revised = bytes(revised)
    changed = [i - 16 for i, (a, b) in enumerate(zip(original, revised)) if a != b]
    if (changed != [address] or revised[SIGNED] != original[SIGNED] or
            len(entries(revised)) != 14 or
            revised[16 + ez[0].header:16 + ez[0].header + 44] !=
            original[16 + ez[0].header:16 + ez[0].header + 44]):
        raise RuntimeError("rebase changed another byte or Archive header")
    post = compare(revised, expected_sha=None)
    if post["physical_payload_mismatches"] or set(post["records"]) != set(NAMES):
        raise RuntimeError("rebased guest still differs from physical payloads")
    output.mkdir(parents=True)
    corrected = output / "physical-payload-guest.flash"
    corrected.write_bytes(revised)
    home_flash = output / "home-check.flash"
    shutil.copyfile(corrected, home_flash)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    screen = output / "home.png"
    state = output / "home.state"
    report = run(output / "home.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(home_flash), "--keys", "wait=300",
                 "--max-cycles", "700000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    if ("resets: 0 " not in report or digest(screen.read_bytes()) != HOME_SHA256 or
            home_flash.read_bytes()[PERSISTENT] != revised[PERSISTENT]):
        raise RuntimeError("corrected guest failed cold Home or changed persistent flash")
    apps = output / "apps.png"
    report = run(output / "apps.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(home_flash), "--load-state", str(state),
                 "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                 "--screenshot", str(apps))
    if ("resets: 0 " not in report or
            digest(apps.read_bytes()) != FIXED_APPS_LIST_SHA256 or
            home_flash.read_bytes()[PERSISTENT] != revised[PERSISTENT]):
        raise RuntimeError("corrected guest Apps list failed")
    exports_identical = False
    if verify_usb:
        usb_flash = output / "usb.flash"
        usb_flash.write_bytes(revised)
        observed = usb_exports(usb_flash, output / "usb-exports")
        for name in NAMES:
            rows = [item for key, item in observed.items() if key.startswith(name + ":")]
            if len(rows) != 1:
                raise RuntimeError(f"guest USB lacks one {name}")
            physical = sorted(BACKUPS.glob(f"baseline-{name}-*.bin"))[0].read_bytes()
            guest = (output / "usb-exports" / rows[0]["file"]).read_bytes()
            if guest != physical[:-2]:
                raise RuntimeError(f"rebased {name} USB export differs from physical CBOR")
        if usb_flash.read_bytes()[PERSISTENT] != revised[PERSISTENT]:
            raise RuntimeError("read-only USB exports changed persistent flash")
        exports_identical = True
    result = {"original_guest_sha256": SOURCE_SHA,
              "corrected_guest_sha256": digest(revised),
              "changed_vma": f"0x{address:08x}",
              "changed_byte": {"guest": 1, "physical": 0},
              "archive_headers_unchanged": True,
              "physical_payload_mismatches_after": post["physical_payload_mismatches"],
              "all_13_USB_CBOR_exports_match_physical": exports_identical,
              "Home_and_Apps_list": True,
              "scope": "disposable guest payload correction from saved physical exports; no COM4",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    (output / "physical-backup-audit.json").write_text(json.dumps(post, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--skip-usb", action="store_true")
    args = parser.parse_args()
    build(args.output, verify_usb=not args.skip_usb)
