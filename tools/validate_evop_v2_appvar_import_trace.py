"""Trace native RAM AppVar import only in a disposable emulator flash clone.

This is a diagnostic for the missing v2 create service. It never contacts USB
hardware or writes its source flash fixture.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(os.environ.get("EVO_APPVAR_TRACE_FIXTURE", ROOT / ".build/evop-v2-appvar-waib382b"))
FLASH = FIXTURE / "fixture/working.flash"
APPVAR = FIXTURE / "EzDcSave.8xv2"
TRACER = ROOT / "target/release/emu_trace_appvar_import.exe"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def trace(flash: Path, address: str, expected: str, *, warmup: bool = False,
          breakpoint: str | None = None) -> str:
    environment = os.environ.copy()
    environment.pop("EVO_TRACE_WARMUP", None)
    environment.pop("EVO_TRACE_BREAK", None)
    if warmup:
        environment["EVO_TRACE_WARMUP"] = "1"
    if breakpoint:
        environment["EVO_TRACE_BREAK"] = breakpoint
    result = subprocess.run(
        [str(TRACER), str(flash), str(APPVAR), address],
        cwd=ROOT, env=environment, text=True, capture_output=True,
        timeout=120, check=True,
    )
    if expected not in result.stdout:
        raise AssertionError(f"{address}: expected {expected!r}; got {result.stdout[:600]!r}")
    return result.stdout.splitlines()[0]


def main() -> None:
    if not all(path.is_file() for path in (FLASH, APPVAR, TRACER)):
        raise FileNotFoundError(
            "build emu_trace_appvar_import and set EVO_APPVAR_TRACE_FIXTURE "
            "to an output directory of validate_evop_v2_appvar_byte.py"
        )
    baseline = digest(FLASH)
    with tempfile.TemporaryDirectory(prefix="evop-appvar-import-", dir=ROOT / ".build") as raw:
        test_flash = Path(raw) / "working.flash"
        shutil.copyfile(FLASH, test_flash)
        for address, expected in (
            ("0x2010272c", "pc=0x003ff304 lr=0x0044c333"),
            ("0x20121730", "pc=0x0044a162 lr=0x00400b21"),
            ("0x2017d0e4", "phase=connect outcome=calculator stopped: Watchpoint"),
        ):
            print(trace(test_flash, address, expected))
        print(trace(test_flash, "0x2017d0e4",
                    "pc=0x00387646 lr=0x00387489", warmup=True))
        print(trace(test_flash, "0x2017d54c",
                    "pc=0x004a5bd4", warmup=True, breakpoint="0x4a5bd4"))
        if digest(test_flash) != baseline:
            raise AssertionError("emulator trace changed disposable flash")
    if digest(FLASH) != baseline:
        raise AssertionError("emulator trace changed source flash")
    print("source and disposable flash unchanged; emulator only")


if __name__ == "__main__":
    main()
