"""Bound the task-context requirement for Enter after Reset RAM.

The only synthetic call is a debugger register patch in a disposable guest.
It does not install an Archive hook or use physical USB.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_systick_chain import connect
from trace_boot_validation import read_registers, rsp_packet
from validate_archive_wrap import run
from validate_ram_reset_menu import SCREENS


SOURCE = ROOT / ".build/v7-E-reset-once-n9_7zfxa/working.flash"
STATE = ROOT / ".build/v7-E-reset-once-n9_7zfxa/positive-run.state"
SOURCE_SHA256 = "2b6e15a4a2699b5b06e13983345d4c4f7af194fdd958de11a69a027982f8c638"
PROTECTED = slice(16 + 0x380000, 16 + 0x1000000)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> dict:
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256 or not STATE.is_file():
        raise RuntimeError("consumed-marker guest fixture differs")
    found = [item for item in entries(source)
             if item.name == "EVRST" and item.status == 255]
    if len(found) != 1 or b"# EVRST reset once 0" not in source[
            16 + found[0].data:16 + found[0].header]:
        raise RuntimeError("one-use marker was not consumed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-E-prompt-context-", dir=ROOT / ".build"))

    idle_regs = read_registers(cli, bundle, SOURCE, STATE, (0, 13, 14, 15, 25))
    input_flash = output / "input.flash"
    input_flash.write_bytes(source)
    input_state = output / "input.state"
    input_report = run(output / "input.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(input_flash), "--load-state", str(STATE),
                       "--keys", "enter wait=300", "--break", "00444410",
                       "--max-cycles", "300000000", "--save-state", str(input_state))
    input_regs = read_registers(cli, bundle, input_flash, input_state,
                                (0, 13, 14, 15, 25))
    if ("stop: breakpoint pc=0x00444410" not in input_report or
            idle_regs[15] != 0x160B8A or input_regs[15] != 0x444410 or
            input_regs[0] != 0xE41C or idle_regs[13] == input_regs[13] or
            idle_regs[25] & 0x1FF or input_regs[25] & 0x1FF or
            input_flash.read_bytes()[PROTECTED] != source[PROTECTED]):
        raise RuntimeError("idle and genuine keypad/UI task contexts differ")

    no_key_flash = output / "no-key.flash"
    no_key_flash.write_bytes(source)
    no_key = run(output / "no-key-trace.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(no_key_flash), "--load-state", str(STATE),
                 "--keys", "wait=300", "--trace-range", "0039c000..003a1000",
                 "--max-cycles", "5000000")
    if ("stop: cycle-limit" not in no_key or
            any(" N 0039" in line for line in no_key.splitlines()) or
            no_key_flash.read_bytes()[PROTECTED] != source[PROTECTED]):
        raise RuntimeError("no-key input task was not dormant")

    # This is a negative control, not a proposed hook. Move only PC/r0/LR on
    # the idle task so the OS dispatcher runs in Thread mode but the wrong
    # task context. Do not transplant the real Enter task stack or event.
    forced_flash = output / "forced.flash"
    forced_flash.write_bytes(source)
    forced_state = output / "forced.state"
    process, sock = connect(cli, bundle, forced_flash, STATE, forced_state)
    try:
        with sock:
            for register, value in ((0, 0xE41C),
                                    (14, idle_regs[15] | 1),
                                    (15, 0x444411)):
                data = value.to_bytes(4, "little").hex()
                if rsp_packet(sock, f"P{register:x}={data}") != "OK":
                    raise RuntimeError("guest register patch refused")
            rsp_packet(sock, "D")
        if process.wait(timeout=5) or not forced_state.is_file():
            raise RuntimeError("forced idle task state missing")
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    forced_regs = read_registers(cli, bundle, forced_flash, forced_state,
                                 (0, 13, 15, 25))
    if (forced_regs[0] != 0xE41C or forced_regs[13] != idle_regs[13] or
            forced_regs[15] != 0x444410 or forced_regs[25] & 0x1FF):
        raise RuntimeError("dispatcher was not entered in idle Thread mode")
    listener_flash = output / "listener.flash"
    listener_flash.write_bytes(source)
    listener_report = run(output / "listener.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(listener_flash), "--load-state",
                          str(forced_state), "--keys", "wait=100", "--break",
                          "00481738", "--max-cycles", "10000000")
    screen_flash = output / "screen.flash"
    screen_flash.write_bytes(source)
    screen = output / "screen.png"
    screen_report = run(output / "screen.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(screen_flash), "--load-state",
                        str(forced_state), "--keys", "wait=100", "--max-cycles",
                        "10000000", "--screenshot", str(screen))
    if ("stop: breakpoint" in listener_report or
            "resets: 1 " not in screen_report or
            digest(screen.read_bytes()) != SCREENS["cleared"] or
            any(flash.read_bytes()[PROTECTED] != source[PROTECTED]
                for flash in (forced_flash, listener_flash, screen_flash))):
        raise RuntimeError("idle-thread dispatch unexpectedly reached listener or changed flash")
    result = {
        "scope": "disposable consumed-marker guest; debugger Thread-mode negative control",
        "source_sha256": SOURCE_SHA256,
        "idle_task_sp": f"0x{idle_regs[13]:08x}",
        "real_enter_task_sp": f"0x{input_regs[13]:08x}",
        "both_thread_mode_ipsr": 0,
        "no_key_input_task_instructions_in_5m_cycles": 0,
        "idle_thread_forced_dispatch_reached_listener": False,
        "idle_thread_forced_dispatch_second_reset": False,
        "idle_thread_forced_dispatch_screen": "RAM Cleared / PRESS ANY KEY",
        "consumed_marker_and_protected_flash_preserved": True,
        "safe_task_callback_identified": False,
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
