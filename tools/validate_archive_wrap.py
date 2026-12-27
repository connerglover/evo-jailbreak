"""Probe the OS 7.1.0.4421 Archive length wrap on disposable emulator flash.

Never send these generated Python programs to a physical calculator: one
variant deliberately targets outside Archive and triggers an internal error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from audit_launcher_registry import ROOT, audit


HOME_SHA256 = "a9e46fe62a7024878c4efe26ccd08f247e0ab0c06e2983e6d41504fce91b8e44"
OUTSIDE_ERROR_SHA256 = "1eb959ff5d124a291fad788e7419a2cd04011cfbcf610dcee1cd58e2ac3c3959"
HEADER = 0x00FFFFD4
ARCHIVE_TARGET = 0x00FF0000
OUTSIDE_TARGET = 0x0067F000
MARKER = b"EVOR"
KEYS = "on wait=300 right right right down down enter wait=300 enter wait=900"


def run(path: Path, *command: str) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    report = result.stdout + result.stderr
    path.write_text(report, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{command[0]} exited {result.returncode}: {report[-500:]}")
    return report


def build(output: Path, source: Path, program: Path) -> None:
    run(output, "python", str(ROOT / "tools/build.py"), str(source),
        "--output", str(program))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path, default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"build the emulator CLI and this crate first: {binary}")

    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="archive-wrap-", dir=output_root))
    baseline = output / "baseline.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(baseline))
    stock = baseline.read_bytes()
    if stock[:8] != b"EVOFLASH" or stock[16 + ARCHIVE_TARGET:16 + ARCHIVE_TARGET + 4] != b"\xff" * 4:
        raise RuntimeError("unexpected fresh Archive flash")
    if stock[16 + OUTSIDE_TARGET:16 + OUTSIDE_TARGET + 4] != b"\xff" * 4:
        raise RuntimeError("outside probe target is not erased")

    cases = (("allocation", ROOT / "payload/archive_alloc_probe.S", "ALCPROBE"),
             ("archive_write", ROOT / "payload/archive_wrap_write.S", "WRAPTEST"),
             ("retire", ROOT / "payload/archive_retire_wrap.S", "RETIRE"),
             ("outside_write", None, "WRAPTEST"))
    results = {}
    for name, source, calc_name in cases:
        case = output / name
        case.mkdir()
        flash = case / "calc.flash"
        shutil.copyfile(baseline, flash)
        if source is None:
            text = (ROOT / "payload/archive_wrap_write.S").read_text(encoding="utf-8")
            expected = "0xffff0024"
            if text.count(expected) != 1:
                raise RuntimeError("Archive write offset changed")
            offset = (OUTSIDE_TARGET - (HEADER + 8)) & 0xFFFFFFFF
            source = case / "probe.S"
            source.write_text(text.replace(expected, f"0x{offset:08x}"), encoding="utf-8")
        program = case / f"{calc_name}.py"
        build(case / "build.txt", source, program)
        state = case / "sent.state"
        run(case / "send.txt", str(sender), str(bundle), str(flash),
            str(program), calc_name, str(state))
        screenshot = case / "result.png"
        trace = run(case / "trace.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(flash), "--load-state", str(state),
                    "--keys", KEYS, "--max-cycles", "650000000",
                    "--trace-range", "20000000..20180000",
                    "--screenshot", str(screenshot))
        if "resets: 0" not in trace or "stop: cycle-limit" not in trace:
            raise RuntimeError(f"{name} did not finish normally")
        raw = flash.read_bytes()
        magic = raw[16 + HEADER:16 + HEADER + 4]
        status = raw[16 + HEADER + 4]
        length = struct.unpack_from("<I", raw, 16 + HEADER + 16)[0]
        if magic != b"2TE#":
            raise RuntimeError(f"{name} did not create the expected Archive record")
        if name == "allocation":
            if status != 0xff or length != 0xfffffff8:
                raise RuntimeError("overflow allocation record changed")
        elif name == "retire":
            if status != 0 or length != 0xfffffffc or "movs r0, #85" not in trace:
                raise RuntimeError("wrapped status write failed")
        elif status != 0xff or length != 0xfffffff8:
            raise RuntimeError(f"{name} record changed")

        marker = raw[16 + ARCHIVE_TARGET:16 + ARCHIVE_TARGET + 4]
        outside = raw[16 + OUTSIDE_TARGET:16 + OUTSIDE_TARGET + 4]
        if name == "archive_write":
            if marker != MARKER or outside != b"\xff" * 4 or "movs r0, #85" not in trace:
                raise RuntimeError("wrapped Archive write failed")
        elif marker != b"\xff" * 4 or outside != b"\xff" * 4:
            raise RuntimeError(f"{name} unexpectedly changed probe targets")
        if name == "outside_write":
            if (hashlib.sha256(screenshot.read_bytes()).hexdigest() != OUTSIDE_ERROR_SHA256
                    or "movs r0, #85" in trace):
                raise RuntimeError("out-of-Archive write boundary changed")
        cold = case / "cold.png"
        cold_report = run(case / "cold.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(flash), "--max-cycles", "700000000",
                          "--screenshot", str(cold))
        if ("resets: 0" not in cold_report
                or hashlib.sha256(cold.read_bytes()).hexdigest() != HOME_SHA256):
            raise RuntimeError(f"{name} flash did not cold-boot to Home")
        results[name] = {"record_status": status, "record_length": f"0x{length:08x}",
                         "archive_target": marker.hex(), "outside_target": outside.hex(),
                         "cold_boot_home": True}
        if name in ("allocation", "retire"):
            directory = run(case / "directory.txt", str(sender), str(bundle),
                            str(flash), str(case / "directory.cbor"), "UNUSED",
                            str(case / "directory.state"), "--app-directory")
            if "ALLOC11" in directory or "type=18" in directory:
                raise RuntimeError("malformed record became a listed variable")
            results[name]["listed_after_cold_boot"] = False

    summary = {"record_header_vma": f"0x{HEADER:08x}",
               "archive_target_vma": f"0x{ARCHIVE_TARGET:08x}",
               "outside_target_vma": f"0x{OUTSIDE_TARGET:08x}",
               "results": results, "evidence_dir": str(output),
               "scope": "native exploit and Archive service on disposable emulator flash; no hardware test or persistent code execution"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
