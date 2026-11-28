"""Replay the deliverable full-image installer through fresh emulator guest USB."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol
from demo.flowce.validate_xip_irq13_mask import REVIEWED_EDITOR_PIXELS, reviewed_pixels

EMU = ROOT.parent / "ti84evo-emu/target/release"
SENDER = EMU / "evo-jailbreak.exe"
NATIVE_SENDER = EMU / "send_native.exe"
KIT = ROOT / "deliver/FLOWRUN"
SPLASH_SHA256 = "8b5b0a3129403fc4c3759cabf7519649940e681d89c99fb8686248a2cece88bc"
SMARTPAD_SHA256 = "7c8cd133c07867c7a17f5b38ec478a2436111fda1687b375641916b5a57c8162"


def read_word(state: pathlib.Path, flash: pathlib.Path, address: int,
              out: pathlib.Path) -> int:
    return int.from_bytes(dump_state(state, flash, address, address + 4, out),
                          "little")


def descriptor(state: pathlib.Path, flash: pathlib.Path,
               out: pathlib.Path) -> tuple[int, int]:
    raw = dump_state(state, flash, 0x2009b214, 0x2009b250, out)
    return (int.from_bytes(raw[8:12], "little"),
            int.from_bytes(raw[56:60], "little"))


def step(out: pathlib.Path, label: str, flash: pathlib.Path,
         previous: pathlib.Path, keys: str, cycles: int,
         trace_range: str | None = None) -> pathlib.Path:
    saved = out / f"{label}.state"
    command = [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
               "--load-state", str(previous), "--keys", keys,
               "--max-cycles", str(cycles), "--screenshot",
               str(out / f"{label}.png"), "--save-state", str(saved)]
    if trace_range:
        command += ["--trace-range", trace_range]
    checked(command, out / f"{label}.log")
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/flowrun-validation")
    parser.add_argument("--kit", type=pathlib.Path, default=KIT)
    parser.add_argument("--first-key", default="enter")
    args = parser.parse_args()
    source_run = args.run_dir.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    kit = args.kit.resolve()
    manifest = json.loads((kit / "manifest.json").read_text())
    transfer = json.loads((ROOT / "deliver/FLOWXFER/manifest.json").read_text())
    module_path = ROOT / manifest["carrier"]
    module = module_path.read_bytes()
    image_at = manifest.get("image_offset_in_module", transfer["image_offset_in_module"])
    image_bytes = manifest.get("image_bytes", transfer["image_bytes"])
    image = module[image_at:image_at + image_bytes]
    program = kit / manifest["installer"]
    if (hashlib.sha256(module).hexdigest() != manifest["carrier_sha256"] or
            hashlib.sha256(image).hexdigest() != manifest["image_sha256"] or
            hashlib.sha256(program.read_bytes()).hexdigest() !=
            manifest["installer_sha256"]):
        raise RuntimeError("deliverable hashes changed")
    flash = out / "flowrun.flash"
    flash.unlink(missing_ok=True)
    checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)],
            out / "provision.log")
    module_state = out / "module.state"
    checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(module_path),
             str(module_state)], out / "module.log")
    sent = out / "sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(program), program.stem,
             str(sent)], out / "python.log")
    raw = flash.read_bytes()[16:]
    archive = raw.find(image)
    if archive < 0 or archive % 4 or raw.find(image, archive + 1) >= 0:
        raise RuntimeError("image absent, duplicated, or unaligned after guest USB")
    listing = guest(out, "flowrun-listing", flash, sent,
                    "on wait=300 right right right down down enter wait=300",
                    450_000_000)
    installed = guest(out, "flowrun-install", flash, listing,
                      "enter wait=500", 450_000_000)
    slot = read_word(installed, flash, 0x200a75e0, out / "installed-slot.bin")
    pointer = read_word(installed, flash, 0x2009c7ac,
                        out / "installed-pointer.bin")
    if slot != 0x2009c7a0 or pointer != archive | 1:
        raise RuntimeError("guest installer did not hook the archived image")
    prompt = guest(out, "flowrun-prompt", flash, installed,
                   "on wait=300", 120_000_000)
    home = guest(out, "flowrun-home", flash, prompt,
                 "enter wait=300", 120_000_000)
    baseline = descriptor(home, flash, out / "before-descriptor.bin")
    mask_trial = manifest.get("irq13_mask_trial", False)
    irq_home = (read_word(home, flash, 0xe000e100, out / "irq-home.bin")
                if mask_trial else None)
    main1 = symbol(source_run / "attempt-0.elf", "_Z5main1v")
    linked = symbol(source_run / "attempt-0.elf", "evo_entry")
    actual_main1 = main1 + archive - linked
    pad = step(out, "launch", flash, home,
               "down down down right right enter wait=300", 450_000_000,
               f"{actual_main1:08x}..{actual_main1 + 4:08x}")
    if f"N {actual_main1:08x}:" not in (out / "launch.log").read_text():
        raise RuntimeError("original native main1 was not traced")
    splash = step(out, "splash", flash, pad, "wait=300", 100_000_000)
    irq_splash = (read_word(splash, flash, 0xe000e100, out / "irq-splash.bin")
                  if mask_trial else None)
    if mask_trial and (not irq_home & (1 << 13) or
                       irq_splash != irq_home & ~(1 << 13)):
        raise RuntimeError("packaged image did not mask only keypad IRQ 13")
    with Image.open(out / "splash.png") as screen:
        splash_hash = hashlib.sha256(screen.convert("RGB").crop(
            (0, 16, 320, 218)).tobytes()).hexdigest()
    if splash_hash != SPLASH_SHA256:
        raise RuntimeError("reviewed FlowEVO splash pixels changed")
    active = descriptor(splash, flash, out / "active-descriptor.bin")
    if baseline[0] != 0 or active[0] == 0 or active[1] != baseline[1] + 1:
        raise RuntimeError("FlowEVO did not acquire one OS-owned allocation")
    if raw.find(image) != archive or flash.read_bytes()[16 + archive:16 + archive + len(image)] != image:
        raise RuntimeError("launcher changed Archive image")
    entered = step(out, "entered", flash, splash,
                   f"{args.first_key} wait=300", 180_000_000)
    editor_hash = reviewed_pixels(out / "entered.png") if mask_trial else None
    if mask_trial and editor_hash != REVIEWED_EDITOR_PIXELS:
        raise RuntimeError("packaged first-key screen differs from reviewed editor pixels")
    irq_entered = (read_word(entered, flash, 0xe000e100, out / "irq-entered.bin")
                   if mask_trial else None)
    if mask_trial and irq_entered & (1 << 13):
        raise RuntimeError("packaged image unmasked IRQ 13 after the first key")
    quit_state = step(out, "quit", flash, entered,
                      "+r1c5 +r1c4 wait=150 -r1c4 -r1c5", 350_000_000)
    marker = read_word(quit_state, flash, 0x2009c7bc,
                       out / "quit-marker.bin")
    if marker != 0x52535452:
        raise RuntimeError("native Quit did not restore SmartPad")
    released = descriptor(quit_state, flash, out / "released-descriptor.bin")
    if released != baseline:
        raise RuntimeError("native Quit did not release the OS-owned allocation")
    irq_quit = (read_word(quit_state, flash, 0xe000e100, out / "irq-quit.bin")
                if mask_trial else None)
    if mask_trial and irq_quit != irq_home:
        raise RuntimeError("packaged image did not restore keypad IRQ 13 on Quit")
    quit_home = step(out, "quit-home", flash, quit_state,
                     "r1c4", 200_000_000)
    reopened = step(out, "reopen", flash, quit_home,
                    "down down down right right enter wait=300", 350_000_000)
    restored_slot = read_word(reopened, flash, 0x200a75e0,
                              out / "restored-slot.bin")
    if restored_slot != 0x00674390:
        raise RuntimeError("usual SmartPad callback was not restored")
    with Image.open(out / "reopen.png") as screen:
        reopened_hash = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    if reopened_hash != SMARTPAD_SHA256:
        raise RuntimeError("reviewed usual SmartPad screen changed")
    report = {"firmware_version": "7.1.0.4421",
              "emulator_only": True, "physical_hardware_tested": False,
              "carrier_sha256": manifest["carrier_sha256"],
              "installer_sha256": manifest["installer_sha256"],
              "image_sha256": manifest["image_sha256"],
              "archive_address": f"0x{archive:08x}",
              "native_main1_entry": f"0x{actual_main1:08x}",
              "native_main1_traced": True,
              "smartpad_hook_installed": True,
              "splash_pixels_sha256": splash_hash,
              "normal_quit_marker": f"0x{marker:08x}",
              "os_allocation_baseline": list(baseline),
              "os_allocation_active": list(active),
              "os_allocation_released": list(released),
              "smartpad_callback_restored": True,
              "first_key": args.first_key,
              "first_key_editor_pixels_sha256": editor_hash,
              "irq13_mask_trial": mask_trial,
              "nvic_iser0_before": f"0x{irq_home:08x}" if mask_trial else None,
              "nvic_iser0_during_splash": f"0x{irq_splash:08x}" if mask_trial else None,
              "nvic_iser0_after_first_key": f"0x{irq_entered:08x}" if mask_trial else None,
              "nvic_iser0_after_quit": f"0x{irq_quit:08x}" if mask_trial else None,
              "reopened_smartpad_pixels_sha256": reopened_hash,
              "guest_reset_count": 0}
    (out / "validate.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
