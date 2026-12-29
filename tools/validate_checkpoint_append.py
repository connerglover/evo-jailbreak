"""Emulator-only checkpoint append and retry on disposable flash copies."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST, build
from install_checkpoint import record
from validate_archive_chain import SOURCES, host_chain
from validate_archive_wrap import KEYS, run


SCREEN_HASHES = {
    "first": "7d8ea41da226da5aa372cc2e74627bbf13b91caff9d4e838256f464e03d33d69",
    "retry": "94335455ace062255da0c8b3cb8ee716390052a92f372122e9385d75f50362d1",
    "stop_data": "99fcbbb2222f59b78a305eb9da63a268cba05ca98edd145dd170fb1234472955",
    "stop_tail": "8afb12da7fbe813a1514bc6acb88235b35ef388a5311fce44b25842d484840dc",
    "conflict": "4c460820e71f60481df72b00b29a0da30c18bccffca38436fba1a01875210382",
}


def guest_run(output: Path, label: str, bundle: Path, cli: Path,
              sender: Path, flash: Path, program: Path) -> dict:
    sent = output / f"{label}.state"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(program), "CKAPP", str(sent))
    screen = output / f"{label}.png"
    report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    if "resets: 0 " not in report:
        raise RuntimeError(f"{label}: guest reset")
    digest = hashlib.sha256(screen.read_bytes()).hexdigest()
    expected = (SCREEN_HASHES["stop_data"] if label == "after_data-stop" else
                SCREEN_HASHES["stop_tail"] if label == "after_tail-stop" else
                SCREEN_HASHES["first"] if label.endswith("-resume") or
                label.endswith("-first") else
                SCREEN_HASHES["retry"] if label.endswith("-retry") else
                SCREEN_HASHES["conflict"])
    if digest != expected:
        raise RuntimeError(f"{label}: unexpected checkpoint result screen")
    return {"screenshot": str(screen),
            "screen_sha256": digest,
            "guest_resets": 0}


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="checkpoint-append-", dir=ROOT / ".build"))
    full = output / "CKAPP.py"
    build(full)
    stop_data = output / "CKAPD.py"
    stop_tail = output / "CKAPT.py"
    build(stop_data, stop_after="data")
    build(stop_tail, stop_after="tail")
    expected_data, expected_header = record("EVCKPA", FIXTURE_MANIFEST, 7, 23)
    cases = {}
    for label, source in SOURCES:
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        before = flash.read_bytes()
        free = host_chain(before)[2]
        if before[16 + free - 124:16 + free + 44] != b"\xff" * 168:
            raise RuntimeError(f"{label}: checkpoint target is not erased")
        first = guest_run(output, f"{label}-first", bundle, cli, sender,
                          flash, full)
        after = flash.read_bytes()
        actual_data = after[16 + free - 124:16 + free]
        actual_header = after[16 + free:16 + free + 44]
        if (actual_data != expected_data or actual_header != expected_header or
                after[16 + 0x380000:16 + free - 124] !=
                before[16 + 0x380000:16 + free - 124] or
                after[16 + free + 44:16 + 0x1000000] !=
                before[16 + free + 44:16 + 0x1000000]):
            raise RuntimeError(f"{label}: checkpoint append changed wrong bytes")
        retry = guest_run(output, f"{label}-retry", bundle, cli, sender,
                          flash, full)
        if (flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                after[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: retry changed Archive or signed images")
        cases[label] = {"free_header": free, "first": first, "retry": retry,
                        "only_record_bytes_changed": True,
                        "retry_flash_unchanged": True}
    interruption_cases = {}
    source = SOURCES[0][1]
    for label, interrupted_program in (
            ("after_data", stop_data),
            ("after_tail", stop_tail)):
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        free = host_chain(flash.read_bytes())[2]
        interrupted = guest_run(output, f"{label}-stop", bundle, cli,
                                sender, flash, interrupted_program)
        partial = flash.read_bytes()
        actual_prefix = partial[16 + free - 124:16 + free]
        actual_tail = partial[16 + free + 4:16 + free + 44]
        if (actual_prefix != expected_data or
                actual_tail != (expected_header[4:] if label == "after_tail"
                                else b"\xff" * 40) or
                partial[16 + free:16 + free + 4] != b"\xff" * 4):
            raise RuntimeError(f"{label}: incomplete checkpoint has wrong bytes")
        resumed = guest_run(output, f"{label}-resume", bundle, cli,
                            sender, flash, full)
        complete = flash.read_bytes()
        if (complete[16 + free - 124:16 + free] != expected_data or
                complete[16 + free:16 + free + 44] != expected_header):
            raise RuntimeError(f"{label}: resume did not complete checkpoint")
        interruption_cases[label] = {"interrupted": interrupted,
                                     "resumed": resumed,
                                     "activation_magic_written_last": True}
    conflict_cases = {}
    for label, offset in (("data_conflict", 124), ("tail_conflict", -4)):
        flash = output / f"{label}.flash"
        image = bytearray(source.read_bytes())
        free = host_chain(image)[2]
        at = free - offset
        if image[16 + at] != 255:
            raise RuntimeError(f"{label}: control target is not erased")
        image[16 + at] = 0
        flash.write_bytes(image)
        before = flash.read_bytes()
        refused = guest_run(output, label, bundle, cli, sender, flash, full)
        if (flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: conflict changed Archive or signed images")
        conflict_cases[label] = {"refused": refused,
                                 "archive_and_signed_images_unchanged": True}
    result = {"cases": cases, "interruption_cases": interruption_cases,
              "conflict_cases": conflict_cases,
              "scope": "emulator only; no hardware",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
