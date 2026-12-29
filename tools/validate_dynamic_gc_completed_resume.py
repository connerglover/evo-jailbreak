"""Guest-test rerunning the archived controller after GCFIXC is installed."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from archive_checkpoint_scan import entries, select
from probe_dynamic_gc_bootstrap import resumable_launcher_source
from probe_launcher_capacity import read_ram
from validate_archive_wrap import KEYS, run
from validate_layout_app_installer import RAM_CLEARED_SHA256


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_flash", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-completed-retry-",
                                   dir=ROOT / ".build"))
    source = args.source_flash.resolve()
    flash = output / "working.flash"
    shutil.copyfile(source, flash)
    before = flash.read_bytes()
    chosen = select(before, FIXTURE_MANIFEST)
    installed = [item for item in entries(before)
                 if item.status == 255 and item.length == 6144 and
                 before[16 + item.data + 20:16 + item.data + 28] ==
                 b"GCFIXC\0\0"]
    if (chosen is None or (chosen.next_stage, chosen.sequence) != (7, 23) or
            len(installed) != 1):
        raise RuntimeError("source lacks GCFIXC and its checkpoint")
    launcher = output / "DYRETRY.py"
    launcher.write_text(resumable_launcher_source(), encoding="ascii")
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(launcher), "DYRETRY", str(sent))
    if before[16 + 0x380000:16 + 0x1000000] != \
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("RAM launcher transfer changed signed images or Archive")
    state = output / "cleared.state"
    screen = output / "cleared.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "1600000000",
                 "--save-state", str(state), "--screenshot", str(screen))
    after = flash.read_bytes()
    if ("resets: 1 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() !=
            RAM_CLEARED_SHA256 or
            before[16 + 0x380000:16 + 0x1000000] !=
            after[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("completed install retry changed flash or did not reset")
    ram = read_ram(cli, bundle, flash, state,
                   {"checkpoint": (0x20140658, 4)})
    tag = int.from_bytes(ram["checkpoint"], "little")
    if tag != 0x02002E0F:
        raise RuntimeError(f"checkpoint selector returned {tag:#x}")
    summary = {"completed_retry_archive_unchanged": True,
               "signed_images_unchanged": True,
               "reset_request_succeeded": True,
               "checkpoint_tag_after_reset": f"0x{tag:08x}",
               "scope": "disposable emulator only; no hardware installer",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
