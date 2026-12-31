"""Guest proof for a manifest-bound foreground GD00 data-stage resume.

The current GCFIXC hook is seeded only into disposable copied flash. This
validator never opens COM4 or modifies the sibling emulator checkout.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from build_v7_stage_resume_evop_guest import (
    CHECKPOINT_NAME, CHECKPOINT_SEQUENCE, CHECKPOINT_STAGE, HOOK_DATA_SHA256, HOOK_PACKAGE,
    STAGE_FIRST_SHA256, STAGE_SOURCE_SHA256, build as build_carrier,
)
from install_checkpoint import record as checkpoint_record
from validate_archive_wrap import HOME_SHA256, run
from validate_ram_reset_menu import SCREENS


SIGNED = slice(16 + 0x380000, 16 + 0x680000)
ARCHIVE = slice(16 + 0x680000, 16 + 0x1000000)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def active(image: bytes, name: str):
    found = [item for item in entries(image)
             if item.name == name and item.status == 255]
    if len(found) != 1:
        raise RuntimeError(f"expected one active {name} Archive record")
    return found[0]


def marker(image: bytes) -> tuple[int, int]:
    item = active(image, "EVRST")
    if item.length != 56:
        raise RuntimeError("EVRST has an unexpected length")
    address = item.data + 49
    return address, image[16 + address]


def free_header(image: bytes) -> int:
    records = list(entries(image))
    if not records:
        raise RuntimeError("missing Archive chain")
    address = records[-1].data - 44
    if image[16 + address:16 + address + 44] != b"\xff" * 44:
        raise RuntimeError("Archive free header is occupied")
    return address


def boot_and_open(output: Path, label: str, cli: Path, bundle: Path,
                  flash: Path, *, expected_color: tuple[int, int, int]) -> dict:
    state = output / f"{label}-home.state"
    home = output / f"{label}-home.png"
    report = run(output / f"{label}-home.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--max-cycles", "700000000",
                 "--save-state", str(state), "--screenshot", str(home))
    if "resets: 0 " not in report or sha(home.read_bytes()) != HOME_SHA256:
        raise RuntimeError(f"{label}: cold Home differs")
    screen = output / f"{label}-program.png"
    result = run(output / f"{label}-program.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", "down down down down enter wait=1500",
                 "--max-cycles", "800000000", "--screenshot", str(screen))
    if "resets: 0 " not in result:
        raise RuntimeError(f"{label}: App launch reset")
    pixel = Image.open(screen).convert("RGB").getpixel((10, 10))
    if pixel != expected_color:
        raise RuntimeError(f"{label}: expected {expected_color}, got {pixel}")
    return {"home_sha256": sha(home.read_bytes()),
            "screen_sha256": sha(screen.read_bytes()), "pixel": list(pixel)}


def reset_and_auto_open(output: Path, label: str, cli: Path,
                        bundle: Path, flash: Path) -> dict:
    steps = (("memory", "wait=2500 2nd toggle wait=500", 850000000, None, 0),
             ("reset_menu", "7 wait=500", 300000000, "memory", 0),
             ("confirm", "1 wait=500", 300000000, "reset_menu", 0),
             ("cleared", "2 wait=1000", 600000000, "confirm", 1),
             ("auto", "wait=3000", 800000000, "cleared", 1))
    screens = {}
    for name, keys, cycles, previous, resets in steps:
        args = [str(cli), "run", str(bundle), "--flash-file", str(flash)]
        if previous:
            args += ["--load-state", str(output / f"{label}-{previous}.state")]
        path = output / f"{label}-{name}.png"
        args += ["--keys", keys, "--max-cycles", str(cycles),
                 "--save-state", str(output / f"{label}-{name}.state"),
                 "--screenshot", str(path)]
        report = run(output / f"{label}-{name}.txt", *args)
        if f"resets: {resets} " not in report:
            raise RuntimeError(f"{label}-{name}: unexpected reset")
        screens[name] = sha(path.read_bytes())
        if name in SCREENS and name not in ("cleared",) and \
                screens[name] != SCREENS[name]:
            raise RuntimeError(f"{label}-{name}: OS reset menu differs")
    final = Image.open(output / f"{label}-auto.png").convert("RGB")
    if final.getpixel((10, 10)) != (0, 255, 0):
        raise RuntimeError(f"{label}: carrier did not auto-open after Reset RAM")
    return screens


def image_with_hook(source: bytes) -> bytearray:
    image = bytearray(source)
    old = active(image, "GCFIXC")
    evrst = active(image, "EVRST")
    data = (HOOK_PACKAGE / "GCFIXC.data.bin").read_bytes()
    header = (HOOK_PACKAGE / "GCFIXC.header.bin").read_bytes()
    if (old.length != 6144 or evrst.length != 56 or
            len(data) != 7168 or sha(data) != HOOK_DATA_SHA256):
        raise RuntimeError("pinned hook source differs")
    target = evrst.data - 44 - len(data)
    if image[16 + target:16 + evrst.data] != b"\xff" * (len(data) + 44):
        raise RuntimeError("hook target is occupied")
    image[16 + target:16 + target + len(data)] = data
    image[16 + evrst.data - 44:16 + evrst.data] = header
    image[16 + old.header + 4] = 0
    image[16 + evrst.data + 49] = ord("0")
    if len([item for item in entries(image)
            if item.name == "GCFIXC" and item.status == 255]) != 1:
        raise RuntimeError("seeded hook is not unique")
    return image


def main() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guest-installed-hook", type=Path,
                        help="previously validated guest-installed 2520-carrier GCFIXC flash")
    args = parser.parse_args()
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source fixture differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-single-stage-resume-", dir=ROOT / ".build"))
    package = output / "package"
    carrier_manifest = build_carrier(package)
    image = image_with_hook(source)
    if args.guest_installed_hook is not None:
        installed = args.guest_installed_hook.resolve()
        if not installed.is_relative_to((ROOT / ".build").resolve()):
            raise RuntimeError("guest-installed hook fixture must be under .build")
        guest = bytearray(installed.read_bytes())
        expected_before = bytearray(image)
        marker_at, value = marker(guest)
        if value != ord("1"):
            raise RuntimeError("guest-installed hook has an unexpected EVRST state")
        expected_before[16 + marker_at] = ord("1")
        if guest[16 + 0x380000:16 + 0x1000000] != \
                expected_before[16 + 0x380000:16 + 0x1000000]:
            raise RuntimeError("guest-installed hook differs from source-built fixture")
        guest[16 + marker_at] = ord("0")
        image = guest
    flash = output / "base.flash"
    flash.write_bytes(image)
    gd_source = active(source, "GCFIXD")
    gd_data = source[16 + gd_source.data:16 + gd_source.header]
    if sha(gd_data) != STAGE_SOURCE_SHA256 or sha(gd_data[:256]) != STAGE_FIRST_SHA256:
        raise RuntimeError("GD00 source data differs")
    scripts = ((CHECKPOINT_NAME, package / f"{CHECKPOINT_NAME}.py"),
               ("EVCOMP", package / "EVCOMP.py"))
    for name, script in scripts:
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            str(script), name, str(output / f"sent-{name}.state"), "--archive")
    sent = flash.read_bytes()
    checkpoint = active(sent, CHECKPOINT_NAME)
    expected_checkpoint = checkpoint_record(
        CHECKPOINT_NAME, hashlib.sha256(gd_data).digest(),
        CHECKPOINT_STAGE, CHECKPOINT_SEQUENCE)
    if (checkpoint.length != 124 or
            sent[16 + checkpoint.data:16 + checkpoint.header + 44] !=
            b"".join(expected_checkpoint) or
            active(sent, "EVCOMP").length != carrier_manifest["carrier_archive_length"] or
            marker(sent)[1] != ord("0") or sent[SIGNED] != source[SIGNED]):
        raise RuntimeError("guest transfer or manifest checkpoint differs")
    target = free_header(sent) - len(gd_data)
    if sent[16 + target:16 + target + len(gd_data) + 44] != \
            b"\xff" * (len(gd_data) + 44):
        raise RuntimeError("GD stage span is not erased")
    snapshots = {}
    # The OS can forward a second launch event after the first write. The
    # callback then draws its idempotent green state over initial cyan.
    cases = (("complete", None, (0, 255, 0)),
             ("prefix", gd_data[:64], (0, 255, 0)),
             ("conflict", b"\x00\x00\x00\x00", (255, 0, 0)),
             ("bad_checkpoint", None, (255, 0, 0)),
             ("bad_marker", None, (255, 0, 0)))
    for name, staged, expected_color in cases:
        case_flash = output / f"{name}.flash"
        shutil.copyfile(flash, case_flash)
        prior = bytearray(case_flash.read_bytes())
        if staged is not None:
            prior[16 + target:16 + target + len(staged)] = staged
            case_flash.write_bytes(prior)
        if name == "bad_checkpoint":
            prior[16 + checkpoint.data + 38] = ord("z")
            case_flash.write_bytes(prior)
        if name == "bad_marker":
            prior[16 + active(sent, "EVRST").data + 40] = ord("x")
            case_flash.write_bytes(prior)
        snapshots[name] = boot_and_open(output, name, cli, bundle,
                                        case_flash, expected_color=expected_color)
        after = case_flash.read_bytes()
        if name in ("complete", "prefix"):
            if (after[16 + target:16 + target + 256] != gd_data[:256] or
                    marker(after)[1] != ord(" ")):
                raise RuntimeError(f"{name}: stage or durable marker incomplete")
            allowed = set(range(16 + target, 16 + target + 256))
            allowed.add(16 + marker(after)[0])
            changed = {at for at in range(ARCHIVE.start, ARCHIVE.stop)
                       if prior[at] != after[at]}
            if not changed or not changed.issubset(allowed):
                raise RuntimeError(f"{name}: flash changed outside GD00 and marker")
            if name == "complete":
                retry = output / "retry.flash"
                shutil.copyfile(case_flash, retry)
                snapshots["retry"] = boot_and_open(
                    output, "retry", cli, bundle, retry,
                    expected_color=(0, 255, 0))
                if retry.read_bytes()[ARCHIVE] != after[ARCHIVE]:
                    raise RuntimeError("completed stage wrote Archive on retry")
        elif after[ARCHIVE] != prior[ARCHIVE]:
            raise RuntimeError(f"{name}: rejected GD00 stage changed Archive")
        if after[SIGNED] != source[SIGNED]:
            raise RuntimeError(f"{name}: signed images changed")
    auto = output / "auto.flash"
    shutil.copyfile(flash, auto)
    auto_before = auto.read_bytes()
    auto_screens = reset_and_auto_open(output, "auto-stage", cli, bundle, auto)
    auto_after = auto.read_bytes()
    if (marker(auto_after)[1] != ord(" ") or
            auto_after[16 + target:16 + target + 256] != gd_data[:256] or
            auto_after[ARCHIVE] != (output / "complete.flash").read_bytes()[ARCHIVE] or
            auto_after[SIGNED] != auto_before[SIGNED]):
        raise RuntimeError("automatic boot continuation did not match foreground GD00")
    cold = output / "auto-cold.flash"
    shutil.copyfile(auto, cold)
    cold_before = cold.read_bytes()
    cold_screen = output / "auto-cold.png"
    cold_report = run(output / "auto-cold.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(cold), "--max-cycles", "700000000",
                      "--screenshot", str(cold_screen))
    if ("resets: 0 " not in cold_report or
            sha(cold_screen.read_bytes()) != HOME_SHA256 or
            cold.read_bytes()[ARCHIVE] != cold_before[ARCHIVE] or
            cold.read_bytes()[SIGNED] != cold_before[SIGNED]):
        raise RuntimeError("completed GD00 stage auto-launched or rewrote on cold boot")
    report = {"scope": ("disposable guest, guest-installed hook, guest checkpoint/carrier"
                        if args.guest_installed_hook else
                        "disposable guest, host-seeded hook, guest-transferred checkpoint/carrier"),
              "output": str(output), "manifest_sha256": carrier_manifest["manifest_sha256"],
              "guest_installed_hook": str(args.guest_installed_hook.resolve())
              if args.guest_installed_hook else None,
              "checkpoint_record_fnv": carrier_manifest["checkpoint_record_fnv"],
              "carrier_archive_length": carrier_manifest["carrier_archive_length"],
              "stage_target": f"0x{target:08x}", "stage_bytes": 256,
              "stage_sha256": STAGE_FIRST_SHA256,
              "cases": snapshots, "reset_auto_screens": auto_screens,
              "completed_cold_home_sha256": sha(cold_screen.read_bytes()),
              "signed_unchanged": True,
              "original_active_hashes": sorted(Counter(
                  sha(source[16 + item.data:16 + item.header + 44])
                  for item in entries(source) if item.status == 255).elements()),
              "limit": "future GCFIXF data outside an active record; GC during installation is not covered"}
    (output / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
