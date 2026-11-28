"""Replay the FlowEVO no-physical-key checkpoint through fresh guest USB."""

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

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT
from demo.flowce.validate_flowevo_hardware_launcher import (
    SMARTPAD_SHA256, descriptor, read_word,
)
from demo.flowce.validate_xip_archive_session import checked, guest

EMU = ROOT.parent / "ti84evo-emu/target/release"
SENDER = EMU / "evo-jailbreak.exe"
NATIVE_SENDER = EMU / "send_native.exe"
KIT = ROOT / "deliver/FLOWNOK"
LINKED_ENTRY = 0x00ee2f60


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/no-key-checkpoint")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((KIT / "manifest.json").read_text())
    module_path = KIT / manifest["module"]
    module = module_path.read_bytes()
    image_at = manifest["image_offset_in_module"]
    image = module[image_at:image_at + manifest["image_bytes"]]
    program = KIT / manifest["installer"]
    if (hashlib.sha256(module).hexdigest() != manifest["module_sha256"] or
            hashlib.sha256(image).hexdigest() != manifest["image_sha256"] or
            hashlib.sha256(program.read_bytes()).hexdigest() !=
            manifest["installer_sha256"]):
        raise RuntimeError("no-key checkpoint hashes differ")

    flash = out / "no-key.flash"
    flash.unlink(missing_ok=True)
    checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)],
            out / "provision.log")
    checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(module_path),
             str(out / "module.state")], out / "module.log")
    sent = out / "sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(program), "NOKRUN",
             str(sent)], out / "python.log")
    archive = flash.read_bytes()[16:].find(image)
    if archive < 0 or archive % 4 or flash.read_bytes()[16:].find(image, archive + 1) >= 0:
        raise RuntimeError("no-key image absent, duplicated, or unaligned")
    listing = guest(out, "nok-listing", flash, sent,
                    "on wait=300 right right right down down enter wait=300",
                    450_000_000)
    installed = guest(out, "nok-installed", flash, listing,
                      "enter wait=500", 450_000_000)
    if (read_word(installed, flash, 0x200a75e0, out / "installed-slot.bin") !=
            0x2009c7a0 or
            read_word(installed, flash, 0x2009c7ac,
                      out / "installed-pointer.bin") != archive | 1):
        raise RuntimeError("no-key image was not installed")
    prompt = guest(out, "nok-prompt", flash, installed,
                   "on wait=300", 120_000_000)
    home = guest(out, "nok-home", flash, prompt,
                 "enter wait=300", 120_000_000)
    baseline = descriptor(home, flash, out / "before-descriptor.bin")
    launched = guest(out, "nok-launch", flash, home,
                     "down down down right right enter wait=500", 550_000_000)
    marker = read_word(launched, flash, 0x2009c7bc, out / "return-marker.bin")
    released = descriptor(launched, flash, out / "released-descriptor.bin")
    if marker != 0x52535452 or released != baseline:
        raise RuntimeError("no-key checkpoint did not reach native cleanup")
    if read_word(launched, flash, 0x200a75e0,
                 out / "restored-slot.bin") != 0x00674390:
        raise RuntimeError("SmartPad callback was not restored")
    if "resets: 0 (" not in (out / "archive-xip-nok-launch.log").read_text():
        raise RuntimeError("emulator reset during no-key launch")
    with Image.open(out / "archive-xip-nok-launch.png") as screen:
        launch_pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    if launch_pixels != SMARTPAD_SHA256:
        raise RuntimeError(f"usual SmartPad was not visible after cleanup: {launch_pixels}")
    quit_home = guest(out, "nok-quit-home", flash, launched,
                      "r1c4", 200_000_000)
    reopened = guest(out, "nok-reopen", flash, quit_home,
                     "down down down right right enter wait=300", 350_000_000)
    with Image.open(out / "archive-xip-nok-reopen.png") as screen:
        reopen_pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    if reopen_pixels != SMARTPAD_SHA256:
        raise RuntimeError("usual SmartPad did not reopen")
    if not reopened.is_file():
        raise RuntimeError("reopened SmartPad state absent")

    trace_flash = out / "no-key-trace.flash"
    shutil.copyfile(flash, trace_flash)
    call = int(manifest["linked_call_address"], 16) + archive - LINKED_ENTRY
    next_at = int(manifest["linked_next_address"], 16) + archive - LINKED_ENTRY
    break_flash = out / "no-key-break.flash"
    shutil.copyfile(flash, break_flash)
    break_state = out / "no-key-break.state"
    stopped = checked([str(CLI), "run", str(BUNDLE),
                       "--flash-file", str(break_flash), "--load-state", str(home),
                       "--keys", "down down down right right enter wait=500",
                       "--max-cycles", "550000000", "--break", f"{call:08x}",
                       "--save-state", str(break_state)], out / "no-key-break.log")
    if f"stop: breakpoint pc=0x{call:08x}" not in stopped:
        raise RuntimeError("no-key checkpoint did not reach patched call")
    active = descriptor(break_state, break_flash, out / "active-descriptor.bin")
    if baseline[0] != 0 or active[0] == 0 or active[1] != baseline[1] + 1:
        raise RuntimeError("no-key checkpoint did not acquire one OS allocation")
    trace = checked([str(CLI), "run", str(BUNDLE),
                     "--flash-file", str(trace_flash), "--load-state", str(home),
                     "--keys", "down down down right right enter wait=500",
                     "--max-cycles", "550000000", "--trace-range",
                     f"{call:08x}..{next_at + 2:08x}"],
                    out / "no-key-trace.log")
    if (f"N {call:08x}: nop" not in trace or
            f"N {call + 2:08x}: nop" not in trace or
            f"N {next_at:08x}: b " not in trace):
        raise RuntimeError("no-key NOPs and return branch were not traced")
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "physical_hardware_tested": False,
        "image_sha256": manifest["image_sha256"],
        "module_sha256": manifest["module_sha256"],
        "installer_sha256": manifest["installer_sha256"],
        "archive_address": f"0x{archive:08x}",
        "skipped_getkey_call": f"0x{call:08x}",
        "post_key_return_branch": f"0x{next_at:08x}",
        "physical_key_injected_after_launch": False,
        "no_key_path_traced": True,
        "normal_quit_marker": f"0x{marker:08x}",
        "os_allocation_baseline": list(baseline),
        "os_allocation_active": list(active),
        "os_allocation_released": list(released),
        "usual_smartpad_pixels_sha256": launch_pixels,
        "reopened_smartpad_pixels_sha256": reopen_pixels,
        "guest_reset_count": 0,
    }
    (out / "validate.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
