"""Test automatic archived-controller restore from the boot-installed timer.

Disposable emulator experiment. Calling the OS restore function in SysTick is
not a validated calculator installation path.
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


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="tick-restore-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    original = flash.read_bytes()
    archive = entries(original)
    hooks = [item for item in archive if item.length == 6144 and
             item.status == 255 and
             original[16 + item.data + 20:16 + item.data + 28] ==
             b"GCFIXC\0\0"]
    controllers = [item for item in archive if item.name == "DYCTRL" and item.status == 255]
    if len(hooks) != 1 or len(controllers) != 1 or controllers[0].length != 1841:
        raise RuntimeError("fixture lacks GCFIXC and archived DYCTRL")
    hook, controller = hooks[0], controllers[0]
    new_length = 8192
    new_data = hook.header - new_length
    if original[16 + new_data:16 + hook.data] != b"\xff" * (new_length - 6144):
        raise RuntimeError("extension target is not erased")
    restore_address = new_data + 7000
    restore, _ = compile_payload(
        ROOT / "payload/archive_restore_named.c", output / "native-restore",
        ("EVO_NAME_WORD0=0xe818e803u", "EVO_NAME_WORD1=0xe813e802u",
         "EVO_NAME_WORD2=0xe80be811u", "EVO_RECORD_LENGTH=1841u"))
    tick, _ = compile_payload(
        ROOT / "payload/systick_home_tile.S", output / "native-tick",
        ("EVO_HOME_ICON_PROVIDER_RAM=0x20140634", "EVO_GC_REFRESH_INLINE=1",
         "EVO_GC_RUNNER=1", "EVO_HOME_RESTORE_15=1",
         f"EVO_RESTORE_TICK_CODE=0x{restore_address + 1:08x}"))
    record_build = ROOT / ".build/dynamic-gc-one-reset-cs0du82e/record-build"
    provider = (record_build / "provider/payload.bin").read_bytes()
    runner = (record_build / "runner/payload.bin").read_bytes()
    selector = (record_build / "selector/payload.bin").read_bytes()
    boot, _ = compile_payload(
        ROOT / "payload/archive_gc_boot.S", output / "native-boot",
        (f"EVO_GC_TICK_WORDS={len(tick) // 4}",
         f"EVO_GC_PROVIDER_WORDS={len(provider) // 4}",
         "EVO_GC_TITLE_OFFSET=6000", "EVO_GC_TICK_OFFSET=6144",
         "EVO_GC_PROVIDER_OFFSET=5760",
         f"EVO_GC_RUNNER_WORDS={len(runner) // 4}",
         "EVO_HOME_RESTORE_15=1",
         f"EVO_GC_SELECTOR_WORDS={len(selector) // 4}",
         "EVO_GC_SELECTOR_OFFSET=4096",
         "EVO_GC_SELECTOR_RAM=0x20170000"))
    if (len(tick) % 4 or len(tick) > 856 or len(restore) > 1192 or
            len(boot) > 1424):
        raise RuntimeError("timer restore code does not fit extended record")
    patched = bytearray(original)
    patched[16 + new_data:16 + hook.header] = b"\xff" * new_length
    patched[16 + new_data:16 + new_data + 6144] = \
        original[16 + hook.data:16 + hook.header]
    struct.pack_into("<I", patched, 16 + hook.header + 16, new_length)
    patched[16 + new_data + 112:16 + new_data + 112 + len(boot)] = boot
    patched[16 + new_data + 6144:16 + new_data + 6144 + len(tick)] = tick
    patched[16 + restore_address:16 + restore_address + len(restore)] = restore
    flash.write_bytes(patched)
    before = bytes(patched)
    state = output / "boot.state"
    screen = output / "boot.png"
    report = run(output / "boot.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "700000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    changes = [at for at in range(0x380000, 0x1000000)
               if before[16 + at] != after[16 + at]]
    ram = read_ram(cli, bundle, flash, state,
                   {"marker": (0x2014065c, 4),
                    "checkpoint": (0x20140658, 4),
                    "ticks": (0x20140500, 4)})
    marker = int.from_bytes(ram["marker"], "little")
    controller_in_ram = False
    if marker == 0x55:
        directory = output / "directory.cbor"
        run(output / "directory.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(state),
            "--usb-get", "hh01/inf/res?name=directory", "--usb-out", str(directory))
        listing = cbor2.loads(directory.read_bytes())["data"]
        controller_in_ram = any(item.get("dispName") == b"DYCTRL" and
                                item.get("mem") is False for item in listing)
    summary = {"guest_report": report.strip(),
               "tick_bytes": len(tick), "boot_bytes": len(boot),
               "restore_bytes": len(restore),
               "controller_status_address": f"0x{controller.header + 4:08x}",
               "changed_flash_addresses": [f"0x{at:08x}" for at in changes],
               "marker": f"0x{marker:08x}",
               "checkpoint": f"0x{int.from_bytes(ram['checkpoint'], 'little'):08x}",
               "ticks": int.from_bytes(ram["ticks"], "little"),
               "controller_in_ram": controller_in_ram,
               "screen": str(screen), "evidence_dir": str(output),
               "scope": "host-patched disposable emulator fixture only"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
