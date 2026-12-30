"""Pin the stock OS-managed temporary slot used by Python store_list."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_saved_registers import read_saved
from validate_archive_wrap import KEYS, run


STOCK = ROOT / ".build/ram-list-layout-xuzc_6o0"
FLASH_SHA256 = "4dd99fc15339b510987b0bf95456a7f296d659f9e5af01cc95cf77fd0dcd97e6"


def stopped(report: str, address: str) -> None:
    if f"stop: breakpoint pc={address}" not in report or "resets: 0 " not in report:
        raise RuntimeError(f"stock trace did not reach {address} without reset")


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    if hashlib.sha256((STOCK / "working.flash").read_bytes()).hexdigest() != FLASH_SHA256:
        raise RuntimeError("stock fixture changed")
    output = Path(tempfile.mkdtemp(prefix="stock-ram-allocator-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(STOCK / "working.flash", flash)
    before = flash.read_bytes()[16 + 0x380000:16 + 0x1000000]
    entry = output / "allocation-entry.state"
    report = run(output / "allocation-entry.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(STOCK / "program.state"),
                 "--keys", KEYS, "--break", "0x0045440a", "--max-cycles",
                 "800000000", "--save-state", str(entry))
    stopped(report, "0x0045440a")
    entered = read_saved(cli, bundle, flash, entry)["registers"]
    if entered["r0"] != "0x00000001" or entered["r1"] != "0x00000004":
        raise RuntimeError("stock temporary allocation arguments changed")
    returned = output / "allocation-return.state"
    report = run(output / "allocation-return.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(entry),
                 "--break", "0x0045440e", "--max-cycles", "800000000",
                 "--save-state", str(returned))
    stopped(report, "0x0045440e")
    allocated = read_saved(cli, bundle, flash, returned)["registers"]["r0"]
    initialized = output / "initializer.state"
    report = run(output / "initializer.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(returned),
                 "--break", "0x003c2fc0", "--max-cycles", "800000000",
                 "--save-state", str(initialized))
    stopped(report, "0x003c2fc0")
    initializer = read_saved(cli, bundle, flash, initialized)["registers"]
    if initializer["r0"] != allocated:
        raise RuntimeError("stock initializer did not receive allocated slot")
    assignment = output / "assignment.state"
    report = run(output / "assignment.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(initialized),
                 "--break", "0x0044ba50", "--max-cycles", "800000000",
                 "--save-state", str(assignment))
    stopped(report, "0x0044ba50")
    source_slot = read_saved(cli, bundle, flash, assignment)["registers"]["r1"]
    result = {"allocation_call": "0x00451020", "allocation_kind": entered["r0"],
              "initial_allocation_bytes": entered["r1"],
              "managed_slot_returned": allocated,
              "initializer_call": "0x003c2fc0",
              "initializer_source": initializer["r1"],
              "initializer_elements": initializer["r2"],
              "initializer_tokens": initializer["r3"],
              "slot_passed_to_name_assignment": source_slot,
              "same_os_owned_slot": allocated == source_slot == "0x2017d110",
              "archive_and_signed_images_unchanged":
                  flash.read_bytes()[16 + 0x380000:16 + 0x1000000] == before,
              "scope": "disposable stock OS 7.1.0.4421 emulator; no hardware",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if not result["same_os_owned_slot"] or not result[
            "archive_and_signed_images_unchanged"]:
        raise RuntimeError("stock temporary object source was not established")


if __name__ == "__main__":
    main()
