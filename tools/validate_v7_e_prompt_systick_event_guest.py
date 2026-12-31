"""Test prompt event calls from a disposable guest's SysTick context.

All code and vector writes are to saved emulator RAM. No signed image,
Archive record, emulator checkout, or physical USB device is modified.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from probe_launcher_capacity import read_ram
from probe_systick_chain import connect
from trace_boot_validation import read_registers, rsp_packet
from validate_archive_wrap import run
from validate_ram_reset_menu import SCREENS


SOURCE = ROOT / ".build/v7-E-reset-once-n9_7zfxa/working.flash"
STATE = ROOT / ".build/v7-E-reset-once-n9_7zfxa/positive-run.state"
SOURCE_SHA256 = "2b6e15a4a2699b5b06e13983345d4c4f7af194fdd958de11a69a027982f8c638"
PROTECTED = slice(16 + 0x380000, 16 + 0x1000000)
WRAPPER_RAM = 0x20140C00
FLAG_RAM = 0x20140C80
VECTOR_RAM = 0x2014003C
OLD_VECTOR = 0x20140801


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def source_for(call: int | None) -> str:
    action = ("" if call is None else
              f"    movw r0,#0xe41c\n    ldr r1,=0x{call:08x}\n    blx r1\n")
    return (".syntax unified\n.thumb\n.section .text,\"ax\",%progbits\n"
            ".global evo_entry\n.type evo_entry,%function\n.thumb_func\n"
            "evo_entry:\n    push.w {r0-r4,lr}\n"
            f"    ldr r0,=0x{FLAG_RAM:08x}\n"
            "    ldrb r1,[r0]\n    cbnz r1,already\n"
            "    movs r1,#1\n    strb r1,[r0]\n" + action +
            "already:\n    pop.w {r0-r4,lr}\n"
            f"    ldr.w pc,=0x{OLD_VECTOR:08x}\n")


def patch_state(cli: Path, bundle: Path, flash: Path, original: Path,
                saved: Path, code: bytes) -> None:
    process, sock = connect(cli, bundle, flash, original, saved)
    try:
        with sock:
            old = rsp_packet(sock, f"m{VECTOR_RAM:x},4")
            spare = bytes.fromhex(rsp_packet(sock, f"m{WRAPPER_RAM:x},100"))
            if old != OLD_VECTOR.to_bytes(4, "little").hex() or set(spare) != {0}:
                raise RuntimeError("guest vector or scratch RAM differs")
            for address, data in (
                (WRAPPER_RAM, code),
                (VECTOR_RAM, (WRAPPER_RAM | 1).to_bytes(4, "little")),
            ):
                if rsp_packet(sock, f"M{address:x},{len(data):x}:{data.hex()}") != "OK":
                    raise RuntimeError(f"guest RAM write failed at {address:#x}")
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not saved.is_file():
            raise RuntimeError("patched guest state was not saved")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def main() -> dict:
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256 or not STATE.is_file():
        raise RuntimeError("one-use guest source differs")
    markers = [item for item in entries(source)
               if item.name == "EVRST" and item.status == 255]
    if len(markers) != 1 or b"# EVRST reset once 0" not in source[
            16 + markers[0].data:16 + markers[0].header]:
        raise RuntimeError("consumed EVRST marker is absent")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-E-prompt-isr-", dir=ROOT / ".build"))
    cases = {}
    for label, call, reset_count in (
        ("chain_only", None, 1),
        ("input_helper", 0x0039F0A5, 1),
        ("direct_dispatch", 0x00444411, 2),
    ):
        assembly = output / f"{label}.S"
        assembly.write_text(source_for(call), encoding="utf-8")
        code, disassembly = compile_payload(assembly, output / f"{label}-build")
        (output / f"{label}-disassembly.txt").write_text(disassembly,
                                                          encoding="utf-8")
        if len(code) > 0x80 or f"{OLD_VECTOR:08x}" not in disassembly:
            raise RuntimeError("chain literal is missing or overlaps flag")
        flash = output / f"{label}.flash"
        flash.write_bytes(source)
        patched = output / f"{label}-patched.state"
        patch_state(cli, bundle, flash, STATE, patched, code)
        screen = output / f"{label}.png"
        final = output / f"{label}-final.state"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(patched),
                     "--keys", "wait=3000", "--max-cycles", "800000000",
                     "--save-state", str(final), "--screenshot", str(screen))
        if (f"resets: {reset_count} " not in report or
                digest(screen.read_bytes()) != SCREENS["cleared"] or
                flash.read_bytes()[PROTECTED] != source[PROTECTED]):
            raise RuntimeError(f"{label} lifecycle or protected flash differs")
        if label != "direct_dispatch":
            flag = read_ram(cli, bundle, flash, final,
                            {"flag": (FLAG_RAM, 1)})["flag"]
            if flag != b"\x01":
                raise RuntimeError(f"{label} never entered SysTick wrapper")
        cases[label] = {"system_resets": reset_count,
                        "idle_screen": "RAM Cleared / PRESS ANY KEY",
                        "protected_flash_unchanged": True,
                        "wrapper_sha256": digest(code)}

    # The input helper is called, but does not reach the UI event dispatcher
    # when invoked from this ISR. Direct dispatch does reach it and then
    # causes the extra reset shown above.
    for label, expect_break in (("input_helper", False),
                                ("direct_dispatch", True)):
        flash = output / f"{label}-break.flash"
        shutil.copyfile(SOURCE, flash)
        state = output / f"{label}-break.state"
        report = run(output / f"{label}-break.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state",
                     str(output / f"{label}-patched.state"),
                     "--break", "00444410", "--max-cycles", "300000000",
                     "--save-state", str(state))
        hit = "stop: breakpoint pc=0x00444410" in report
        if hit != expect_break or flash.read_bytes()[PROTECTED] != source[PROTECTED]:
            raise RuntimeError(f"{label} dispatcher trace differs")
        if hit and read_registers(cli, bundle, flash, state, (0,))[0] != 0xE41C:
            raise RuntimeError("direct dispatch token differs")
    result = {
        "scope": "RAM-patched disposable emulator after one-use reset; no physical USB",
        "source_sha256": SOURCE_SHA256,
        "cases": cases,
        "input_helper_reached_dispatcher": False,
        "direct_dispatch_token": "0xe41c",
        "safe_autonomous_prompt_dismissal": False,
        "consumed_marker_preserved": True,
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
