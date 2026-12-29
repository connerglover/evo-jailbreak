"""Resume a staged GCFIXC install after guest OS Reset RAM."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import select
from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from probe_dynamic_gc_bootstrap import resumable_launcher_source
from probe_launcher_capacity import read_ram
from validate_archive_wrap import KEYS, run
from validate_layout_app_installer import RAM_CLEARED_SHA256


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paused_flash", type=Path)
    parser.add_argument("completed_flash", type=Path,
                        help="independent uninterrupted control to compare")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-post-reset-",
                                   dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.paused_flash.resolve(), flash)
    before = flash.read_bytes()
    control = args.completed_flash.resolve().read_bytes()
    if (len(before) != len(control) or
            select(before, FIXTURE_MANIFEST) is None):
        raise RuntimeError("input lacks matching checkpoint or flash size")
    launcher = output / "DYRESUME.py"
    launcher.write_text(resumable_launcher_source(), encoding="ascii")
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(launcher), "DYRESUME", str(sent))
    if before[16 + 0x380000:16 + 0x1000000] != \
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("RAM launcher transfer changed flash")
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
            after[16 + 0x380000:16 + 0x1000000] !=
            control[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("post-reset resume differs from uninterrupted install")
    ram = read_ram(cli, bundle, flash, state,
                   {"checkpoint": (0x20140658, 4)})
    tag = int.from_bytes(ram["checkpoint"], "little")
    if tag != 0x02002E0F:
        raise RuntimeError(f"checkpoint selector returned {tag:#x}")
    summary = {"post_reset_resume_matches_uninterrupted_archive": True,
               "signed_images_match": True,
               "checkpoint_tag_after_final_reset": f"0x{tag:08x}",
               "scope": "disposable emulator only; manual relaunch after reset",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
