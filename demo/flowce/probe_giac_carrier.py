"""Measure whether the guest can archive the linked ARM Giac code/rodata image.

This is a storage/transport probe. The image is not relocated or executed.
"""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)  # Avoid local inspect.py shadowing the standard library.

import hashlib
import json
import os
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
from pack_module import package
from validate_launcher_hook import check_firmware
from validate_shell import checked

BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
ELF = ROOT / ".build/flowce/phase3/phase3_eval.elf"
MPY = ROOT / ".build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe"
EMU = ROOT.parent / "ti84evo-emu"
FLASH_HEADER = 16


def main() -> None:
    check_firmware(BUNDLE)
    if not ELF.is_file() or not MPY.is_file():
        raise RuntimeError("build Phase 3 first: python demo/flowce/link_phase3.py --compile-all")
    out = pathlib.Path(tempfile.mkdtemp(prefix="giac-carrier-", dir=ROOT / ".build/flowce"))
    binary = out / "GIACTXT.bin"
    checked(["arm-none-eabi-objcopy", "-j", ".text", "-j", ".rodata",
             "-O", "binary", str(ELF), str(binary)], ROOT)
    payload = binary.read_bytes()
    if len(payload) < 1_000_000:
        raise RuntimeError(f"unexpected ARM Giac payload size: {len(payload)}")
    source = out / "GIACTXT.py"
    source.write_text("# Carrier is archived for native flash scanning; do not import it.\n",
                      encoding="ascii")
    module = out / "GIACTXT.8mp2"
    compiled = out / "GIACTXT.mpy"
    checked([str(MPY), "-mcache-lookup-bc", "-msmall-int-bits=31", "-s", "GIACTXT.py",
             "-o", str(compiled), str(source)], ROOT)
    # The guest archives the MPY bytes without importing this storage carrier.
    # Appending the native image keeps the executable bytes contiguous in flash.
    module.write_bytes(package("GIACTXT", compiled.read_bytes() + b"\0\0" + payload))
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], EMU, env)
    checked(["cargo", "build", "--release", "--bin", "send_native"], ROOT, env)
    cli = str(EMU / "target/release/evo-cli.exe")
    sender = str(EMU / "target/release/send_native.exe")
    flash = out / "calc.flash"
    checked([cli, "provision", str(BUNDLE), "--flash-file", str(flash)], ROOT)
    sent = out / "sent.state"
    report = checked([sender, str(BUNDLE), str(flash), str(module), str(sent)], ROOT)
    (out / "send.txt").write_text(report, encoding="utf-8")
    stored = flash.read_bytes()
    if not stored.startswith(b"EVOFLASH") or len(stored) < FLASH_HEADER + 16_777_216:
        raise RuntimeError("unexpected emulator flash format")
    array = stored[FLASH_HEADER:FLASH_HEADER + 16_777_216]
    first = array.find(payload)
    if first < 0 or array.find(payload, first + 1) >= 0:
        raise RuntimeError("contiguous ARM Giac image missing or duplicated after guest transfer")
    directory = out / "fresh-directory.cbor"
    checked([cli, "run", str(BUNDLE), "--flash-file", str(flash),
             "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
             "--usb-out", str(directory)], ROOT)
    if b"GIACTXT" not in directory.read_bytes():
        raise RuntimeError("ARM Giac Archive carrier not listed after fresh boot")
    retained = flash.read_bytes()[FLASH_HEADER:FLASH_HEADER + 16_777_216]
    if retained[first:first + len(payload)] != payload:
        raise RuntimeError("ARM Giac Archive carrier changed after fresh boot")
    result = {"flowce_elf": str(ELF), "code_rodata_bytes": len(payload),
              "code_rodata_sha256": hashlib.sha256(payload).hexdigest(),
              "module_bytes": module.stat().st_size,
              "module_sha256": hashlib.sha256(module.read_bytes()).hexdigest(),
              "image_flash_address": f"0x{first:08x}",
              "image_halfword_aligned": first % 2 == 0,
              "image_word_aligned": first % 4 == 0,
              "guest_usb_transfer": True,
              "fresh_boot_archive_retention": True, "native_execution": False,
              "physical_hardware": "untested", "evidence_dir": str(out)}
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
