"""Host-only compatibility check for a 4 KiB to 12 KiB GCFIXB migration.

This constructs a disposable emulator image. It does not make a calculator
installer or write to a connected device.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_grouped_stage_bundle import build as build_bundle
from build_segmented_app_installer import fnv1a
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from validate_archive_wrap import HOME_SHA256, run
from validate_guest_grouped_bundle import build_runner


SOURCE = ROOT / ".build/gc-home-fix15-small-test-d5z6a91f/working.flash"
DONOR = ROOT / ".build/two-stage-gc-restart-ezbusdwh/compacted.flash"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-upgrade-compat-",
                                   dir=ROOT / ".build"))
    before = SOURCE.read_bytes()
    donor = DONOR.read_bytes()
    old = [e for e in entries(before) if e.name == "GCFIXB" and e.status == 255]
    replacement = [e for e in entries(donor)
                   if e.name == "GCFIXB" and e.status == 255]
    if len(old) != 1 or old[0].length != 4096 or len(replacement) != 1 or \
            replacement[0].length != 12288:
        raise RuntimeError("incompatible source or donor GCFIXB")
    free = entries(before)[-1].data - 44
    if old[0].data - 44 != free:
        raise RuntimeError("source hook is not adjacent to free Archive")
    start = free - replacement[0].length
    if before[16 + start:16 + free + 44] != b"\xff" * (12288 + 44):
        raise RuntimeError("replacement span is occupied")
    donor_record = bytearray(donor[16 + replacement[0].data:
                                   16 + replacement[0].header + 44])
    if len(donor_record) != 12288 + 44:
        raise RuntimeError("truncated donor")
    retired_old = bytearray(before[16 + old[0].data:16 + old[0].header + 44])
    retired_old[4096 + 4] = 0
    retired_fnv = fnv1a(retired_old)
    bundle_manifest = build_bundle(donor, output / "bundle",
                                   retired_4k_fnv=retired_fnv)
    grouped_data = (output / "bundle/GCFIXC.data.bin").read_bytes()
    grouped_header = (output / "bundle/GCFIXC.header.bin").read_bytes()
    runner = build_runner(output, bundle_manifest, grouped_data, grouped_header,
                          retired_4k_fnv=retired_fnv)
    donor_record[8192:12288] = b"\xff" * 4096
    donor_record[8192:8192 + len(runner)] = runner
    candidate = bytearray(before)
    candidate[16 + start:16 + free + 44] = donor_record
    candidate[16 + old[0].header + 4] = 0
    expected = entries(candidate)
    active = [e for e in expected if e.name == "GCFIXB" and e.status == 255]
    if len(expected) != len(entries(before)) + 1 or len(active) != 1 or \
            active[0].length != 12288 or active[0].header != free:
        raise RuntimeError("host fixture has wrong Archive chain")
    flash = output / "working.flash"
    flash.write_bytes(candidate)
    home_state = output / "home.state"
    home_screen = output / "home.png"
    home_report = run(output / "home.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--keys", "wait=300",
                      "--max-cycles", "700000000", "--save-state", str(home_state),
                      "--screenshot", str(home_screen))
    home_ok = ("resets: 0 " in home_report and
               digest(home_screen) == HOME_SHA256 and
               flash.read_bytes()[16 + 0x380000:16 + 0x1000000] ==
               candidate[16 + 0x380000:16 + 0x1000000])
    apps_screen = output / "apps.png"
    apps_report = run(output / "apps.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(home_state),
                      "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                      "--screenshot", str(apps_screen))
    apps_ok = ("resets: 0 " in apps_report and
               digest(apps_screen) == FIXED_APPS_LIST_SHA256)
    result = {"output": str(output), "source_gcfixb_bytes": old[0].length,
              "candidate_gcfixb_bytes": active[0].length,
              "resident_runner_bytes": len(runner),
              "home_ok": home_ok, "apps_list_ok": apps_ok,
              "signed_images_unchanged":
                  flash.read_bytes()[16 + 0x380000:16 + 0x680000] ==
                  before[16 + 0x380000:16 + 0x680000],
              "scope": "host-built disposable emulator compatibility check"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))
    if not home_ok or not apps_ok or not result["signed_images_unchanged"]:
        raise RuntimeError("resident replacement is not compatible with this layout")


if __name__ == "__main__":
    main()
