"""Replay a byte-patched, no-splash-exit FlowEVO image through guest USB."""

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

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol

EMU = ROOT.parent / "ti84evo-emu/target/release"
SENDER = EMU / "evo-jailbreak.exe"
NATIVE_SENDER = EMU / "send_native.exe"
KIT = ROOT / "deliver/FLOWSKIP"


def read_word(state: pathlib.Path, flash: pathlib.Path, address: int,
              out: pathlib.Path) -> int:
    return int.from_bytes(dump_state(state, flash, address, address + 4, out),
                          "little")


def descriptor(state: pathlib.Path, flash: pathlib.Path,
               out: pathlib.Path) -> tuple[int, int]:
    raw = dump_state(state, flash, 0x2009b214, 0x2009b250, out)
    return (int.from_bytes(raw[8:12], "little"),
            int.from_bytes(raw[56:60], "little"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/splash-isolation-validation")
    args = parser.parse_args()
    source_run = args.run_dir.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((KIT / "manifest.json").read_text())
    module = KIT / manifest["module"]
    image = module.read_bytes()[manifest["image_offset_in_module"]:
                                manifest["image_offset_in_module"] +
                                manifest["image_bytes"]]
    program = KIT / manifest["installer"]
    if (hashlib.sha256(module.read_bytes()).hexdigest() != manifest["module_sha256"] or
            hashlib.sha256(image).hexdigest() != manifest["image_sha256"] or
            hashlib.sha256(program.read_bytes()).hexdigest() !=
            manifest["installer_sha256"]):
        raise RuntimeError("isolation kit hashes differ")
    flash = out / "isolation.flash"
    flash.unlink(missing_ok=True)
    checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)],
            out / "provision.log")
    checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(module),
             str(out / "module.state")], out / "module.log")
    sent = out / "sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(program), "SKIPRUN",
             str(sent)], out / "python.log")
    archive = flash.read_bytes()[16:].find(image)
    if archive < 0 or archive % 4:
        raise RuntimeError("isolation image absent or unaligned after guest USB")
    listing = guest(out, "skip-listing", flash, sent,
                    "on wait=300 right right right down down enter wait=300",
                    450_000_000)
    installed = guest(out, "skip-installed", flash, listing,
                      "enter wait=500", 450_000_000)
    if (read_word(installed, flash, 0x200a75e0, out / "hook-slot.bin") != 0x2009c7a0 or
            read_word(installed, flash, 0x2009c7ac,
                      out / "hook-pointer.bin") != archive | 1):
        raise RuntimeError("patched image was not installed")
    prompt = guest(out, "skip-prompt", flash, installed,
                   "on wait=300", 120_000_000)
    home = guest(out, "skip-home", flash, prompt,
                 "enter wait=300", 120_000_000)
    baseline = descriptor(home, flash, out / "before-descriptor.bin")
    main1 = symbol(source_run / "attempt-0.elf", "_Z5main1v")
    linked = symbol(source_run / "attempt-0.elf", "evo_entry")
    actual_main1 = main1 + archive - linked
    splash = guest(out, "skip-splash", flash, home,
                   "down down down right right enter wait=500", 550_000_000)
    active = descriptor(splash, flash, out / "active-descriptor.bin")
    if baseline[0] != 0 or active[0] == 0 or active[1] != baseline[1] + 1:
        raise RuntimeError("patched image did not acquire one OS allocation")
    entered = guest(out, "skip-editor", flash, splash,
                    "5 wait=300", 300_000_000)
    screenshot = out / "archive-xip-skip-editor.png"
    with Image.open(screenshot) as screen:
        editor_hash = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    if not entered.is_file():
        raise RuntimeError("patched image did not save an editor state")
    if flash.read_bytes()[16 + archive:16 + archive + len(image)] != image:
        raise RuntimeError("patched image changed in Archive during transition")
    trace_flash = out / "bypass-exit.flash"
    shutil.copyfile(flash, trace_flash)
    quit_state = guest(out, "skip-quit", flash, entered,
                       "+r1c5 +r1c4 wait=150 -r1c4 -r1c5", 350_000_000)
    marker = read_word(quit_state, flash, 0x2009c7bc,
                       out / "quit-marker.bin")
    if marker != 0x52535452:
        raise RuntimeError("patched image did not return through native Quit")
    released = descriptor(quit_state, flash, out / "released-descriptor.bin")
    if released != baseline:
        raise RuntimeError("patched image did not release its OS allocation")
    quit_home = guest(out, "skip-quit-home", flash, quit_state,
                      "r1c4", 200_000_000)
    reopened = guest(out, "skip-reopen", flash, quit_home,
                     "down down down right right enter wait=300", 350_000_000)
    if read_word(reopened, flash, 0x200a75e0,
                 out / "reopened-slot.bin") != 0x00674390:
        raise RuntimeError("patched image did not restore normal SmartPad")
    exit_symbol = symbol(source_run / "attempt-0.elf", "_Z17focus_splash_exitv")
    patched_exit = exit_symbol + archive - linked
    control_startup = json.loads((source_run / "startup-summary.json").read_text())
    control_exit = exit_symbol + int(control_startup["archive_address"], 16) - linked
    control_flash = out / "control-exit.flash"
    shutil.copyfile(source_run / "before-smartpad.flash", control_flash)
    control_trace = checked([str(CLI), "run", str(BUNDLE),
                             "--flash-file", str(control_flash), "--load-state",
                             str(source_run / "startup-progress-0.state"),
                             "--keys", "5 wait=300", "--max-cycles", "300000000",
                             "--trace-range", f"{control_exit:08x}..{control_exit + 4:08x}"],
                            out / "control-exit-trace.log")
    bypass_trace = checked([str(CLI), "run", str(BUNDLE),
                            "--flash-file", str(trace_flash), "--load-state", str(splash),
                            "--keys", "5 wait=300", "--max-cycles", "300000000",
                            "--trace-range", f"{patched_exit:08x}..{patched_exit + 4:08x}"],
                           out / "bypass-exit-trace.log")
    if (f"N {control_exit:08x}:" not in control_trace or
            f"N {patched_exit:08x}:" in bypass_trace):
        raise RuntimeError("control called splash exit or bypass trace differs")
    report = {"firmware_version": "7.1.0.4421",
              "emulator_only": True, "physical_hardware_tested": False,
              "purpose": "bypass only the initial focus_splash_exit call",
              "image_sha256": manifest["image_sha256"],
              "module_sha256": manifest["module_sha256"],
              "installer_sha256": manifest["installer_sha256"],
              "archive_address": f"0x{archive:08x}",
              "native_main1_address": f"0x{actual_main1:08x}",
              "first_key": "5",
              "control_executed_splash_exit": True,
              "patched_executed_splash_exit": False,
              "post_key_pixels_sha256": editor_hash,
              "normal_quit_marker": f"0x{marker:08x}",
              "os_allocation_baseline": list(baseline),
              "os_allocation_active": list(active),
              "os_allocation_released": list(released),
              "usual_smartpad_restored": True,
              "guest_reset_count": 0}
    (out / "validate.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
