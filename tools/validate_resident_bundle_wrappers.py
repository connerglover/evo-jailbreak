"""Guest-transfer the exact five archived USB wrappers on disposable flash."""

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


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    manifest = json.loads((args.package / "manifest.json").read_text(encoding="utf-8"))
    if manifest["transfer_order"] != ["EVSA", "EVSB", "EVSC", "EVSD", "EVCKPA"]:
        raise RuntimeError("wrapper order changed")
    output = Path(tempfile.mkdtemp(prefix="resident-bundle-wrappers-",
                                   dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.source, flash)
    original = flash.read_bytes()
    if len([e for e in entries(original) if e.name == "GCFIXD" and e.status == 255]) != 1:
        raise RuntimeError("source lacks active GCFIXD")
    transferred = []
    for item in manifest["records"]:
        name = item["name"]
        wrapper = Path(item["wrapper"])
        if sha256(wrapper.read_bytes()) != item["wrapper_sha256"]:
            raise RuntimeError(f"{name} wrapper hash changed")
        report = run(output / f"send-{name}.txt", str(sender), str(bundle),
                     str(flash), str(wrapper), name,
                     str(output / f"send-{name}.state"), "--native-file")
        current = flash.read_bytes()
        found = [e for e in entries(current)
                 if e.name == name and e.type_id == 17 and e.status == 255]
        if len(found) != 1 or found[0].length != item["archive_length"]:
            raise RuntimeError(f"{name} guest Archive record missing")
        entry = found[0]
        data = current[16 + entry.data:16 + entry.data + entry.length]
        header = current[16 + entry.header:16 + entry.header + 44]
        if (sha256(data) != item["archive_data_sha256"] or
                sha256(header) != item["archive_header_sha256"] or
                current[16 + 0x380000:16 + 0x680000] !=
                original[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"{name} guest record or signed image differs")
        transferred.append({"name": name, "record_length": entry.length,
                            "usb_report": report.strip().splitlines()[-1]})
    state = output / "cold.state"
    screen = output / "cold.png"
    report = run(output / "cold.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "3000000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    final = flash.read_bytes()
    if ("resets: 0 " not in report or
            sha256(screen.read_bytes()) != HOME_SHA256 or
            len([e for e in entries(final)
                 if e.name == "GCFIXC" and e.status == 255]) != 1 or
            len([e for e in entries(final)
                 if e.name == "GCFIXD" and e.status == 255]) != 0 or
            final[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("wrapper transfer did not commit GCFIXC on cold Home")
    result = {"output": str(output), "transferred": transferred,
              "active_GCFIXC": True, "home_ok": True,
              "signed_images_unchanged": True,
              "scope": "disposable emulator with native-file wrapper transport"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
