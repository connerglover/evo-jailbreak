"""Package the emulator-validated FlowEVO IRQ 13 mask variant for a later trial."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / "deliver/FLOWIRQ")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    out = args.output.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    verified = json.loads((run / "irq13-mask-validation/summary.json").read_text())
    image = (run / "attempt-0.bin").read_bytes()
    image_hash = digest(image)
    if (not startup.get("irq13_mask_trial") or
            not all(startup.get(key) for key in ("owned_work_trial", "xip_scan_trial",
                                                    "xip_reloc_trial", "direct_poll", "on_trial")) or
            startup["heap_bytes"] != 200000 or
            verified["masked_image_sha256"] != image_hash or
            verified["nvic_iser0_home"] != verified["nvic_iser0_after_quit"] or
            not verified["on_interrupt_and_giac_cancel_still_work"] or
            not verified["named_archive_and_os_ram_restored_on_quit"] or
            verified["guest_reset_count"]):
        raise RuntimeError("requires the verified 200 KB IRQ 13 mask guest image")
    archive = int(startup["archive_address"], 16)
    candidates = []
    for carrier in sorted(run.glob("attempt-0-pad-*.8mp2")):
        flash = carrier.with_suffix(".flash")
        contents = carrier.read_bytes()
        if (flash.is_file() and contents.count(image) == 1 and
                flash.read_bytes()[16 + archive:16 + archive + len(image)] == image):
            candidates.append((carrier, contents))
    if len(candidates) != 1:
        raise RuntimeError("cannot identify one aligned guest USB carrier")
    source_carrier, contents = candidates[0]
    source_program = run / "XIPSCAN.py"
    scanner = (run / "payload.bin").read_bytes()
    if len(scanner) > 4096:
        raise RuntimeError("guest-side XIP scanner exceeds 4 KiB")
    out.mkdir(parents=True, exist_ok=True)
    module = out / "GIACTXT.8mp2"
    installer = out / "FLOWIRQ.py"
    shutil.copyfile(source_carrier, module)
    shutil.copyfile(source_program, installer)
    manifest = {
        "firmware_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "purpose": "isolate firmware keypad IRQ 13 while direct-poll FlowEVO runs",
        "irq13_mask_trial": True,
        "carrier": "deliver/FLOWIRQ/GIACTXT.8mp2",
        "carrier_sha256": digest(contents),
        "image_bytes": len(image),
        "image_offset_in_module": contents.find(image),
        "image_sha256": image_hash,
        "installer": installer.name,
        "installer_sha256": digest(installer.read_bytes()),
        "scanner_bytes": len(scanner),
        "scanner_sha256": digest(scanner),
        "expected_install": "NATIVE 42",
        "linked_address": startup["linked_address"],
        "archive_address_in_source_run": startup["archive_address"],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
