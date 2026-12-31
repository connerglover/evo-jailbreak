"""Queue one genuine-shaped Enter event after Reset RAM, emulator only.

This patches a disposable saved guest's RAM vector and scratch RAM. It never
modifies firmware, Archive, emulator sources, or a physical USB port.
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
from validate_archive_wrap import HOME_SHA256, run
from validate_ram_reset_menu import SCREENS


SOURCE = ROOT / ".build/v7-E-reset-once-n9_7zfxa/working.flash"
STATE = ROOT / ".build/v7-E-reset-once-n9_7zfxa/positive-run.state"
SOURCE_SHA256 = "2b6e15a4a2699b5b06e13983345d4c4f7af194fdd958de11a69a027982f8c638"
PROTECTED = slice(16 + 0x380000, 16 + 0x1000000)
WRAPPER_RAM = 0x20140C00
FLAG_RAM = 0x20140D00
VECTOR_RAM = 0x2014003C
OLD_VECTOR = 0x20140801

# Captured at OS enqueue entry 0x10a530 during a real guest Enter event.
# The ISR constructs this 44-byte message before calling the OS queue API.
ENTER_EVENT = bytes.fromhex(
    "01 00 00 00 09 00 00 00 00 00 00 00 00 00 00 00 "
    "00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 "
    "c3 9f 05 0f 00 00 00 00 01 00 00 00")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def source_for(enqueue: bool) -> str:
    action = ("" if not enqueue else
              "    adr r0,enter_event\n"
              "    ldr r1,=0x0010a531\n"
              "    blx r1\n")
    data = ("" if not enqueue else
            "    .balign 4\nenter_event:\n    .byte " +
            ",".join(str(value) for value in ENTER_EVENT) + "\n")
    return (".syntax unified\n.thumb\n.section .text,\"ax\",%progbits\n"
            ".global evo_entry\n.type evo_entry,%function\n.thumb_func\n"
            "evo_entry:\n    push.w {r0-r4,lr}\n"
            f"    ldr r0,=0x{FLAG_RAM:08x}\n"
            "    ldrb r1,[r0]\n    cbnz r1,already\n"
            "    movs r1,#1\n    strb r1,[r0]\n" + action +
            "already:\n    pop.w {r0-r4,lr}\n"
            f"    ldr.w pc,=0x{OLD_VECTOR:08x}\n" + data)


def patch_state(cli: Path, bundle: Path, flash: Path, saved: Path,
                code: bytes) -> None:
    process, sock = connect(cli, bundle, flash, STATE, saved)
    try:
        with sock:
            old = rsp_packet(sock, f"m{VECTOR_RAM:x},4")
            spare = bytes.fromhex(rsp_packet(sock, f"m{WRAPPER_RAM:x},200"))
            if (old != OLD_VECTOR.to_bytes(4, "little").hex() or
                    set(spare) != {0}):
                raise RuntimeError("guest vector or scratch RAM differs")
            for address, data in ((WRAPPER_RAM, code),
                                  (VECTOR_RAM, (WRAPPER_RAM | 1).to_bytes(4, "little"))):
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
        raise RuntimeError("consumed-marker guest source differs")
    marker = [item for item in entries(source)
              if item.name == "EVRST" and item.status == 255]
    if len(marker) != 1 or b"# EVRST reset once 0" not in source[
            16 + marker[0].data:16 + marker[0].header]:
        raise RuntimeError("one-use marker is not consumed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-E-prompt-queue-", dir=ROOT / ".build"))
    cases = {}
    for label, enqueue in (("chain_only", False), ("queued_enter", True)):
        assembly = output / f"{label}.S"
        assembly.write_text(source_for(enqueue), encoding="utf-8")
        code, disassembly = compile_payload(assembly, output / f"{label}-build")
        (output / f"{label}-disassembly.txt").write_text(disassembly, encoding="utf-8")
        if len(code) > 0x100 or f"{OLD_VECTOR:08x}" not in disassembly:
            raise RuntimeError(f"{label} wrapper overlaps one-shot flag")
        flash = output / f"{label}.flash"
        shutil.copyfile(SOURCE, flash)
        patched = output / f"{label}-patched.state"
        patch_state(cli, bundle, flash, patched, code)
        if enqueue:
            listener_flash = output / "queued-listener.flash"
            shutil.copyfile(SOURCE, listener_flash)
            listener_state = output / "queued-listener.state"
            listener = run(output / "queued-listener.txt", str(cli), "run",
                           str(bundle), "--flash-file", str(listener_flash),
                           "--load-state", str(patched), "--keys", "wait=3000",
                           "--break", "00481738", "--max-cycles",
                           "800000000", "--save-state", str(listener_state))
            regs = read_registers(cli, bundle, listener_flash, listener_state,
                                  (0, 13, 14, 15, 25))
            message = read_ram(cli, bundle, listener_flash, listener_state,
                               {"message": (regs[0], 8)})["message"]
            if ("stop: breakpoint pc=0x00481738" not in listener or
                    regs[13] != 0x2009A7D0 or regs[14] != 0x44833B or
                    regs[15] != 0x481738 or regs[25] & 0x1FF or
                    message[4:6] != b"\x1c\xe4" or
                    listener_flash.read_bytes()[PROTECTED] != source[PROTECTED]):
                raise RuntimeError("queued event did not reach real UI listener")
        screen = output / f"{label}.png"
        final = output / f"{label}-final.state"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(patched),
                     "--keys", "wait=3000", "--max-cycles", "800000000",
                     "--save-state", str(final), "--screenshot", str(screen))
        flag = read_ram(cli, bundle, flash, final, {"flag": (FLAG_RAM, 1)})["flag"]
        if flag != b"\x01" or flash.read_bytes()[PROTECTED] != source[PROTECTED]:
            raise RuntimeError(f"{label} did not run once or changed protected flash")
        cases[label] = {
            "screen_sha256": digest(screen.read_bytes()),
            "reset_count": 1 if "resets: 1 " in report else 2 if "resets: 2 " in report else -1,
            "one_shot_flag": 1,
            "protected_flash_unchanged": True,
            "wrapper_sha256": digest(code),
        }
    if cases["chain_only"]["screen_sha256"] != SCREENS["cleared"] or \
            cases["chain_only"]["reset_count"] != 1:
        raise RuntimeError("chain-only prompt control changed")
    if cases["queued_enter"]["screen_sha256"] != HOME_SHA256 or \
            cases["queued_enter"]["reset_count"] != 1:
        raise RuntimeError("queued Enter failed to reach Home with one reset")
    retained_flash = output / "retained-home.flash"
    shutil.copyfile(output / "queued_enter.flash", retained_flash)
    retained_screen = output / "retained-home.png"
    retained = run(output / "retained-home.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(retained_flash), "--load-state",
                   str(output / "queued_enter-final.state"), "--keys", "wait=3000",
                   "--max-cycles", "800000000", "--screenshot",
                   str(retained_screen))
    if ("resets: 1 " not in retained or
            digest(retained_screen.read_bytes()) != HOME_SHA256 or
            retained_flash.read_bytes()[PROTECTED] != source[PROTECTED]):
        raise RuntimeError("queued Home did not remain stable after another idle")
    result = {
        "scope": "disposable consumed-marker guest RAM patch; no physical USB",
        "source_sha256": SOURCE_SHA256,
        "enter_event_sha256": digest(ENTER_EVENT),
        "cases": cases,
        "queued_enter_reached_home": cases["queued_enter"]["screen_sha256"] == HOME_SHA256,
        "queued_enter_no_second_reset": cases["queued_enter"]["reset_count"] == 1,
        "queued_enter_listener": "0x00481738",
        "queued_enter_listener_token": "0xe41c",
        "queued_enter_ui_task_sp": "0x2009a7d0",
        "home_retained_after_additional_idle": True,
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
