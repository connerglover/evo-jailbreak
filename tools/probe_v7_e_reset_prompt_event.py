"""Trace the post-reset acknowledgement on a disposable one-use guest.

This only copies saved emulator flash and state. It does not synthesize an OS
event or write a hook. A debugger breakpoint identifies the Enter event token.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_resident_reset_once import NAME
from validate_archive_wrap import HOME_SHA256, run
from validate_ram_reset_menu import SCREENS
from archive_checkpoint_scan import entries
from probe_launcher_capacity import read_ram
from trace_boot_validation import read_registers


SOURCE = ROOT / ".build/v7-E-reset-once-n9_7zfxa/working.flash"
STATE = ROOT / ".build/v7-E-reset-once-n9_7zfxa/positive-run.state"
SOURCE_SHA256 = "2b6e15a4a2699b5b06e13983345d4c4f7af194fdd958de11a69a027982f8c638"
PROTECTED = slice(16 + 0x380000, 16 + 0x1000000)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> dict:
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256 or not STATE.is_file():
        raise RuntimeError("saved consumed-marker guest fixture differs")
    marker = [item for item in entries(source)
              if item.name == NAME and item.status == 255]
    if len(marker) != 1 or b"# EVRST reset once 0" not in source[
            16 + marker[0].data:16 + marker[0].header]:
        raise RuntimeError("source lacks one consumed active EVRST record")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-E-prompt-route-", dir=ROOT / ".build"))

    def trial(label: str, keys: str, cycles: int, *, watch: str = "") -> tuple[str, Path]:
        flash = output / f"{label}.flash"
        shutil.copyfile(SOURCE, flash)
        state = output / f"{label}.state"
        args = [str(cli), "run", str(bundle), "--flash-file", str(flash),
                "--load-state", str(STATE), "--keys", keys, "--max-cycles",
                str(cycles), "--save-state", str(state)]
        if watch:
            args += ["--watch-write", watch]
        else:
            args += ["--screenshot", str(output / f"{label}.png")]
        report = run(output / f"{label}.txt", *args)
        if flash.read_bytes()[PROTECTED] != source[PROTECTED]:
            raise RuntimeError(f"{label} altered protected flash")
        return report, state

    idle, idle_state = trial("idle", "wait=3000", 800000000)
    enter, enter_state = trial("enter", "enter wait=300", 300000000)
    watched, _ = trial("input-watch", "enter wait=300", 300000000,
                       watch="200ca7d2")
    no_key_watch, _ = trial("no-key-watch", "wait=300", 300000000,
                            watch="200ca7d2")
    if (digest((output / "idle.png").read_bytes()) != SCREENS["cleared"] or
            digest((output / "enter.png").read_bytes()) != HOME_SHA256 or
            "stop: watchpoint pc=0x0039f65e" not in watched or
            "stop: watchpoint" in no_key_watch or
            "resets: 1 " not in idle or "resets: 1 " not in enter):
        raise RuntimeError("prompt/no-key/Enter controls differ")

    event_flash = output / "event.flash"
    shutil.copyfile(SOURCE, event_flash)
    event_state = output / "event.state"
    event = run(output / "event.txt", str(cli), "run", str(bundle),
                "--flash-file", str(event_flash), "--load-state", str(STATE),
                "--keys", "enter wait=300", "--break", "00444410",
                "--max-cycles", "300000000", "--save-state", str(event_state))
    registers = read_registers(cli, bundle, event_flash, event_state, (0, 15))
    if ("stop: breakpoint pc=0x00444410" not in event or
            registers != {0: 0xE41C, 15: 0x444410} or
            event_flash.read_bytes()[PROTECTED] != source[PROTECTED]):
        raise RuntimeError("Enter event dispatcher token differs")
    listener_flash = output / "listener.flash"
    shutil.copyfile(SOURCE, listener_flash)
    listener_state = output / "listener.state"
    listener_report = run(output / "listener.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(listener_flash), "--load-state",
                          str(STATE), "--keys", "enter wait=300", "--break",
                          "00481738", "--max-cycles", "300000000",
                          "--save-state", str(listener_state))
    listener_regs = read_registers(cli, bundle, listener_flash, listener_state,
                                   (0, 15))
    message = read_ram(cli, bundle, listener_flash, listener_state,
                       {"event": (listener_regs[0], 8)})["event"]
    silent_flash = output / "listener-idle.flash"
    shutil.copyfile(SOURCE, silent_flash)
    silent_report = run(output / "listener-idle.txt", str(cli), "run",
                        str(bundle), "--flash-file", str(silent_flash),
                        "--load-state", str(STATE), "--keys", "wait=300",
                        "--break", "00481738", "--max-cycles", "300000000")
    if ("stop: breakpoint pc=0x00481738" not in listener_report or
            listener_regs[15] != 0x481738 or message[4:6] != b"\x1c\xe4" or
            "stop: breakpoint" in silent_report or
            listener_flash.read_bytes()[PROTECTED] != source[PROTECTED] or
            silent_flash.read_bytes()[PROTECTED] != source[PROTECTED]):
        raise RuntimeError("Enter listener or no-key control differs")
    idle_ram = read_ram(cli, bundle, output / "idle.flash", idle_state,
                        {"selector": (0x20140658, 4), "tick": (0x20140500, 4),
                         "vector": (0xE000ED08, 4)})
    entered_ram = read_ram(cli, bundle, output / "enter.flash", enter_state,
                           {"selector": (0x20140658, 4), "tick": (0x20140500, 4),
                            "vector": (0xE000ED08, 4)})
    selector = int.from_bytes(idle_ram["selector"], "little")
    ticks = [int.from_bytes(value["tick"], "little")
             for value in (idle_ram, entered_ram)]
    vectors = [int.from_bytes(value["vector"], "little")
               for value in (idle_ram, entered_ram)]
    if (selector != 0x02002E0F or
            int.from_bytes(entered_ram["selector"], "little") != selector or
            ticks[0] == 0 or ticks[1] == 0 or
            vectors != [0x20140000, 0x20140000]):
        raise RuntimeError("resident hook/checkpoint did not remain active at prompt")
    result = {
        "scope": "read-only disposable guest; consumed one-use marker; no physical USB",
        "source_sha256": SOURCE_SHA256,
        "idle_3s_screen": "RAM Cleared / PRESS ANY KEY",
        "enter_screen": "Home",
        "input_write_pc": "0x0039f65e",
        "event_dispatch_pc": "0x00444410",
        "enter_event_token": "0xe41c",
        "observed_ui_listener_pc": "0x00481738",
        "listener_message_token": "0xe41c",
        "no_key_listener_silent": True,
        "resident_selector_tag": f"0x{selector:08x}",
        "resident_tick_count_idle": ticks[0],
        "resident_tick_count_entered": ticks[1],
        "vector_table": "0x20140000",
        "protected_flash_unchanged": True,
        "safe_callable_prompt_handler_identified": False,
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
