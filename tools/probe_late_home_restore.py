"""Test whether Home's icon callback can restore DYCTRL after cold boot.

This patches a disposable GCFIXC emulator flash image. It is not an installer.
"""

from __future__ import annotations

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
DEFINES = ("EVO_NAME_WORD0=0xe818e803u",
           "EVO_NAME_WORD1=0xe813e802u",
           "EVO_NAME_WORD2=0xe80be811u",
           "EVO_RECORD_LENGTH=1841u")


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="late-home-restore-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    original = flash.read_bytes()
    archive = entries(original)
    hooks = [item for item in archive if item.length == 6144 and
             item.status == 255 and
             original[16 + item.data + 20:16 + item.data + 28] ==
             b"GCFIXC\0\0"]
    controllers = [item for item in archive if item.name == "DYCTRL" and item.status == 255]
    if len(hooks) != 1 or hooks[0].length != 6144 or len(controllers) != 1 or \
            controllers[0].length != 1841:
        raise RuntimeError("fixture lacks GCFIXC and archived DYCTRL")
    hook, controller = hooks[0], controllers[0]
    restore, _ = compile_payload(ROOT / "payload/archive_restore_named.c",
                                 output / "native-restore", DEFINES)
    # Extend only this disposable record. Its normal 6,144-byte layout has no
    # vacant 392-byte slot; moving its data down leaves a new 512-byte tail.
    extended_data = hook.data - 512
    if original[16 + extended_data:16 + hook.data] != b"\xff" * 512:
        raise RuntimeError("extension target is not erased")
    code_address = extended_data + 6144
    provider, _ = compile_payload(
        ROOT / "payload/archive_gc_icon_provider.S", output / "native-provider",
        ("EVO_GC_RUNNER=1", "EVO_HOVER_CORNER=0x182d",
         "EVO_HOVER_SELECTED=0x07ff", "EVO_HOVER_IDLE=0x035a",
         "EVO_HOVER_PALETTE_OFFSET=12",
         f"EVO_RESTORE_PROVIDER_CODE=0x{code_address + 1:08x}"))
    if len(provider) != 172 or len(restore) > 512:
        raise RuntimeError("callback or restore code does not fit its slot")
    patched = bytearray(original)
    patched[16 + extended_data:16 + hook.header] = b"\xff" * 6656
    patched[16 + extended_data:16 + extended_data + 6144] = \
        original[16 + hook.data:16 + hook.header]
    struct.pack_into("<I", patched, 16 + hook.header + 16, 6656)
    patched[16 + code_address:16 + code_address + len(restore)] = restore
    provider_address = extended_data + 5760
    patched[16 + provider_address:16 + provider_address + len(provider)] = provider
    flash.write_bytes(patched)
    before = bytes(patched)
    control_flash = output / "control.flash"
    control_flash.write_bytes(before)
    control_state = output / "control.state"
    control_report = run(output / "control.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(control_flash), "--keys",
                         "wait=300", "--max-cycles", "700000000",
                         "--save-state", str(control_state))
    control_marker = int.from_bytes(read_ram(
        cli, bundle, control_flash, control_state,
        {"marker": (0x2014065c, 4)})["marker"], "little")
    control_after = control_flash.read_bytes()
    if ("resets: 0 " not in control_report or
            control_after[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000] or control_marker != 0):
        changed = [at for at in range(0x380000, 0x1000000)
                   if control_after[16 + at] != before[16 + at]]
        raise RuntimeError(f"initial Home control changed: {changed[:10]}, "
                           f"marker={control_marker}, report={control_report}")
    state = output / "boot.state"
    screen = output / "boot.png"
    report = run(output / "boot.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys",
                 "wait=2500 down down down down wait=300",
                 "--max-cycles", "700000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    changes = [at for at in range(0x380000, 0x1000000)
               if before[16 + at] != after[16 + at]]
    ram = read_ram(cli, bundle, flash, state,
                   {"marker": (0x2014065c, 4),
                    "checkpoint": (0x20140658, 4)})
    marker = int.from_bytes(ram["marker"], "little")
    checkpoint = int.from_bytes(ram["checkpoint"], "little")
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/inf/res?name=directory", "--usb-out", str(directory))
    listing = cbor2.loads(directory.read_bytes())["data"]
    in_ram = [item for item in listing if item.get("dispName") == b"DYCTRL" and
              item.get("mem") is False]
    if ("resets: 0 " not in report or
            changes != [controller.header + 4] or marker != 0x55 or
            checkpoint != 0x02002e0f or len(in_ram) != 1):
        raise RuntimeError("late Home callback did not restore only DYCTRL")
    summary = {"guest_report": report.strip(),
               "restore_code_address": f"0x{code_address:08x}",
               "controller_status_address": f"0x{controller.header + 4:08x}",
               "changed_flash_addresses": [f"0x{at:08x}" for at in changes],
               "callback_result_word": f"0x{marker:08x}",
               "checkpoint_tag": f"0x{checkpoint:08x}",
               "controller_in_ram_directory": True,
               "initial_home_control_unchanged": True,
               "screen": str(screen), "evidence_dir": str(output),
               "scope": "host-patched disposable emulator fixture only"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
