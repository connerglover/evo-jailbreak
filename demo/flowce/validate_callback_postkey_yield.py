"""Isolate the first-key callback reload by yielding immediately after GetKey."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools"))

from PIL import Image
from pack_module import package

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol

EMU = ROOT.parent / "ti84evo-emu/target/release"
SENDER = EMU / "evo-jailbreak.exe"
NATIVE_SENDER = EMU / "send_native.exe"
SLOT = 0x200a75e0
RAM_CLEARED_PIXELS = "a6d16cf3fd0e20d6cd648ad11b55623c130a09d1ff4a695167fa1f448bdcdc6b"


def thumb_bl(site: int, target: int) -> bytes:
    displacement = target - site - 4
    if displacement & 1 or not -(1 << 24) <= displacement < (1 << 24):
        raise ValueError("Thumb BL target is out of range or misaligned")
    value = displacement & 0x01ffffff
    sign = (value >> 24) & 1
    i1 = (value >> 23) & 1
    i2 = (value >> 22) & 1
    j1 = 1 ^ i1 ^ sign
    j2 = 1 ^ i2 ^ sign
    first = 0xf000 | (sign << 10) | ((value >> 12) & 0x3ff)
    second = 0xd000 | (j1 << 13) | (j2 << 11) | ((value >> 1) & 0x7ff)
    return first.to_bytes(2, "little") + second.to_bytes(2, "little")


def word(out: pathlib.Path, state: pathlib.Path, flash: pathlib.Path,
         address: int, label: str) -> int:
    return int.from_bytes(dump_state(state, flash, address, address + 4,
                                     out / f"{label}.bin"), "little")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path,
                        help="output of probe_phase3_guest.py --main-key")
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/callback-postkey-yield")
    args = parser.parse_args()
    source = args.run_dir.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    startup = json.loads((source / "startup-summary.json").read_text())
    if startup.get("direct_poll") or startup.get("linked_address") != "0x00e65320":
        raise RuntimeError("requires the address-fixed callback image")
    elf = source / "attempt-1.elf"
    image = (source / "attempt-1.bin").read_bytes()
    original_module = (source / "attempt-1-pad-4-2.8mp2").read_bytes()
    mpy = (source / "GIACTXT.mpy").read_bytes()
    if package("GIACTXT", mpy + bytes(2) + image + bytes(2)) != original_module:
        raise RuntimeError("source carrier does not match the guest-delivered image")
    base = symbol(elf, "evo_entry")
    restore = symbol(elf, "_Z15restore_sessionPKc")
    get_key = symbol(elf, "GetKey")
    yield_at = symbol(elf, "evo_input_yield")
    if (base, restore, get_key, yield_at) != (0xe65320, 0xe9b694, 0xec16ac, 0xec1260):
        raise RuntimeError("callback image symbols differ from the reviewed patch")
    # The port's focus_invalidate() is an empty function. Replace only its
    # call, retaining the two instructions that clear focus_hold after GetKey.
    call = restore + 0x80
    offset = call - base
    old = bytes.fromhex("e5 f7 7c fe")
    replacement = thumb_bl(call, yield_at)
    if (image[offset - 4:offset] != bytes.fromhex("00 23 33 70") or
            image[offset:offset + 4] != old):
        raise RuntimeError("post-GetKey instruction or Thumb BL encoding changed")
    modified = bytearray(image)
    modified[offset:offset + 4] = replacement
    modified = bytes(modified)
    module = out / "GIACTXT.8mp2"
    module.write_bytes(package("GIACTXT", mpy + bytes(2) + modified + bytes(2)))
    installer = source / "XIPLONG.py"
    if not installer.is_file():
        raise RuntimeError("original guest installer is required")

    flash = out / "yield.flash"
    flash.unlink(missing_ok=True)
    checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)],
            out / "provision.log")
    checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(module),
             str(out / "module.state")], out / "module.log")
    sent = out / "sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(installer), "XIPLONG",
             str(sent)], out / "python.log")
    archive = flash.read_bytes()[16:].find(modified)
    if archive != base or flash.read_bytes()[16:].find(modified, archive + 1) >= 0:
        raise RuntimeError("patched native image was not transferred at its linked address")
    listing = guest(out, "yield-listing", flash, sent,
                    "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed = guest(out, "yield-installed", flash, listing,
                      "enter wait=500", 180_000_000)
    if (word(out, installed, flash, SLOT, "installed-slot") != 0x2009c7a0 or
            word(out, installed, flash, 0x2009c7ac, "installed-pointer") != base | 1):
        raise RuntimeError("patched callback was not installed")
    prompt = guest(out, "yield-prompt", flash, installed, "on wait=300", 120_000_000)
    home = guest(out, "yield-home", flash, prompt, "enter wait=300", 120_000_000)
    splash = guest(out, "yield-splash", flash, home,
                   "down down down right right enter wait=500", 450_000_000)
    if word(out, splash, flash, SLOT, "splash-slot") != 0x2009c7a0:
        raise RuntimeError("callback did not survive initial splash")
    first = guest(out, "yield-first", flash, splash, "1 wait=300", 300_000_000)
    first_slot = word(out, first, flash, SLOT, "first-slot")
    first_yields = word(out, first, flash, symbol(elf, "evo_ce_input_yields"), "first-yields")
    first_returns = word(out, first, flash, symbol(elf, "evo_input_returns"), "first-returns")
    shutil.copyfile(flash, out / "first-key.flash")
    second = guest(out, "yield-second", flash, first, "2 wait=300", 300_000_000)
    second_slot = word(out, second, flash, SLOT, "second-slot")
    second_yields = word(out, second, flash, symbol(elf, "evo_ce_input_yields"), "second-yields")
    second_returns = word(out, second, flash, symbol(elf, "evo_input_returns"), "second-returns")
    if ((first_slot, first_yields, first_returns) != (0x2009c7a0, 2, 1) or
            (second_slot, second_yields, second_returns) != (0x00674390, 0, 0)):
        raise RuntimeError("post-key yield diagnostic outcome changed")
    with Image.open(out / "archive-xip-yield-second.png") as screen:
        second_pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    if second_pixels != RAM_CLEARED_PIXELS:
        raise RuntimeError(f"second-key RAM Cleared screen changed: {second_pixels}")
    if "resets: 0 (" not in (out / "archive-xip-yield-second.log").read_text():
        raise RuntimeError("second-key AIRCR reset count changed")
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "source_image_sha256": hashlib.sha256(image).hexdigest(),
        "patched_image_sha256": hashlib.sha256(modified).hexdigest(),
        "patch_linked_address": f"0x{call:08x}",
        "patch_archive_address": f"0x{archive + offset:08x}",
        "replaced_call": "focus_invalidate() (empty port function)",
        "focus_hold_clear_preserved": True,
        "old_thumb_bytes": old.hex(),
        "new_thumb_bytes": replacement.hex(),
        "first_key": "1",
        "first_key_callback_slot": f"0x{first_slot:08x}",
        "first_key_yield_count": first_yields,
        "first_key_callback_returns": first_returns,
        "second_key": "2",
        "second_key_callback_slot": f"0x{second_slot:08x}",
        "second_key_yield_count": second_yields,
        "second_key_callback_returns": second_returns,
        "second_key_screen": "RAM Cleared (reviewed RGB pixels)",
        "second_key_rgb_sha256": second_pixels,
        "aircr_system_reset_count_in_guest_log": 0,
        "callback_survived_two_keys": False,
    }
    (out / "verify.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
