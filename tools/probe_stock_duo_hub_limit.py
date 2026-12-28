"""Show why a staged SmartPad/EasyData hub is not yet a working duo.

Consumes an experimental duo manifest and completed segmented validation.
Runs only on disposable emulator flash; no calculator is accessed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from trace_boot_validation import read_registers
from validate_archive_wrap import run
from validate_multi_app_installer import HUB_SHA256, screen_run
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256


def stop_at_callback(output: Path, label: str, cli: Path, bundle: Path,
                     flash: Path, state: Path, callback: int, keys: str) -> bytes:
    trial_flash = output / f"{label}.flash"
    trial_state = output / f"{label}.state"
    shutil.copyfile(flash, trial_flash)
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(trial_flash), "--load-state", str(state),
                 "--keys", keys, "--break", f"{callback & ~1:08x}",
                 "--max-cycles", "500000000", "--save-state", str(trial_state))
    if f"stop: breakpoint pc=0x{callback & ~1:08x}" not in report:
        raise RuntimeError(f"{label} callback not reached")
    registers = read_registers(cli, bundle, trial_flash, trial_state, (0,))
    return read_ram(cli, bundle, trial_flash, trial_state,
                    {"event": (registers[0], 4)})["event"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("segmented_evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path, default=ROOT /
                        "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent /
                        "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    children = manifest["child_images"]
    if (manifest["app_source"] != "relocated_stock_smartpad_easydata_hub" or
            [item["source_stock_app"] for item in children] !=
            ["SmartPad", "EasyData"] or
            any(item["signature_tlv_present"] for item in children)):
        parser.error("expected unsigned relocated SmartPad and EasyData children")
    staged = args.segmented_evidence_dir.resolve()
    stage_report = json.loads((staged / "summary.json").read_text(encoding="utf-8"))
    if (stage_report["app_source"] != manifest["app_source"] or
            stage_report["image_sha256"] != manifest["image_sha256"] or
            not stage_report["cold_boot_and_reset_ram_opened_app"] or
            not stage_report["signed_images_preserved"]):
        parser.error("segmented validation does not match the duo manifest")
    installed = staged / "working.flash"
    flash_bytes = installed.read_bytes()
    for image in [manifest["image"], *children]:
        start = int(image["image_vma"], 16)
        expected = image.get("image_sha256", manifest["image_sha256"])
        actual = hashlib.sha256(flash_bytes[16 + start:16 + start +
                                            image["image_bytes"]]).hexdigest()
        if actual != expected:
            raise RuntimeError("staged image differs from the manifest")
    cli = target / "evo-cli.exe"
    if not cli.is_file():
        parser.error("emulator CLI is missing")
    output = Path(tempfile.mkdtemp(prefix="stock-duo-hub-limit-", dir=ROOT / ".build"))
    reset_home = staged / "reset-home.state"
    screen_run(output, "smartpad", cli, bundle, installed, reset_home,
               "down down down down enter wait=300 up wait=500",
               SMARTPAD_OPEN_SHA256, max_cycles=500000000, expected_resets=1)
    screen_run(output, "easydata", cli, bundle, installed, reset_home,
               "down down down down enter wait=300 down wait=500",
               HUB_SHA256, max_cycles=500000000, expected_resets=1)
    initial = stop_at_callback(output, "hub-entry", cli, bundle, installed,
                               reset_home, int(manifest["image"]["callback_vma"], 16),
                               "down down down down enter wait=300")
    after = stop_at_callback(output, "easydata-entry", cli, bundle, installed,
                             reset_home, int(children[1]["callback_vma"], 16),
                             "down down down down enter wait=300 down wait=500")
    if initial != bytes.fromhex("02000a20") or after != bytes.fromhex("02010000"):
        raise RuntimeError("saved launch event overwrite did not reproduce")
    result = {"initial_hub_event_prefix": initial.hex(),
              "event_prefix_passed_to_easydata": after.hex(),
              "relocated_easydata_callback_reached": True,
              "relocated_easydata_screen": "hub screen unchanged",
              "relocated_smartpad_opened_after_reset_ram": True,
              "signed_images_and_preexisting_programs_preserved_by_staged_validator": True,
              "evidence_dir": str(output),
              "scope": "disposable emulator only; this hub does not launch EasyData UI"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
