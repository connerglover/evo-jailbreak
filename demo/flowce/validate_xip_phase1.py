"""Exercise a large archived Thumb callback through guest SmartPad dispatch.

This is an emulator-only Phase 1 probe. It discovers the module's actual flash
address after guest USB transfer; the address is never shipped as a constant.
"""

from __future__ import annotations

import pathlib
import sys

# The sibling inspect.py is a demo script; keep it from shadowing stdlib
# inspect when argparse imports dataclasses on Python 3.14.
if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from validate_launcher_hook import check_firmware, read_word
from validate_shell import checked
from build import bytes_literal

BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
EMU = ROOT.parent / "ti84evo-emu"
MPY = ROOT / ".build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe"
SOURCE = ROOT / "demo/flowce/xip_far_callback.S"
TEMPLATE = ROOT / "demo/flowce/xip_hook_template.S"
FLASH_BYTES = 16 << 20
FLASH_HEADER = 16  # evo-hw NvState: EVOFLASH, version, flash length


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size-kib", type=int, choices=(32, 128), default=128)
    parser.add_argument("--mpy-cross", type=pathlib.Path, default=MPY)
    args = parser.parse_args()
    mpy = args.mpy_cross.resolve()
    if not BUNDLE.is_file() or not EMU.is_dir() or not mpy.is_file():
        raise SystemExit("requires OS bundle, sibling emulator and .build/mpy-v5-env MPY v5")
    check_firmware(BUNDLE)
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], EMU, env)
    checked(["cargo", "build", "--release", "--bin", "evo-jailbreak",
             "--bin", "send_native"], ROOT, env)
    cli = str(EMU / "target/release/evo-cli.exe")
    native_sender = str(EMU / "target/release/send_native.exe")
    sender = str(EMU / "target/release/evo-jailbreak.exe")
    out = pathlib.Path(tempfile.mkdtemp(prefix="xip-phase1-", dir=ROOT / ".build/flowce"))
    # Build a far branch with its target 32 bytes below the requested extent.
    # The current app SDK's 32 KiB cap is a host policy; this raw carrier
    # experiment deliberately tests a larger archived image without importing
    # it into MicroPython's heap.
    size = args.size_kib << 10
    far_offset = size - 32
    asm = SOURCE.read_text(encoding="ascii").replace(
        ".space 0x7fdc, 0xa5", f".space 0x{far_offset - 4:x}, 0xa5")
    native_source = out / "xip_far_callback.S"
    native_source.write_text(asm, encoding="ascii")
    obj = out / "callback.o"
    binary = out / "callback.bin"
    checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-c",
             str(native_source), "-o", str(obj)], ROOT)
    if "There are no relocations in this file." not in checked(
            ["arm-none-eabi-readelf", "-r", str(obj)], ROOT):
        raise RuntimeError("archive callback has relocations")
    if not re.search(r"^00000000\s+T\s+evo_entry$", checked(
            ["arm-none-eabi-nm", "--defined-only", str(obj)], ROOT), re.MULTILINE):
        raise RuntimeError("archive entry is not at offset zero")
    checked(["arm-none-eabi-objcopy", "-j", ".text", "-O", "binary",
             str(obj), str(binary)], ROOT)
    code = binary.read_bytes()
    if len(code) != size - 10:
        raise RuntimeError(f"unexpected native image length: {len(code)}")
    base_flash = out / "base.flash"
    checked([cli, "provision", str(BUNDLE), "--flash-file", str(base_flash)], ROOT)
    selected = None
    for name in ("XIP LONG", "XIP LONG1", "XIP LONG12", "XIP LONG123"):
        package = out / f"trial-{len(name)}.8mp2"
        module_source = out / "EVAPP5.py"
        module_source.write_text(
            f"ABI=1\nNAME={name!r}\nDESC='PHASE ONE'\n"
            f"CODE={bytes_literal(code)}\nCHECK={sum(code) & 65535}\n",
            encoding="ascii",
        )
        checked([sys.executable, str(ROOT / "tools/pack_module.py"),
                 str(module_source), "--name", "EVAPP5",
                 "--mpy-cross", str(mpy), "--output", str(package)], ROOT)
        flash = out / "calc.flash"
        shutil.copyfile(base_flash, flash)
        checked([native_sender, str(BUNDLE), str(flash), str(package),
                 str(out / "module-sent.state")], ROOT)
        stored = flash.read_bytes()
        if not stored.startswith(b"EVOFLASH") or len(stored) < FLASH_HEADER + FLASH_BYTES:
            raise RuntimeError("unexpected emulator flash format")
        array = stored[FLASH_HEADER:FLASH_HEADER + FLASH_BYTES]
        at = array.find(code)
        if at < 0 or array.find(code, at + 1) >= 0:
            raise RuntimeError("archived native code missing or ambiguous")
        if at % 4 == 0:
            selected = (flash, package, at, name)
            break
    if selected is None:
        raise RuntimeError("no 4-byte aligned archived CODE location")
    flash, package, address, name = selected
    far = address + far_offset
    source = (TEMPLATE.read_text(encoding="ascii")
              .replace("__CODE_BASE__", f"0x{address:08x}")
              .replace("__CODE_POINTER__", f"0x{address | 1:08x}")
              .replace("__FIRST_WORD__", f"0x{int.from_bytes(code[:4], 'little'):08x}"))
    hook_asm = out / "xip_hook.S"
    hook_asm.write_text(source, encoding="ascii")
    program = out / "XIPLONG.py"
    checked([sys.executable, str(ROOT / "tools/build.py"), str(hook_asm),
             "--output", str(program)], ROOT)
    sent = out / "sent.state"
    checked([sender, str(BUNDLE), str(flash), str(program), "XIPLONG", str(sent)], ROOT)
    stored = flash.read_bytes()
    if stored[FLASH_HEADER + address:FLASH_HEADER + address + len(code)] != code:
        raise RuntimeError("Python transfer moved archived code")

    def step(label: str, previous: pathlib.Path, keys: str, cycles: int,
             trace_range: str | None = None) -> tuple[pathlib.Path, str]:
        state = out / f"{label}.state"
        command = [cli, "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(previous), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(state),
                   "--screenshot", str(out / f"{label}.png")]
        if trace_range:
            command += ["--trace-range", trace_range]
        report = checked(command, ROOT)
        (out / f"{label}.txt").write_text(report, encoding="utf-8")
        if "stop: cycle-limit" not in report or "resets: 0" not in report:
            raise RuntimeError(f"guest failed during {label}: {report[-600:]}")
        return state, report

    def word(state: pathlib.Path, address_: int) -> int:
        return read_word(cli, BUNDLE, flash, state, address_)[0]

    listing, _ = step("listing", sent,
                      "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed, report = step("install", listing, "enter wait=500", 180_000_000,
                             "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #85", report):
        raise RuntimeError("native installer did not return tagged 42")
    if (word(installed, 0x200A75E0), word(installed, 0x2009C7AC)) != (
            0x2009C7A0, address | 1):
        raise RuntimeError("SmartPad event pointer did not target archived code")
    prompt, _ = step("quit-prompt", installed, "on wait=300", 120_000_000)
    home, _ = step("home", prompt, "enter wait=300", 120_000_000)
    pad, report = step("smartpad", home,
                       "down down down right right enter wait=300", 300_000_000,
                       f"{address:08x}..{address + len(code):08x}")
    if (f"N {address:08x}: b.w 0x{far:x}" not in report or
            f"N {far:08x}: movw r2, #0xc798" not in report or
            word(pad, 0x2009C798) != 97):
        raise RuntimeError("far-end native callback did not execute from flash")
    cold_flash = out / "cold.flash"
    shutil.copyfile(flash, cold_flash)
    cold = out / "cold.state"
    report = checked([cli, "run", str(BUNDLE), "--flash-file", str(cold_flash),
                      "--keys", "on wait=500", "--max-cycles", "900000000",
                      "--save-state", str(cold), "--screenshot", str(out / "cold.png")], ROOT)
    if "resets: 0" not in report:
        raise RuntimeError("fresh emulator boot reset")
    if read_word(cli, BUNDLE, cold_flash, cold, 0x200A75E0)[0] != 0x00674390:
        raise RuntimeError("RAM hook unexpectedly persisted across fresh boot")
    if cold_flash.read_bytes()[FLASH_HEADER + address:FLASH_HEADER + address + len(code)] != code:
        raise RuntimeError("archived code did not persist across fresh boot")
    left, _ = step("leave", pad, "yequ wait=300", 120_000_000)
    listing, _ = step("listing-again", left,
                      "right right right down down enter wait=300", 300_000_000)
    cleanup, report = step("cleanup", listing, "enter wait=500", 180_000_000,
                           "20000000..20180000")
    if not re.search(r"N 20[0-9a-f]{6}: movs r0, #195", report):
        raise RuntimeError("cleanup did not return tagged 97")
    if (word(cleanup, 0x200A75E0), word(cleanup, 0x2009C7A0)) != (0x00674390, 0):
        raise RuntimeError("SmartPad record was not restored")
    print(f"verified {len(code)} archived bytes at 0x{address:08x}, far callback "
          f"0x{far:08x}, fresh boot and cleanup; carrier {name!r}; evidence: {out}")
    print(f"native SHA-256 {hashlib.sha256(code).hexdigest()}")
    print(f"carrier SHA-256 {hashlib.sha256(package.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
