"""Exercise guarded checkpoint creation, interruption, and refusal in emulator.

All writes occur in disposable flash copies. No hardware transfer is made.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries, select
from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST, build
from install_checkpoint import record
from validate_archive_chain import SOURCES, host_chain
from validate_archive_wrap import KEYS, run


SOURCE = ROOT / ".build/gc-fix14-tcng4mv1/working.flash"
SOURCE_SHA256 = "fd55312e5554ec37573441ee4746d1626f8cfab3e0e263e059ad584bbb32f557"
PROTECTED = slice(16 + 0x380000, 16 + 0x1000000)
SCREENS = {
    "complete": "7d8ea41da226da5aa372cc2e74627bbf13b91caff9d4e838256f464e03d33d69",
    "retry": "94335455ace062255da0c8b3cb8ee716390052a92f372122e9385d75f50362d1",
    "data_stop": "99fcbbb2222f59b78a305eb9da63a268cba05ca98edd145dd170fb1234472955",
    "tail_stop": "8afb12da7fbe813a1514bc6acb88235b35ef388a5311fce44b25842d484840dc",
    "refused": "4c460820e71f60481df72b00b29a0da30c18bccffca38436fba1a01875210382",
}


def guest(output: Path, label: str, flash: Path, program: Path,
          bundle: Path, sender: Path, cli: Path) -> str:
    sent = output / f"{label}.state"
    before = flash.read_bytes()
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(program), "CKAPP", str(sent))
    if flash.read_bytes()[PROTECTED] != before[PROTECTED]:
        raise RuntimeError(f"{label}: RAM transfer changed protected flash")
    screen = output / f"{label}.png"
    report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    if "resets: 0 " not in report:
        raise RuntimeError(f"{label}: guest reset")
    return hashlib.sha256(screen.read_bytes()).hexdigest()


def check_only_checkpoint(before: bytes, after: bytes, free: int,
                          expected_data: bytes, expected_header: bytes,
                          tail: bool, magic: bool) -> None:
    if (after[16 + free - len(expected_data):16 + free] != expected_data or
            after[16 + free + 4:16 + free + 44] !=
            (expected_header[4:] if tail else b"\xff" * 40) or
            after[16 + free:16 + free + 4] !=
            (expected_header[:4] if magic else b"\xff" * 4) or
            after[PROTECTED.start:16 + free - len(expected_data)] !=
            before[PROTECTED.start:16 + free - len(expected_data)] or
            after[16 + free + 44:PROTECTED.stop] !=
            before[16 + free + 44:PROTECTED.stop]):
        raise RuntimeError("checkpoint writer changed unexpected Archive bytes")


def main() -> None:
    original = SOURCE.read_bytes()
    if (hashlib.sha256(original).hexdigest() != SOURCE_SHA256 or
            host_chain(original)[:2] != (16, 14) or
            select(original, FIXTURE_MANIFEST) is not None):
        raise RuntimeError("measured uncheckpointed GCFIXB fixture changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="self-provision-checkpoint-",
                                   dir=ROOT / ".build"))
    programs = {}
    for label, stop in (("full", None), ("data", "data"), ("tail", "tail")):
        program = output / f"CK{label.upper()}.py"
        build(program, stop_after=stop, require_gcfixb=True)
        programs[label] = program
    expected_data, expected_header = record("EVCKPA", FIXTURE_MANIFEST, 7, 23)
    free = host_chain(original)[2]
    cases = {}
    for label, first in (("direct", "full"), ("data_resume", "data"),
                         ("tail_resume", "tail")):
        flash = output / f"{label}.flash"
        shutil.copyfile(SOURCE, flash)
        first_screen = guest(output, f"{label}-first", flash, programs[first],
                             bundle, sender, cli)
        expected_screen = SCREENS[{"full": "complete", "data": "data_stop",
                                   "tail": "tail_stop"}[first]]
        if first_screen != expected_screen:
            raise RuntimeError(f"{label}: first result line changed")
        partial = flash.read_bytes()
        check_only_checkpoint(original, partial, free, expected_data,
                              expected_header, first != "data", first == "full")
        if first != "full":
            if host_chain(partial) != host_chain(original):
                raise RuntimeError(f"{label}: partial checkpoint became active")
            resume_screen = guest(output, f"{label}-resume", flash,
                                  programs["full"], bundle, sender, cli)
            if resume_screen != SCREENS["complete"]:
                raise RuntimeError(f"{label}: resume result line changed")
        complete = flash.read_bytes()
        check_only_checkpoint(original, complete, free, expected_data,
                              expected_header, True, True)
        chosen = select(complete, FIXTURE_MANIFEST)
        if (host_chain(complete) != (17, 15, free - 168) or
                chosen is None or (chosen.next_stage, chosen.sequence) != (7, 23)):
            raise RuntimeError(f"{label}: resumed checkpoint not selected")
        retry_screen = guest(output, f"{label}-retry", flash, programs["full"],
                             bundle, sender, cli)
        if (retry_screen != SCREENS["retry"] or
                flash.read_bytes()[PROTECTED] != complete[PROTECTED]):
            raise RuntimeError(f"{label}: checkpoint retry changed flash")
        cases[label] = {"first_screen_sha256": first_screen,
                        "retry_screen_sha256": retry_screen,
                        "complete": True, "retry_flash_unchanged": True}
    refusals = {}
    for label, source in (("no_old_hook", SOURCES[0][1]),
                          ("occupied_new_target", SOURCE),
                          ("bad_app_header", SOURCE)):
        flash = output / f"{label}.flash"
        image = bytearray(source.read_bytes())
        if label == "occupied_new_target":
            image[16 + free - 168 - 6144] = 0
        if label == "bad_app_header":
            app = next(e for e in entries(image) if e.name == "EVCAPP" and
                       e.status == 255)
            image[16 + app.header + 8] = 1
        flash.write_bytes(image)
        screen = guest(output, label, flash, programs["full"],
                       bundle, sender, cli)
        if (screen != SCREENS["refused"] or
                flash.read_bytes()[PROTECTED] != image[PROTECTED]):
            raise RuntimeError(f"{label}: refused checkpoint wrote flash")
        refusals[label] = {"screen_sha256": screen,
                           "archive_and_signed_images_unchanged": True}
    result = {"cases": cases, "refusals": refusals,
              "scope": "disposable emulator guarded checkpoint writer",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
