"""Relaunch a completed self-provisioning installer in disposable emulator RAM.

The archived controller should report completion without writing flash or
requesting another Reset RAM. No calculator is accessed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries, select
from audit_launcher_registry import ROOT, audit
from dynamic_gc_package_manifest import STAGE_NAMES, verify_index
from validate_archive_chain import host_chain
from validate_archive_wrap import KEYS, run


EXPECTED_SCREEN_SHA256 = "a5420682bec471ce8981f754433e6c2c4d4f778c255f83671f6efcc59d8f1419"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path)
    parser.add_argument("launcher", type=Path)
    args = parser.parse_args()
    source = args.installed_flash.read_bytes()
    index_file = args.installed_flash.parent / "package-manifest.json"
    index = verify_index(index_file, source,
                         {name: args.installed_flash.parent / f"{name}.py"
                          for name in STAGE_NAMES}, allow_retired=True)
    selected = select(source, bytes.fromhex(index["manifest_sha256"]))
    active = {(item.name, item.length): item.status for item in entries(source)}
    if (host_chain(source)[:2] != (46, 43) or selected is None or
            (selected.next_stage, selected.sequence) != (7, 23) or
            active.get(("GCFIXB", 4096)) != 0 or
            active.get(("GCFIXC", 6144)) != 255):
        raise RuntimeError("source is not the completed self-provisioning fixture")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-relaunch-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash, flash)
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(args.launcher), "DYAGAIN", str(sent))
    protected = slice(16 + 0x380000, 16 + 0x1000000)
    if flash.read_bytes()[protected] != source[protected]:
        raise RuntimeError("RAM launcher transfer changed Archive or signed images")
    screen = output / "screen.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "1600000000",
                 "--screenshot", str(screen))
    screen_hash = hashlib.sha256(screen.read_bytes()).hexdigest()
    if ("resets: 0 " not in report or
            flash.read_bytes()[protected] != source[protected] or
            screen_hash != EXPECTED_SCREEN_SHA256):
        raise RuntimeError("completed launcher reset, changed protected flash, or showed an unexpected result")
    result = {"relaunch_resets": 0,
              "archive_and_signed_images_unchanged": True,
              "screenshot_sha256": screen_hash,
              "scope": "disposable emulator completed-install relaunch",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
