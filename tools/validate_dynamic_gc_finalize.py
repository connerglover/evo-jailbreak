"""Guest-test layout-relative GCFIXC commit and interrupted resumes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from archive_checkpoint_scan import entries
from build_dynamic_gc_finalize import build as build_finalizer
from probe_current_icon_gc import records
from validate_archive_chain import host_chain
from validate_archive_wrap import KEYS, run


SOURCE = ROOT / ".build/dynamic-gc-full-data-zmfiro9_/working.flash"


def guest_run(output: Path, label: str, flash: Path, program: Path) -> tuple[bytes, bytes, str]:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    sent = output / f"{label}-sent.state"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(program), "DYFIN", str(sent))
    before = flash.read_bytes()
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "800000000",
                 "--screenshot", str(screen))
    if "resets: 0 " not in report:
        raise RuntimeError(f"{label}: guest reset")
    return before, flash.read_bytes(), hashlib.sha256(screen.read_bytes()).hexdigest()


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-finalize-", dir=ROOT / ".build"))
    source = SOURCE.read_bytes()
    original_chain = host_chain(source)
    old_header = records(source)["GCFIXB"]["header"]
    if original_chain[:2] != (42, 40):
        raise RuntimeError("source is not the staged data-phase fixture")
    header = original_chain[2]
    build = {stop: build_finalizer(
        output / ("DYFIN.py" if stop is None else f"DYF{stop.upper()}.py"),
        stop_after=stop) for stop in (None, "retire", "tail")}
    programs = {stop: Path(info["output"]) for stop, info in build.items()}
    cases = {}
    final_archive = None
    for label, steps in (
        ("normal", (None,)),
        ("retire_resume", ("retire", None)),
        ("tail_resume", ("tail", None)),
    ):
        flash = output / f"{label}.flash"
        flash.write_bytes(source)
        reports = []
        for at, step in enumerate(steps):
            before, after, screen_hash = guest_run(
                output, f"{label}-{at}", flash, programs[step])
            if before[16 + 0x380000:16 + 0x1000000] != \
                    (source if at == 0 else prior)[16 + 0x380000:16 + 0x1000000]:
                raise RuntimeError(f"{label}: transfer changed signed images or Archive")
            if (before[16 + 0x380000:16 + header] !=
                    after[16 + 0x380000:16 + header] or
                    before[16 + header + 44:16 + old_header + 4] !=
                    after[16 + header + 44:16 + old_header + 4] or
                    before[16 + old_header + 5:16 + 0x1000000] !=
                    after[16 + old_header + 5:16 + 0x1000000]):
                raise RuntimeError(f"{label}: commit escaped old status or new header")
            state = records(after)
            if state["GCFIXB"]["status"] != 0:
                raise RuntimeError(f"{label}: old status did not retire")
            if step == "retire" and after[16 + header:16 + header + 44] != b"\xff" * 44:
                raise RuntimeError("retire stop wrote a header")
            if step == "tail" and (after[16 + header:16 + header + 4] !=
                                  b"\xff" * 4 or
                                  after[16 + header + 4:16 + header + 44] ==
                                  b"\xff" * 40):
                raise RuntimeError("tail stop did not leave a staged header")
            if step is None and (
                    after[16 + header:16 + header + 5] != b"2TE#\xff" or
                    struct.unpack_from("<I", after, 16 + header + 16)[0] != 6144 or
                    after[16 + header - 6144 + 20:
                          16 + header - 6144 + 28] != b"GCFIXC\0\0" or
                    host_chain(after) != (43, 40, header - 6144 - 44)):
                raise RuntimeError("final header did not activate")
            reports.append({"step": step or "finish", "screen_sha256": screen_hash})
            prior = after
        archive = flash.read_bytes()[16 + 0x380000:16 + 0x1000000]
        if final_archive is None:
            final_archive = archive
        elif archive != final_archive:
            raise RuntimeError(f"{label}: interrupted resume differs from normal")
        cases[label] = reports
    flash = output / "normal.flash"
    before, after, retry_hash = guest_run(output, "idempotent", flash,
                                           programs[None])
    if before[16 + 0x380000:16 + 0x1000000] != \
            after[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("completed finalizer retry changed flash")
    checkpoint = next(item for item in entries(source) if item.name == "EVCKPA")
    negative_cases = {
        "corrupt_data": header - 6144 + 128,
        "changed_checkpoint": checkpoint.data + 32,
        "occupied_header": header + 8,
        "changed_old_hook": old_header - 4096 + 3000,
    }
    refused = {}
    for label, address in negative_cases.items():
        damaged = bytearray(source)
        damaged[16 + address] ^= 1
        candidate = output / f"{label}.flash"
        candidate.write_bytes(damaged)
        negative_before, negative_after, screen_hash = guest_run(
            output, label, candidate, programs[None])
        if negative_before[16 + 0x380000:16 + 0x1000000] != \
                negative_after[16 + 0x380000:16 + 0x1000000]:
            raise RuntimeError(f"{label}: finalizer wrote on damaged input")
        refused[label] = screen_hash
    summary = {"normal_and_interrupted_commits_match": True,
               "idempotent_retry_unchanged": True,
               "new_record_fnv": build[None]["record_fnv"],
               "cases": cases, "retry_screen_sha256": retry_hash,
               "negative_controls": refused,
               "scope": "disposable emulator only; no hardware commit",
               "installed_flash": str(flash), "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
