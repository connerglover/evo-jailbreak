"""Transfer an SDK .8py2 carrier through guest USB and open it in the runner."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from evo_sdk import build, init, package
from probe_evop_runner import boot, launch
from validate_archive_wrap import run


SOURCE = ROOT / ".build/guest-resident-bundle-vrekj17a/working.flash"


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-package-", dir=ROOT / ".build"))
    project = output / "SDKPKG"
    init(project, "SDKPKG")
    build(project, linked=True)
    packaged = package(project)
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    original = flash.read_bytes()
    wrapper = Path(packaged["file"])
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(wrapper), "SDKPKG", str(output / "sent.state"), "--native-file")
    transferred = flash.read_bytes()
    found = [e for e in entries(transferred)
             if e.name == "SDKPKG" and e.status == 255 and e.type_id == 17]
    if (len(found) != 1 or
            transferred[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest transfer did not archive the carrier safely")
    home = boot(output, "home", cli, bundle, flash)
    screen = launch(output, "program", cli, bundle, flash, home,
                    "down down down down enter wait=300")
    if screen.getpixel((100, 100)) != (0, 255, 255):
        raise RuntimeError("guest packaged program did not open")
    result = {"wrapper_sha256": hashlib.sha256(wrapper.read_bytes()).hexdigest(),
              "archive_record_found": True, "program_opened": True,
              "signed_images_unchanged": True,
              "scope": "disposable emulator only", "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
