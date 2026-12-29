"""Check recovery after an emulator-only deferred Reset RAM request.

Input is the evidence directory from probe_deferred_ram_reset.py run with a
host-created GCFIXC checkpoint fixture and --exploratory. Never run its
generated TRESET.py on a physical calculator.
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
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_app_installer import EVO_COLOR_SHA256
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256


EXPECTED_TAG = 0x02002E0F  # checkpoint stage 7, sequence 23


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    args = parser.parse_args()
    trial = args.trial.resolve()
    prior = json.loads((trial / "summary.json").read_text(encoding="utf-8"))
    if (prior["control"] or not prior["exploratory"] or
            prior["python_program_present_after_run"] or
            not prior["archive_unchanged"] or
            not prior["signed_images_unchanged"] or
            "resets: 1 " not in "\n".join(prior["emulator_report"])):
        raise RuntimeError("input is not a completed deferred reset trial")

    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="deferred-checkpoint-recovery-",
                                    dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(trial / "working.flash", flash)
    before = flash.read_bytes()
    home_state = output / "home.state"
    home_screen = output / "home.png"
    report = run(output / "home.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state",
                 str(trial / "run.state"), "--keys", "enter wait=300",
                 "--max-cycles", "300000000", "--save-state", str(home_state),
                 "--screenshot", str(home_screen))
    if ("resets: 1 " not in report or
            hashlib.sha256(home_screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("deferred reset did not return to Home")

    ram = read_ram(cli, bundle, flash, home_state, {
        "checkpoint": (0x20140658, 4),
        "evo_launcher": (0x200A75C0, 4),
        "smartpad_launcher": (0x200A75E0, 4),
    })
    values = {key: struct.unpack("<I", value)[0] for key, value in ram.items()}
    if values != {"checkpoint": EXPECTED_TAG,
                   "evo_launcher": 0x20140600,
                   "smartpad_launcher": 0x20150040}:
        raise RuntimeError(f"boot recovery values changed: {values}")

    for label, keys, expected in (
        ("evocolor", "down down down down enter wait=300", EVO_COLOR_SHA256),
        ("smartpad", "down down down right right enter wait=300",
         SMARTPAD_OPEN_SHA256),
    ):
        branch = output / f"{label}.flash"
        shutil.copyfile(flash, branch)
        app_report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(branch), "--load-state",
                         str(home_state), "--keys", keys, "--max-cycles",
                         "400000000", "--screenshot",
                         str(output / f"{label}.png"))
        if "resets: 1 " not in app_report:
            raise RuntimeError(f"{label}: unexpected additional guest reset")
        if hashlib.sha256((output / f"{label}.png").read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"{label} changed after deferred reset")
        if branch.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
                before[16 + 0x380000:16 + 0x1000000]:
            raise RuntimeError(f"{label} changed signed images or Archive")
    apps_flash = output / "apps.flash"
    shutil.copyfile(flash, apps_flash)
    apps_screen = output / "apps.png"
    apps_report = run(output / "apps.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(apps_flash), "--load-state",
                      str(home_state), "--keys", APPS_KEYS, "--max-cycles",
                      "2200000000", "--screenshot", str(apps_screen))
    if ("resets: 1 " not in apps_report or
            hashlib.sha256(apps_screen.read_bytes()).hexdigest() !=
            FIXED_APPS_LIST_SHA256 or
            apps_flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("Apps list failed or changed flash after deferred reset")
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("recovery changed signed images or Archive")

    result = {
        "checkpoint_tag_after_deferred_reset": f"0x{values['checkpoint']:08x}",
        "system_resets_during_request": 1,
        "returned_home_opened_both_apps_and_apps_list": True,
        "archive_and_signed_images_unchanged": True,
        "scope": "disposable emulator GCFIXC fixture only; no hardware reset API",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
