"""Run the linked freestanding memory runtime in an installed guest EVOP App."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from probe_evop_runner import boot, launch
from validate_archive_wrap import HOME_SHA256, run


SOURCE_FLASH = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-runtime-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE_FLASH, flash)
    before = flash.read_bytes()
    carrier = output / "MEMTEST.py"
    built = build(ROOT / "sdk/examples/runtime_memory.c",
                  output / "MEMTEST.evop", carrier, linked=True)
    run(output / "transfer.txt", str(sender), str(bundle), str(flash),
        str(carrier), "MEMTEST", str(output / "transfer.state"), "--archive")
    home = boot(output, "cold-home", cli, bundle, flash)
    opened = launch(output, "open", cli, bundle, flash, home,
                    "down down down down enter wait=300")
    if opened.getpixel((100, 100)) != (0, 255, 0):
        raise RuntimeError("freestanding memory runtime failed in guest App")
    launch(output, "exit", cli, bundle, flash, output / "open.state",
           "yequ wait=300")
    if hashlib.sha256((output / "exit.png").read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("runtime example did not return to Home")
    after = flash.read_bytes()
    if after[16 + 0x380000:16 + 0x680000] != before[16 + 0x380000:16 + 0x680000]:
        raise RuntimeError("runtime example changed signed images")
    summary = {"built": built, "guest_runtime_screen": "green",
               "exit_home": True, "signed_images_unchanged": True,
               "scope": "disposable emulator guest runner; no calculator validation",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
