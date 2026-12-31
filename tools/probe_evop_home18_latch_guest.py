"""Prove a RAM-only SysTick latch survives Home's index-0 launch teardown."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from probe_evop_runner import boot
from probe_evop_home_18_guest import SOURCE, SOURCE_SHA, patch as patch_grid
from probe_launcher_capacity import read_ram
from trace_boot_validation import rsp_packet
from validate_archive_wrap import run
from validate_resident_stage_gc import active_hashes


def inject(cli: Path, bundle: Path, flash: Path, before: Path,
           after: Path, code: bytes, runner: bytes | None = None) -> None:
    process = subprocess.Popen(
        [str(cli), "run", str(bundle), "--flash-file", str(flash),
         "--load-state", str(before), "--gdb", "0", "--save-state", str(after)],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        match = re.search(r"127\.0\.0\.1:(\d+)", process.stderr.readline())
        if not match:
            raise RuntimeError("emulator GDB port unavailable")
        with socket.create_connection(("127.0.0.1", int(match.group(1))), timeout=10) as sock:
            sock.settimeout(10)
            if (rsp_packet(sock, "m2014003c,4") != "01081420" or
                    rsp_packet(sock, "m2014050c,4") != "00000000" or
                    any(bytes.fromhex(rsp_packet(sock, f"m20141800,{len(code):x}")))):
                raise RuntimeError("SysTick vector, latch, or RAM code slot changed")
            if runner is not None:
                if (len(runner) > 1024 or len(runner) & 3 or
                        rsp_packet(sock, "m20160000,10") not in
                        ("2de9f14f06460c4618b9002001b0bde8",
                         "2de9f74f84460c4618b9002003b0bde8") or
                        rsp_packet(sock, "m20140510,4") != "00000000"):
                    raise RuntimeError("guest runner slot or pending marker changed")
                if rsp_packet(sock, f"M20160000,{len(runner):x}:{runner.hex()}") != "OK":
                    raise RuntimeError("guest runner injection refused")
            if (rsp_packet(sock, f"M20141800,{len(code):x}:{code.hex()}") != "OK" or
                    rsp_packet(sock, "M2014003c,4:01181420") != "OK"):
                raise RuntimeError("RAM-only latch injection refused")
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not after.exists():
            raise RuntimeError("patched latch state not saved")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def main() -> None:
    source = SOURCE.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA:
        raise RuntimeError("saved final guest fixture changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-home18-latch-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    home = boot(output, "home", cli, bundle, flash)
    grid = output / "grid.state"
    patch_grid(cli, bundle, flash, home, grid)
    code, disassembly = compile_payload(ROOT / "payload/evop_home18_latch_guest.S",
                                         output / "build")
    if len(code) > 128 or len(code) & 3:
        raise RuntimeError("latch code exceeds verified RAM slot")
    (output / "latch-disassembly.txt").write_text(disassembly)
    patched = output / "latch.state"
    inject(cli, bundle, flash, grid, patched, code)
    results = {}
    for label, keys, expected in (
            ("first", "down down down down wait=300", 16),
            ("second", "down down down down right wait=300", 17)):
        state = output / f"{label}.state"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(patched),
                     "--keys", keys, "--max-cycles", "400000000",
                     "--save-state", str(state),
                     "--screenshot", str(output / f"{label}.png"))
        live = read_ram(cli, bundle, flash, state,
                        {"selected": (0x200E6504, 4),
                         "latch": (0x2014050C, 4),
                         "vector": (0x2014003C, 4)})
        if ("resets: 0 " not in report or
                int.from_bytes(live["selected"][:2], "little") != expected or
                int.from_bytes(live["latch"], "little") != expected or
                int.from_bytes(live["vector"], "little") != 0x20141801):
            raise RuntimeError(f"{label}: focus was not latched before launch")
        callback = output / f"{label}-callback.state"
        stopped = run(output / f"{label}-callback.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(state),
                      "--keys", "enter wait=100", "--break", "20160000",
                      "--max-cycles", "400000000", "--save-state", str(callback))
        after = read_ram(cli, bundle, flash, callback,
                         {"selected": (0x200E6504, 4),
                          "latch": (0x2014050C, 4)})
        if ("stop: breakpoint pc=0x20160000" not in stopped or
                int.from_bytes(after["selected"], "little") != 0 or
                int.from_bytes(after["latch"], "little") != expected):
            raise RuntimeError(f"{label}: origin did not survive Home teardown")
        results[label] = {"prelaunch_selection": expected,
                          "callback_selection": 0,
                          "callback_latch": expected}
    after_flash = flash.read_bytes()
    if (active_hashes(after_flash) != active_hashes(source) or
            after_flash[16 + 0x380000:16 + 0x680000] !=
            source[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("RAM latch changed active Archive or signed images")
    summary = {"latch_code_bytes": len(code), "results": results,
               "active_archive_and_signed_unchanged": True,
               "scope": "RAM-only SysTick guest control; not persistent across GC/Reset",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
