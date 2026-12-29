"""Probe a first-row Home callback as a safe-context recovery handoff.

This host-extends a disposable emulator Archive record. No calculator package
or signed OS image is changed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

import cbor2

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from probe_launcher_capacity import read_ram
from validate_archive_wrap import run


SOURCE = ROOT / ".build/dynamic-gc-one-reset-cs0du82e/working.flash"
PAUSED_SOURCE = ROOT / ".build/dynamic-gc-one-reset-1oedglj2/paused.flash"
FIRST_HOME_SHA256 = "a9e46fe62a7024878c4efe26ccd08f247e0ab0c06e2983e6d41504fce91b8e44"


def state_words(cli: Path, bundle: Path, flash: Path, state: Path) -> dict:
    ram = read_ram(cli, bundle, flash, state,
                   {"marker": (0x2014065c, 4),
                    "checkpoint": (0x20140658, 4),
                    "grid_callback": (0x200e638c, 4),
                    "source_callback": (0x200a73dc, 4),
                    "ticks": (0x20140500, 4)})
    return {key: int.from_bytes(value, "little") for key, value in ram.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paused", action="store_true",
                        help="use interrupted GCFIXB fixture with staged GCFIXC data")
    parser.add_argument("--relocation-only", action="store_true",
                        help="test the host Archive move without installing a handoff")
    parser.add_argument("--checkpoint-control", choices=("retired", "corrupt"),
                        help="on --paused, make the checkpoint unusable")
    parser.add_argument("--ram-copy", action="store_true",
                        help="copy restore and wrapper code to RAM on boot")
    args = parser.parse_args()
    if args.checkpoint_control and not args.paused:
        parser.error("--checkpoint-control requires --paused")
    if args.ram_copy and not args.paused:
        parser.error("--ram-copy currently requires --paused")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="first-tile-restore-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(PAUSED_SOURCE if args.paused else SOURCE, flash)
    original = flash.read_bytes()
    archive = entries(original)
    old_length = 4096 if args.paused else 6144
    hook_name = b"GCFIXB\0\0" if args.paused else b"GCFIXC\0\0"
    hooks = [item for item in archive if item.length == old_length and
             item.status == 255 and
             original[16 + item.data + 20:16 + item.data + 28] ==
             hook_name]
    controllers = [item for item in archive if item.name == "DYCTRL" and item.status == 255]
    if len(hooks) != 1 or len(controllers) != 1 or controllers[0].length != 1841:
        raise RuntimeError("fixture lacks boot hook and archived DYCTRL")
    hook, controller = hooks[0], controllers[0]
    new_length = 8192
    new_data = hook.header - new_length
    shift = new_length - old_length
    if args.paused:
        free_header = archive[-1].data - 44
        staged_start = free_header - 6144
        if original[16 + staged_start - shift:16 + staged_start] != b"\xff" * shift:
            raise RuntimeError("lower relocation target is not erased")
    elif original[16 + new_data:16 + hook.data] != b"\xff" * shift:
        raise RuntimeError("extension target is not erased")
    restore_offset, wrapper_offset, tick_offset = (
        (4096, 4552, 5000) if args.paused else (6144, 6600, 7000))
    restore_address, wrapper_address = new_data + restore_offset, new_data + wrapper_offset
    restore_entry = 0x20171001 if args.ram_copy else restore_address + 1
    wrapper_entry = 0x20171201 if args.ram_copy else wrapper_address + 1
    restore, _ = compile_payload(
        ROOT / "payload/archive_restore_named.c", output / "native-restore",
        ("EVO_NAME_WORD0=0xe818e803u", "EVO_NAME_WORD1=0xe813e802u",
         "EVO_NAME_WORD2=0xe80be811u", "EVO_RECORD_LENGTH=1841u"))
    wrapper, _ = compile_payload(
        ROOT / "payload/archive_restore_home_wrapper.c", output / "native-wrapper",
        (f"EVO_RESTORE_ENTRY=0x{restore_entry:08x}u",) +
        (("EVO_REQUIRED_CHECKPOINT=0x02002e0fu",) if args.paused else ()))
    tick, _ = compile_payload(
        ROOT / "payload/systick_home_tile.S", output / "native-tick",
        ("EVO_HOME_ICON_PROVIDER_RAM=0x20140634", "EVO_GC_REFRESH_INLINE=1",
         "EVO_GC_RUNNER=1", "EVO_HOME_RESTORE_15=1",
         f"EVO_HOME_FIRST_TILE_WRAPPER=0x{wrapper_entry:08x}"))
    record_build = ROOT / ".build/dynamic-gc-one-reset-cs0du82e/record-build"
    provider = (record_build / "provider/payload.bin").read_bytes()
    runner = (record_build / "runner/payload.bin").read_bytes()
    selector = (record_build / "selector/payload.bin").read_bytes()
    boot_defines = (f"EVO_GC_TICK_WORDS={len(tick) // 4}",
         f"EVO_GC_PROVIDER_WORDS={len(provider) // 4}",
         f"EVO_GC_TITLE_OFFSET={6900 if args.ram_copy else (720 if args.paused else 6000)}",
         f"EVO_GC_TICK_OFFSET={tick_offset}",
         f"EVO_GC_PROVIDER_OFFSET={1360 if args.paused else 5760}",
         f"EVO_GC_RUNNER_WORDS={len(runner) // 4}",
         "EVO_HOME_RESTORE_15=1")
    if selector:
        boot_defines += (f"EVO_GC_SELECTOR_WORDS={len(selector) // 4}",
                         f"EVO_GC_SELECTOR_OFFSET={5800 if args.paused else 4096}",
                         "EVO_GC_SELECTOR_RAM=0x20170000")
    else:
        boot_defines += ("EVO_GC_WIDE_OFFSETS=1",)
    if args.ram_copy:
        boot_defines += (
            f"EVO_GC_RECOVERY_RESTORE_OFFSET={restore_offset}",
            f"EVO_GC_RECOVERY_RESTORE_WORDS={len(restore) // 4}",
            "EVO_GC_RECOVERY_RESTORE_RAM=0x20171000",
            f"EVO_GC_RECOVERY_WRAPPER_OFFSET={wrapper_offset}",
            f"EVO_GC_RECOVERY_WRAPPER_WORDS={len(wrapper) // 4}",
            "EVO_GC_RECOVERY_WRAPPER_RAM=0x20171200")
    boot, _ = compile_payload(ROOT / "payload/archive_gc_boot.S",
                              output / "native-boot", boot_defines)
    if (restore_address % 4 or wrapper_address % 4 or tick_offset % 4 or
            (args.ram_copy and (len(restore) % 4 or len(wrapper) % 4)) or
            len(restore) > wrapper_offset - restore_offset or
            len(wrapper) > tick_offset - wrapper_offset or
            len(tick) > (5800 if args.paused else new_length) - tick_offset or
            len(selector) > new_length - (5800 if args.paused else 4096) or
            len(boot) > 1424):
        raise RuntimeError("late handoff code does not fit extended record")
    patched = bytearray(original)
    if args.paused:
        patched[16 + staged_start - shift:16 + hook.data - shift] = \
            original[16 + staged_start:16 + hook.data]
    patched[16 + new_data:16 + hook.header] = b"\xff" * new_length
    patched[16 + new_data:16 + new_data + old_length] = \
        original[16 + hook.data:16 + hook.header]
    struct.pack_into("<I", patched, 16 + hook.header + 16, new_length)
    if args.ram_copy:
        patched[16 + new_data + 6900:16 + new_data + 6909] = b"EvoColor\0"
    if not args.relocation_only:
        patched[16 + new_data + 112:16 + new_data + 112 + len(boot)] = boot
        patched[16 + restore_address:16 + restore_address + len(restore)] = restore
        patched[16 + wrapper_address:16 + wrapper_address + len(wrapper)] = wrapper
        patched[16 + new_data + tick_offset:16 + new_data + tick_offset + len(tick)] = tick
        if args.paused:
            patched[16 + new_data + 5800:16 + new_data + 5800 + len(selector)] = selector
    if args.checkpoint_control:
        checkpoints = [item for item in archive if item.name == "EVCKPA" and
                       item.status == 255]
        if len(checkpoints) != 1:
            raise RuntimeError("fixture lacks unique active checkpoint")
        checkpoint = checkpoints[0]
        if args.checkpoint_control == "retired":
            patched[16 + checkpoint.header - shift + 4] = 0
        else:
            patched[16 + checkpoint.data - shift + 40] ^= 1
    flash.write_bytes(patched)
    before = bytes(patched)
    expected_status_address = controllers[0].header - (shift if args.paused else 0) + 4
    if args.paused:
        relocated = entries(before)
        if (len(relocated) != len(archive) or
                relocated[-1].data - 44 != free_header - shift or
                not any(item.name == "DYCTRL" and
                        item.header + 4 == expected_status_address
                        for item in relocated)):
            raise RuntimeError("Archive chain did not relocate intact")
    first_state = output / "first.state"
    first_screen = output / "first.png"
    first_report = run(output / "first.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(flash), "--keys", "wait=300",
                       "--max-cycles", "700000000", "--save-state", str(first_state),
                       "--screenshot", str(first_screen))
    first_words = state_words(cli, bundle, flash, first_state)
    ram_copy_match = None
    if args.ram_copy and not args.relocation_only:
        code_ram = read_ram(cli, bundle, flash, first_state,
                            {"restore": (0x20171000, len(restore)),
                             "wrapper": (0x20171200, len(wrapper))})
        ram_copy_match = (code_ram["restore"] == restore and
                          code_ram["wrapper"] == wrapper)
    first_after = flash.read_bytes()
    second_state = output / "second.state"
    second_screen = output / "second.png"
    second_report = run(output / "second.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(flash), "--load-state", str(first_state),
                        "--keys", "right left wait=300",
                        "--max-cycles", "500000000", "--save-state", str(second_state),
                        "--screenshot", str(second_screen))
    second_words = state_words(cli, bundle, flash, second_state)
    after = flash.read_bytes()
    changes = [at for at in range(0x380000, 0x1000000)
               if before[16 + at] != after[16 + at]]
    should_restore = not args.relocation_only and not args.checkpoint_control
    expected_changes = [expected_status_address] if should_restore else []
    expected_marker = 0x55 if should_restore else 0
    expected_status = 0 if should_restore else 255
    in_ram = False
    if not args.relocation_only:
        directory = output / "directory.cbor"
        run(output / "directory.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(second_state),
            "--usb-get", "hh01/inf/res?name=directory",
            "--usb-out", str(directory))
        listing = cbor2.loads(directory.read_bytes())["data"]
        in_ram = any(item.get("dispName") == b"DYCTRL" and
                     item.get("mem") is False for item in listing)
    if ("resets: 0 " not in first_report or
            "resets: 0 " not in second_report or
            hashlib.sha256(first_screen.read_bytes()).hexdigest() !=
            FIRST_HOME_SHA256 or
            first_words["marker"] != expected_marker or
            second_words["marker"] != expected_marker or
            first_after[16 + expected_status_address] != expected_status or
            after[16 + expected_status_address] != expected_status or
            changes != expected_changes or
            in_ram != should_restore or
            (args.ram_copy and not args.relocation_only and not ram_copy_match) or
            (args.checkpoint_control and
             first_words["checkpoint"] == 0x02002e0f)):
        raise RuntimeError("first-Home recovery or relocation control failed")
    summary = {"code_bytes": {"restore": len(restore), "wrapper": len(wrapper),
                              "tick": len(tick), "boot": len(boot)},
               "expected_status_address": f"0x{expected_status_address:08x}",
               "first": {"report": first_report.strip(), "ram": first_words,
                         "controller_status": first_after[16 + expected_status_address],
                         "screen": str(first_screen)},
               "second": {"report": second_report.strip(), "ram": second_words,
                          "controller_status": after[16 + expected_status_address],
                          "screen": str(second_screen)},
               "changed_flash_addresses": [f"0x{at:08x}" for at in changes],
               "controller_in_ram_directory": in_ram,
               "interrupted_fixture": args.paused,
               "relocation_only": args.relocation_only,
               "checkpoint_control": args.checkpoint_control,
               "recovery_code_in_ram": ram_copy_match,
               "scope": "host-patched disposable emulator fixture only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
