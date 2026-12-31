"""Test a RAM-only wrapper around the Reset RAM prompt UI listener in guest."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from probe_launcher_capacity import read_ram
from probe_systick_chain import connect
from trace_boot_validation import rsp_packet
from validate_archive_wrap import HOME_SHA256, run


SOURCE_FLASH = ROOT / ".build/prompt-guard-diff/nohook-prompt.flash"
SOURCE_STATE = ROOT / ".build/prompt-guard-diff/nohook-prompt-ready.state"
FLASH_SHA = "2b6e15a4a2699b5b06e13983345d4c4f7af194fdd958de11a69a027982f8c638"
STATE_SHA = "b9b0b4d3c642609509a9035a30ec40346f64eb41facdc5208a5840e5f77367bd"
LISTENER_PTR = 0x200A846C
DESCRIPTOR = 0x00555884
DESCRIPTOR_RAM = 0x20140F00
WRAPPER_RAM = 0x20140C00
COUNTER = 0x20140F80
ORIGINAL_CALLBACK = 0x00481739


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def patch(cli: Path, bundle: Path, flash: Path, saved: Path, code: bytes) -> None:
    process, sock = connect(cli, bundle, flash, SOURCE_STATE, saved)
    try:
        with sock:
            ptr = bytes.fromhex(rsp_packet(sock, f"m{LISTENER_PTR:x},4"))
            descriptor = bytes.fromhex(rsp_packet(sock, f"m{DESCRIPTOR:x},20"))
            scratch = bytes.fromhex(rsp_packet(sock, f"m{WRAPPER_RAM:x},100"))
            target = bytes.fromhex(rsp_packet(sock, f"m{DESCRIPTOR_RAM:x},20"))
            count = bytes.fromhex(rsp_packet(sock, f"m{COUNTER:x},4"))
            if (ptr != DESCRIPTOR.to_bytes(4, "little") or
                    int.from_bytes(descriptor[8:12], "little") != ORIGINAL_CALLBACK or
                    set(scratch) != {0} or set(target) != {0} or count != bytes(4)):
                raise RuntimeError("prompt descriptor or disposable RAM scratch differs")
            patched_descriptor = bytearray(descriptor)
            patched_descriptor[8:12] = (WRAPPER_RAM | 1).to_bytes(4, "little")
            for address, raw in ((WRAPPER_RAM, code),
                                 (DESCRIPTOR_RAM, patched_descriptor),
                                 (LISTENER_PTR, DESCRIPTOR_RAM.to_bytes(4, "little"))):
                if rsp_packet(sock, f"M{address:x},{len(raw):x}:{raw.hex()}") != "OK":
                    raise RuntimeError(f"guest RAM patch failed at {address:#x}")
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not saved.is_file():
            raise RuntimeError("guest RAM patch did not save state")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def main() -> dict:
    if digest(SOURCE_FLASH.read_bytes()) != FLASH_SHA or digest(SOURCE_STATE.read_bytes()) != STATE_SHA:
        raise RuntimeError("pinned prompt fixture differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-prompt-ui-wrapper-", dir=ROOT / ".build"))
    code, disassembly = compile_payload(ROOT / "payload/reset_prompt_ui_listener_probe.S",
                                        output / "build")
    (output / "disassembly.txt").write_text(disassembly)
    cases = {}
    for label, breakpoint in (("trace", True), ("positive", False)):
        flash = output / f"{label}.flash"
        shutil.copyfile(SOURCE_FLASH, flash)
        patched = output / f"{label}-patched.state"
        patch(cli, bundle, flash, patched, code)
        screen = output / f"{label}.png"
        saved = output / f"{label}.state"
        args = [str(cli), "run", str(bundle), "--flash-file", str(flash),
                "--load-state", str(patched), "--keys", "enter wait=300",
                "--max-cycles", "300000000", "--save-state", str(saved),
                "--screenshot", str(screen)]
        if breakpoint:
            args += ["--break", f"0x{WRAPPER_RAM:08x}"]
        report = run(output / f"{label}.txt", *args)
        observed = read_ram(cli, bundle, flash, saved,
                            {"counter": (COUNTER, 4), "icsr": (0xE000ED04, 4),
                             "listener_ptr": (LISTENER_PTR, 4)})
        count = int.from_bytes(observed["counter"], "little")
        icsr = int.from_bytes(observed["icsr"], "little")
        if flash.read_bytes() != SOURCE_FLASH.read_bytes():
            raise RuntimeError(f"{label} changed persistent guest flash")
        cases[label] = {"report_stop": report.splitlines()[0], "counter": count,
                        "active_exception": icsr & 0x1ff,
                        "listener_pointer": f"0x{int.from_bytes(observed['listener_ptr'], 'little'):08x}",
                        "screen_sha256": digest(screen.read_bytes())}
    if ("breakpoint" in cases["trace"]["report_stop"] or
            cases["trace"]["counter"] != 0 or
            cases["positive"]["counter"] != 0 or
            any(case["listener_pointer"] != f"0x{DESCRIPTOR:08x}"
                for case in cases.values()) or
            cases["positive"]["screen_sha256"] != HOME_SHA256):
        raise RuntimeError("temporary listener pointer was not rebound before dispatch")
    watched_flash = output / "watched.flash"
    shutil.copyfile(SOURCE_FLASH, watched_flash)
    watched_state = output / "watched-patched.state"
    patch(cli, bundle, watched_flash, watched_state, code)
    watch = run(output / "watch.txt", str(cli), "run", str(bundle),
                "--flash-file", str(watched_flash), "--load-state", str(watched_state),
                "--keys", "enter wait=300", "--watch-write", f"0x{LISTENER_PTR:08x}",
                "--max-cycles", "300000000", "--save-state", str(output / "watch.state"))
    if ("stop: watchpoint pc=0x00449d84" not in watch or
            "value=0x00555884" not in watch or
            watched_flash.read_bytes() != SOURCE_FLASH.read_bytes()):
        raise RuntimeError("listener rebinding write was not observed")
    result = {"scope": "RAM-patched disposable emulator only", "output": str(output),
              "wrapper_bytes": len(code), "cases": cases,
              "rebind_pc": "0x00449d84",
              "finding": "OS restores the flash descriptor before Enter dispatch; RAM pointer wrapper is not invoked"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
