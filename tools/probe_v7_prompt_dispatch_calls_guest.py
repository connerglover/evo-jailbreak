"""Enumerate UI dispatcher descriptor pointers for a guest Enter event."""

from __future__ import annotations

import json
import hashlib
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from probe_systick_chain import connect
from trace_boot_validation import rsp_packet


FLASH_SHA = "2b6e15a4a2699b5b06e13983345d4c4f7af194fdd958de11a69a027982f8c638"
STATE_SHA = "9bcdd2ee6718e512546aece33053fa605368b3da529532a27c30a786d8c0daa2"


def register(sock, index: int) -> int:
    raw = rsp_packet(sock, f"p{index:x}")
    if len(raw) != 8:
        raise RuntimeError(f"bad register {index}: {raw!r}")
    return int.from_bytes(bytes.fromhex(raw), "little")


def main() -> dict:
    source = ROOT / ".build/prompt-guard-diff/dispatch-entry.flash"
    state = ROOT / ".build/prompt-guard-diff/dispatch-entry.state"
    if (hashlib.sha256(source.read_bytes()).hexdigest() != FLASH_SHA or
            hashlib.sha256(state.read_bytes()).hexdigest() != STATE_SHA):
        raise RuntimeError("pinned dispatcher fixture differs")
    output = Path(tempfile.mkdtemp(prefix="v7-dispatch-calls-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(source, flash)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    process, sock = connect(cli, bundle, flash, state)
    sock.settimeout(30)
    calls = []
    address = 0x004482C4
    try:
        with sock:
            calls.append({"descriptor": f"0x{register(sock, 1):08x}",
                          "caller": f"0x{register(sock, 14):08x}",
                          "active_exception": int.from_bytes(bytes.fromhex(
                              rsp_packet(sock, "me000ed04,4")), "little") & 0x1ff})
            rsp_packet(sock, "s")
            if rsp_packet(sock, f"Z0,{address:x},2") != "OK":
                raise RuntimeError("guest breakpoint failed")
            for _ in range(40):
                try:
                    reply = rsp_packet(sock, "c")
                except TimeoutError:
                    break
                if not reply.startswith("T"):
                    break
                pc = register(sock, 15)
                if pc != address:
                    break
                descriptor = register(sock, 1)
                calls.append({"descriptor": f"0x{descriptor:08x}",
                              "caller": f"0x{register(sock, 14):08x}",
                              "active_exception": int.from_bytes(bytes.fromhex(
                                  rsp_packet(sock, "me000ed04,4")), "little") & 0x1ff})
                if rsp_packet(sock, f"z0,{address:x},2") != "OK":
                    raise RuntimeError("guest breakpoint remove failed")
                rsp_packet(sock, "s")
                if rsp_packet(sock, f"Z0,{address:x},2") != "OK":
                    raise RuntimeError("guest breakpoint reinsert failed")
            rsp_packet(sock, "D")
        process.wait(timeout=5)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    result = {"scope": "disposable guest GDB trace, no hardware", "output": str(output),
              "calls": calls}
    if flash.read_bytes() != source.read_bytes():
        raise RuntimeError("dispatcher trace changed persistent flash")
    if (len(calls) < 5 or
            [call["descriptor"] for call in calls[:5]] != [
                "0x00555bb4", "0x00555884", "0x00555884",
                "0x00555884", "0x005564c4"] or
            any(call["active_exception"] != 0 for call in calls)):
        raise RuntimeError("prompt dispatcher callback context differs")
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
