"""Run archived GC data modules through a small RAM trampoline in emulator."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_gc_boot_record import build as build_record
from validate_archive_chain import host_chain
from validate_archive_wrap import KEYS, run


CONTROL = """# Emulator-only sequencing control; never send to hardware.
def run(entry, view, write32):
    import gc
    import sys
    payload = None
    old_module = None
    old_name = ''
    for index in range(24):
        name = 'DYSTG' + str(index)
        module = __import__(name)
        next_payload = bytearray(module.PAYLOAD)
        write32(view, 12, id(next_payload))
        payload = next_payload
        if old_module is not None:
            del sys.modules[old_name]
            old_module = None
            gc.collect()
        result = entry()
        if result != 42:
            print('STOP', index, result)
            return
        old_module = module
        old_name = name
    print('DONE', 24)
"""

CONTROL_FULL = (CONTROL.replace("range(24)", "range(25)")
                .replace("name = 'DYSTG' + str(index)",
                         "name = 'DYFIN' if index == 24 else 'DYSTG' + str(index)")
                .replace("print('DONE', 24)", "print('DONE', 25)"))

CONTROL_RESET = CONTROL_FULL.replace(
    "    print('DONE', 25)",
    """    print('DONE', 25)
    reset_module = __import__('DYRESET')
    reset_payload = bytearray(reset_module.PAYLOAD)
    write32(view, 12, id(reset_payload))
    del sys.modules[old_name]
    old_module = None
    gc.collect()
    result = entry()
    print('RESET_RETURNED', result)""")


CONTROL_RESUMABLE = """# Emulator-only resumable sequencing control; never send to hardware.
def run(entry, view, write32, stop_after=-1):
    import gc
    import sys
    module = __import__('DYFIN')
    payload = bytearray(module.PAYLOAD)
    write32(view, 12, id(payload))
    result = entry()
    if result != 42 and result != 45:
        print('STOP', 'preflight', result)
        return
    old_module = module
    old_name = 'DYFIN'
    if result == 45:
        for index in range(24):
            name = 'DYSTG' + str(index)
            module = __import__(name)
            next_payload = bytearray(module.PAYLOAD)
            write32(view, 12, id(next_payload))
            payload = next_payload
            del sys.modules[old_name]
            old_module = None
            gc.collect()
            result = entry()
            if result != 42:
                print('STOP', index, result)
                return
            old_module = module
            old_name = name
            if index == stop_after:
                print('PAUSED', index)
                return
        module = __import__('DYFIN')
        next_payload = bytearray(module.PAYLOAD)
        write32(view, 12, id(next_payload))
        payload = next_payload
        del sys.modules[old_name]
        old_module = None
        gc.collect()
        result = entry()
        if result != 42:
            print('STOP', 'finalize', result)
            return
        old_module = module
        old_name = 'DYFIN'
    print('DONE', 25)
    reset_module = __import__('DYRESET')
    reset_payload = bytearray(reset_module.PAYLOAD)
    write32(view, 12, id(reset_payload))
    del sys.modules[old_name]
    old_module = None
    gc.collect()
    result = entry()
    print('RESET_RETURNED', result)
"""


def self_provision_control() -> str:
    """Append the checkpoint through an archived module before the data pass."""
    first = "    module = __import__('DYFIN')"
    preflight = """    checkpoint_module = __import__('DYCKP')
    checkpoint_payload = bytearray(checkpoint_module.PAYLOAD)
    write32(view, 12, id(checkpoint_payload))
    checkpoint_result = entry()
    if checkpoint_result != 42 and checkpoint_result != 43:
        print('STOP', 'checkpoint', checkpoint_result)
        return
"""
    after_swap = "    write32(view, 12, id(payload))\n    result = entry()"
    cleanup = """    write32(view, 12, id(payload))
    del sys.modules['DYCKP']
    checkpoint_module = None
    checkpoint_payload = None
    gc.collect()
    result = entry()"""
    incomplete = "    if result != 42 and result != 45:"
    if (CONTROL_RESUMABLE.count(first) != 2 or
            CONTROL_RESUMABLE.count(after_swap) != 1 or
            CONTROL_RESUMABLE.count(incomplete) != 1):
        raise RuntimeError("resumable controller layout changed")
    return (CONTROL_RESUMABLE.replace(first, preflight + first, 1)
            .replace(after_swap, cleanup, 1)
            .replace(incomplete,
                     "    if result == 43:\n"
                     "        result = 42\n" + incomplete, 1)
            .replace("    print('RESET_RETURNED', result)",
                     "    if result == 43:\n"
                     "        print('ALREADY', 25)\n"
                     "    else:\n"
                     "        print('RESET_RETURNED', result)", 1))


def launcher_source() -> str:
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    if loader.count("    print('NATIVE', entry())") != 1:
        raise RuntimeError("native loader output changed")
    return ("# Emulator-only small RAM trampoline.\n" +
            loader.replace("__PAYLOAD_BYTES__", "b'\\x00'")
                  .replace("    print('NATIVE', entry())",
                           "    import DYCTRL\n    DYCTRL.run(entry, v, write32)"))


def resumable_launcher_source(stop_after: int = -1) -> str:
    if stop_after < -1 or stop_after >= 24:
        raise ValueError("stop_after must be -1 or a data stage index")
    return launcher_source().replace(
        "DYCTRL.run(entry, v, write32)",
        f"DYCTRL.run(entry, v, write32, {stop_after})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modules_flash", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-bootstrap-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.modules_flash, flash)
    if host_chain(flash.read_bytes())[:2] != (41, 39):
        raise RuntimeError("source lacks 24 archived modules")
    control = output / "DYCTRL.py"
    control.write_text(CONTROL, encoding="ascii")
    run(output / "control-send.txt", str(sender), str(bundle), str(flash),
        str(control), "DYCTRL", str(output / "control-sent.state"), "--archive")
    before = flash.read_bytes()
    chain = host_chain(before)
    if chain[:2] != (42, 40):
        raise RuntimeError("control module did not extend Archive")
    start = chain[2] - 6144
    if before[16 + start:16 + chain[2] + 44] != b"\xff" * (6144 + 44):
        raise RuntimeError("data phase target occupied")
    launcher = output / "DYRUN.py"
    launcher.write_text(launcher_source(), encoding="ascii")
    sent = output / "launcher-sent.state"
    run(output / "launcher-send.txt", str(sender), str(bundle), str(flash),
        str(launcher), "DYRUN", str(sent))
    sent_flash = flash.read_bytes()
    if sent_flash[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("RAM launcher transfer changed signed images or Archive")
    screen = output / "screen.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "1100000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    raw, _, _ = build_record(output / "record", runner=True, restore_15=True,
                             checkpoint_manifest=FIXTURE_MANIFEST)
    data = bytearray(raw)
    data[20:28] = b"GCFIXC\0\0"
    if ("resets: 0 " not in report or
            after[16 + start:16 + chain[2]] != data or
            before[16 + 0x380000:16 + start] !=
            after[16 + 0x380000:16 + start] or
            before[16 + chain[2]:16 + 0x1000000] !=
            after[16 + chain[2]:16 + 0x1000000]):
        raise RuntimeError("bootstrap did not install only the GC data")
    summary = {"archived_modules": 25,
               "ram_launcher_bytes": launcher.stat().st_size,
               "all_6144_data_bytes_match_gcfixc": True,
               "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
               "scope": "disposable emulator data phase only; no hardware installer",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
