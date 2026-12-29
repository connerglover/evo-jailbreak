"""Cold-boot host-patched GCFIXC commits stopped at tail or magic."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import HOME_SHA256, run

CASES = {
    "tail": ROOT / ".build/all-stage-partial-yhyuczrz/working.flash",
    "magic": ROOT / ".build/all-stage-partial-9df0yyuh/working.flash",
}
COMPLETE = ROOT / ".build/all-stage-partial-v6x1lrmu"
STRICT_CASES = {
    "tail": ROOT / ".build/all-stage-after_gc-45i4fy7q/working.flash",
    "magic": ROOT / ".build/all-stage-after_gc-mq4awvzb/working.flash",
}
STRICT_COMPLETE = ROOT / ".build/all-stage-after_gc-tfflmqek"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy", action="store_true",
                        help="reproduce the unsafe older two-hook control")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-gc-commit-resume-", dir=ROOT / ".build"))
    complete = COMPLETE if args.legacy else STRICT_COMPLETE
    cases = CASES if args.legacy else STRICT_CASES
    runner = (complete / "runner/payload.bin").read_bytes()
    expected = (complete / "working.flash").read_bytes()
    result = {}
    for label, source in cases.items():
        before = bytearray(source.read_bytes())
        hook = next(e for e in entries(before) if e.name == "GCFIXB" and e.status == 255)
        if hook.length != 12288 or len(runner) > 4096:
            raise RuntimeError("stopped fixture has no resident boot record")
        slot = 16 + hook.data + 8192
        before[slot:slot + 4096] = b"\xff" * 4096
        before[slot:slot + len(runner)] = runner
        flash = output / f"{label}.flash"
        flash.write_bytes(before)
        screen = output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--keys", "wait=300",
                     "--max-cycles", "3000000000", "--screenshot", str(screen))
        after = flash.read_bytes()
        old = [e for e in entries(after) if e.name == "GCFIXB"]
        new = [e for e in entries(after) if e.name == "GCFIXC"]
        archive_match = (after[16 + 0x680000:16 + 0x1000000] ==
                         expected[16 + 0x680000:16 + 0x1000000])
        if ("resets: 0 " not in report or
                hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256 or
                len(old) != 1 or old[0].status != 0 or
                len(new) != 1 or new[0].status != 255 or not archive_match):
            raise RuntimeError(json.dumps({"case": label, "output": str(output),
                                           "old": [(e.name, e.status) for e in old],
                                           "new": [(e.name, e.status) for e in new],
                                           "archive_match": archive_match,
                                           "report_tail": report[-800:]}, indent=2))
        result[label] = {"archive_matches_normal_commit": True,
                         "old_status": 0, "new_active": 1,
                         "home_screen_match": True, "resets": 0}
    summary = {"output": str(output), "cases": result,
               "scope": "host-patched disposable emulator only"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
