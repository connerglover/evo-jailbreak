"""Prove a two-wrapper interruption resumes to the exact GCFIXC image."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import HOME_SHA256, run


SOURCE = ROOT / ".build/guest-resident-upgrade-ta8aqbsi/working.flash"
PACKAGE = ROOT / ".build/resident-bundle-usb-v3"
COMPLETE = ROOT / ".build/resident-bundle-wrappers-4yeuj4cb/working.flash"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    parser.add_argument("--complete", type=Path, default=COMPLETE)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    manifest = json.loads((args.package / "manifest.json").read_text(encoding="utf-8"))
    if manifest["transfer_order"] != ["EVSA", "EVSB", "EVSC", "EVSD", "EVCKPA"]:
        raise RuntimeError("wrapper transfer order changed")
    output = Path(tempfile.mkdtemp(prefix="resident-bundle-resume-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.source, flash)
    original = flash.read_bytes()
    for index, item in enumerate(manifest["records"]):
        name = item["name"]
        wrapper = Path(item["wrapper"])
        if digest(wrapper.read_bytes()) != item["wrapper_sha256"]:
            raise RuntimeError(f"{name} wrapper differs")
        run(output / f"send-{name}.txt", str(sender), str(bundle),
            str(flash), str(wrapper), name,
            str(output / f"send-{name}.state"), "--native-file")
        current = flash.read_bytes()
        found = [e for e in entries(current) if e.name == name and e.status == 255]
        if (len(found) != 1 or found[0].length != item["archive_length"] or
                digest(current[16 + found[0].data:16 + found[0].data + found[0].length]) !=
                item["archive_data_sha256"] or
                current[16 + 0x380000:16 + 0x680000] !=
                original[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"{name} interrupted transfer changed data")
        if index == 1:
            state = output / "interrupted.state"
            screen = output / "interrupted.png"
            report = run(output / "interrupted.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(flash), "--keys", "wait=300",
                         "--max-cycles", "700000000", "--save-state", str(state),
                         "--screenshot", str(screen))
            paused = entries(flash.read_bytes())
            if ("resets: 0 " not in report or
                    digest(screen.read_bytes()) != HOME_SHA256 or
                    len([e for e in paused if e.name == "GCFIXD" and e.status == 255]) != 1 or
                    any(e.name == "GCFIXC" for e in paused)):
                raise RuntimeError("two-module pause did not preserve GCFIXD")
    screen = output / "completed.png"
    report = run(output / "completed.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "3000000000", "--screenshot", str(screen))
    completed = flash.read_bytes()
    canonical = args.complete.read_bytes()
    if ("resets: 0 " not in report or
            digest(screen.read_bytes()) != HOME_SHA256 or
            completed[16 + 0x380000:16 + 0x1000000] !=
            canonical[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("resumed Archive or signed images differ")
    result = {"output": str(output), "interrupted_after": "EVSB",
              "archive_and_signed_sha256":
                  digest(completed[16 + 0x380000:16 + 0x1000000]),
              "archive_and_signed_identical_to_complete": True,
              "scope": "disposable emulator only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
