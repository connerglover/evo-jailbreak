"""Bounded disposable guest trial for prompt-to-EVOP auto launch.

The hook is host-seeded into copied flash. This does not validate installer
transfer stages or any physical calculator path.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import HOME_SHA256, run
from validate_ram_reset_menu import SCREENS
from PIL import Image


PACKAGE = ROOT / ".build/v7-auto-evop-candidate-c"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
HOOK_SHA256 = "f1c9f807c6237e9077450b31486a9b462b0f1a1b3ee00c23eca8c4ac2dcc2bf8"
CARRIER_SHA256 = "7a520c0ab30e29fd26240dfc66a65a8be34da6218040dd82d2774eed4c499997"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def marker(image: bytes) -> tuple[int, int]:
    found = [item for item in entries(image)
             if item.status == 255 and item.name == "EVRST"]
    if len(found) != 1 or found[0].length != 56:
        raise RuntimeError("unique EVRST missing")
    return found[0].data + 49, image[16 + found[0].data + 49]


def screen(output: Path, label: str, cli: Path, bundle: Path,
           flash: Path, keys: str, cycles: int, previous: str | None,
           resets: int) -> str:
    args = [str(cli), "run", str(bundle), "--flash-file", str(flash)]
    if previous:
        args += ["--load-state", str(output / f"{previous}.state")]
    args += ["--keys", keys, "--max-cycles", str(cycles),
             "--save-state", str(output / f"{label}.state"),
             "--screenshot", str(output / f"{label}.png")]
    report = run(output / f"{label}.txt", *args)
    if f"resets: {resets} " not in report:
        raise RuntimeError(f"{label}: unexpected reset: {report[-300:]}")
    return sha((output / f"{label}.png").read_bytes())


def main() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--leave-marker-unconsumed", action="store_true")
    args = parser.parse_args()
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256 or marker(source)[1] != ord("1"):
        raise RuntimeError("pinned source changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-auto-evop-boot-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    image = bytearray(source)
    active = {item.name: item for item in entries(source)
              if item.status == 255 and item.name in ("GCFIXC", "EVRST")}
    old, evrst = active["GCFIXC"], active["EVRST"]
    if old.length != 6144 or evrst.length != 56:
        raise RuntimeError("old hook or marker differs")
    new_data = (PACKAGE / "GCFIXC.data.bin").read_bytes()
    new_header = (PACKAGE / "GCFIXC.header.bin").read_bytes()
    if len(new_data) != 7168 or sha(new_data) != HOOK_SHA256:
        raise RuntimeError("source-built hook changed")
    start = evrst.data - 44 - len(new_data)
    if image[16 + start:16 + evrst.data] != b"\xff" * (len(new_data) + 44):
        raise RuntimeError("target not erased")
    image[16 + start:16 + start + len(new_data)] = new_data
    image[16 + evrst.data - 44:16 + evrst.data] = new_header
    image[16 + old.header + 4] = 0
    # The separate one-use resident request normally clears this bit before
    # Reset RAM. Seed that exact one-bit transition for this bounded trial.
    if not args.leave_marker_unconsumed:
        image[16 + evrst.data + 49] = ord("0")
    flash.write_bytes(image)
    replaced = flash.read_bytes()
    hooks = [item for item in entries(replaced)
             if item.name == "GCFIXC" and item.status == 255]
    if len(hooks) != 1 or hooks[0].length != 7168 or replaced[SIGNED] != source[SIGNED]:
        raise RuntimeError("host-seeded hook invalid")
    carrier = PACKAGE / "EVCOMP.py"
    if sha(carrier.read_bytes()) != CARRIER_SHA256:
        raise RuntimeError("source-built carrier changed")
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "EVCOMP", str(output / "sent.state"), "--archive")
    sent = flash.read_bytes()
    expected_before = ord("1") if args.leave_marker_unconsumed else ord("0")
    if marker(sent)[1] != expected_before or sent[SIGNED] != source[SIGNED]:
        raise RuntimeError("guest transfer changed protected data")
    (output / "sent.flash").write_bytes(sent)
    carriers = [item for item in entries(sent)
                if item.name == "EVCOMP" and item.status == 255]
    if len(carriers) != 1 or carriers[0].length != 1340:
        raise RuntimeError("carrier record not unique or wrong size")
    steps = (
        ("memory", "wait=2500 2nd toggle wait=500", 850000000, None, 0),
        ("reset_menu", "7 wait=500", 300000000, "memory", 0),
        ("confirm", "1 wait=500", 300000000, "reset_menu", 0),
        ("cleared", "2 wait=1000", 600000000, "confirm", 1),
        ("auto", "wait=3000", 800000000, "cleared", 1),
    )
    pixels = {}
    for name, keys, cycles, previous, resets in steps:
        pixels[name] = screen(output, name, cli, bundle, flash,
                              keys, cycles, previous, resets)
        if name in SCREENS and name != "cleared" and pixels[name] != SCREENS[name]:
            raise RuntimeError(f"{name}: OS reset menu differs")
    after = flash.read_bytes()
    expected_after = ord("1") if args.leave_marker_unconsumed else ord(" ")
    if marker(after)[1] != expected_after or after[SIGNED] != source[SIGNED]:
        raise RuntimeError("foreground completion or signed integrity failed")
    if after[16 + 0x680000:16 + 0x1000000] != (
            sent[16 + 0x680000:16 + 0x1000000] if args.leave_marker_unconsumed else
            sent[16 + 0x680000:16 + marker(after)[0]] + b" " +
            sent[16 + marker(after)[0] + 1:16 + 0x1000000]):
        raise RuntimeError("other persistent Archive bytes changed")
    protected = lambda data: Counter(sha(data[16 + item.data:16 + item.header + 44])
                                     for item in entries(data)
                                     if item.status == 255 and item.name not in
                                     {"EVRST", "GCFIXC", "EVCOMP"})
    original_thirteen = Counter(sha(source[16 + item.data:16 + item.header + 44])
                                for item in list(entries(source))[:13])
    if (protected(after) != protected(source) or
            not all(protected(after)[item] == count
                    for item, count in original_thirteen.items()) or
            sum(original_thirteen.values()) != 13):
        raise RuntimeError("original Archive records changed")
    auto_image = Image.open(output / "auto.png").convert("RGB")
    if args.leave_marker_unconsumed:
        if pixels["auto"] != SCREENS["cleared"]:
            raise RuntimeError("unconsumed marker unexpectedly auto-launched")
    elif auto_image.getpixel((10, 10)) != (0, 255, 0):
        raise RuntimeError("foreground EVOP screen did not appear")
    cold_hash = None
    if not args.leave_marker_unconsumed:
        cold_flash = output / "cold.flash"
        shutil.copyfile(flash, cold_flash)
        cold_hash = screen(output, "cold", cli, bundle, cold_flash,
                           "wait=300", 700000000, None, 0)
        cold_after = cold_flash.read_bytes()
        if (cold_hash != HOME_SHA256 or cold_after[SIGNED] != after[SIGNED] or
                cold_after[16 + 0x680000:16 + 0x1000000] !=
                after[16 + 0x680000:16 + 0x1000000]):
            raise RuntimeError("completed marker allowed cold auto-launch or flash write")
    result = {"output": str(output), "scope": "host-seeded hook, guest carrier and Reset RAM; emulator only",
              "source_sha256": SOURCE_SHA256, "hook_sha256": HOOK_SHA256,
              "carrier_sha256": CARRIER_SHA256, "carrier_length": carriers[0].length,
              "screens": pixels, "marker_before": marker(sent)[1],
              "marker_after": marker(after)[1],
              "signed_unchanged": after[SIGNED] == source[SIGNED],
              "protected_archive_count": sum(protected(after).values()),
              "original_user_archive_count": sum(original_thirteen.values()),
              "protected_archive_hashes": sorted(protected(after).elements()),
              "persistent_archive_diff_offsets": [index for index in range(16 + 0x680000, 16 + 0x1000000)
                                                  if sent[index] != after[index]],
              "cold_home_sha256": cold_hash,
              "flash_changes_after_send": sum(a != b for a, b in zip(sent, after))}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
