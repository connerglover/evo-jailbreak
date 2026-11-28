"""Replay the post-key restore_session return through fresh guest USB."""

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
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_flowevo_hardware_launcher import (
    SMARTPAD_SHA256, descriptor, read_word,
)

EMU = ROOT.parent / "ti84evo-emu/target/release"
SENDER = EMU / "evo-jailbreak.exe"
NATIVE_SENDER = EMU / "send_native.exe"
KIT = ROOT / "deliver/FLOWKEY"
LINKED_ENTRY = 0x00ee2f60


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/key-return-checkpoint")
    parser.add_argument("--kit", type=pathlib.Path, default=KIT)
    parser.add_argument("--expect-no-on-hook", action="store_true")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    kit = args.kit.resolve()
    manifest = json.loads((kit / "manifest.json").read_text())
    module_path = kit / manifest["module"]
    module = module_path.read_bytes()
    image = module[manifest["image_offset_in_module"]:
                   manifest["image_offset_in_module"] + manifest["image_bytes"]]
    program = kit / manifest["installer"]
    if (hashlib.sha256(module).hexdigest() != manifest["module_sha256"] or
            hashlib.sha256(image).hexdigest() != manifest["image_sha256"] or
            hashlib.sha256(program.read_bytes()).hexdigest() !=
            manifest["installer_sha256"]):
        raise RuntimeError("key-return kit hashes differ")

    flash = out / "key-return.flash"
    flash.unlink(missing_ok=True)
    checked([str(CLI), "provision", str(BUNDLE), "--flash-file", str(flash)],
            out / "provision.log")
    checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(module_path),
             str(out / "module.state")], out / "module.log")
    sent = out / "sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(program), program.stem,
             str(sent)], out / "python.log")
    archive = flash.read_bytes()[16:].find(image)
    if archive < 0 or archive % 4 or flash.read_bytes()[16:].find(image, archive + 1) >= 0:
        raise RuntimeError("key-return image absent, duplicated, or unaligned")
    listing = guest(out, "key-listing", flash, sent,
                    "on wait=300 right right right down down enter wait=300",
                    450_000_000)
    installed = guest(out, "key-installed", flash, listing,
                      "enter wait=500", 450_000_000)
    if (read_word(installed, flash, 0x200a75e0, out / "hook-slot.bin") !=
            0x2009c7a0 or
            read_word(installed, flash, 0x2009c7ac,
                      out / "hook-pointer.bin") != archive | 1):
        raise RuntimeError("key-return image was not installed")
    prompt = guest(out, "key-prompt", flash, installed,
                   "on wait=300", 120_000_000)
    home = guest(out, "key-home", flash, prompt,
                 "enter wait=300", 120_000_000)
    baseline = descriptor(home, flash, out / "before-descriptor.bin")
    on_slot_before = read_word(home, flash, 0x200102b4,
                               out / "on-slot-before.bin")
    splash = guest(out, "key-splash", flash, home,
                   "down down down right right enter wait=500", 550_000_000)
    on_slot_after = read_word(splash, flash, 0x200102b4,
                              out / "on-slot-after.bin")
    if args.expect_no_on_hook and (on_slot_before != 0x0015f121 or
                                   on_slot_after != on_slot_before):
        raise RuntimeError("no-ON image changed the firmware ON callback")
    active = descriptor(splash, flash, out / "active-descriptor.bin")
    if baseline[0] != 0 or active[0] == 0 or active[1] != baseline[1] + 1:
        raise RuntimeError("key-return image did not acquire one OS allocation")
    if flash.read_bytes()[16 + archive:16 + archive + len(image)] != image:
        raise RuntimeError("Archive image changed during launch")

    returned = guest(out, "key-returned", flash, splash,
                     "5 wait=300", 300_000_000)
    marker = read_word(returned, flash, 0x2009c7bc, out / "return-marker.bin")
    released = descriptor(returned, flash, out / "released-descriptor.bin")
    if marker != 0x52535452 or released != baseline:
        raise RuntimeError("first key did not reach normal native cleanup")
    if read_word(returned, flash, 0x200a75e0,
                 out / "restored-slot.bin") != 0x00674390:
        raise RuntimeError("SmartPad callback was not restored")
    quit_home = guest(out, "key-quit-home", flash, returned,
                      "r1c4", 200_000_000)
    reopened = guest(out, "key-reopen", flash, quit_home,
                     "down down down right right enter wait=300", 350_000_000)
    with Image.open(out / "archive-xip-key-reopen.png") as screen:
        normal_pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    if normal_pixels != SMARTPAD_SHA256:
        raise RuntimeError("usual SmartPad pixels changed after key-return checkpoint")
    if not reopened.is_file():
        raise RuntimeError("guest did not save reopened SmartPad state")

    trace_flash = out / "key-return-trace.flash"
    shutil.copyfile(flash, trace_flash)
    key_branch = (manifest["linked_key_branch_address"]
                  if "linked_key_branch_address" in manifest
                  else manifest["linked_branch_address"])
    key_epilogue = (manifest["linked_key_epilogue_address"]
                    if "linked_key_epilogue_address" in manifest
                    else manifest["linked_epilogue_address"])
    branch = int(key_branch, 16) + archive - LINKED_ENTRY
    epilogue = int(key_epilogue, 16) + archive - LINKED_ENTRY
    trace = checked([str(CLI), "run", str(BUNDLE),
                     "--flash-file", str(trace_flash), "--load-state", str(splash),
                     "--keys", "5 wait=300", "--max-cycles", "300000000",
                     "--trace-range", f"{branch:08x}..{epilogue + 4:08x}"],
                     out / "key-return-trace.log")
    if f"N {branch:08x}:" not in trace or f"N {epilogue:08x}:" not in trace:
        raise RuntimeError("post-key branch or restore_session epilogue was not traced")
    on_branch = None
    if args.expect_no_on_hook:
        on_branch = int(manifest["linked_branch_address"], 16) + archive - LINKED_ENTRY
        bypass = int(manifest["linked_after_install_address"], 16) + archive - LINKED_ENTRY
        on_flash = out / "no-on-trace.flash"
        shutil.copyfile(flash, on_flash)
        on_trace = checked([str(CLI), "run", str(BUNDLE),
                            "--flash-file", str(on_flash), "--load-state", str(home),
                            "--keys", "down down down right right enter wait=500",
                            "--max-cycles", "550000000", "--trace-range",
                            f"{on_branch:08x}..{bypass + 2:08x}"],
                           out / "no-on-branch-trace.log")
        if (f"N {on_branch:08x}: b " not in on_trace or
                f"N {bypass:08x}:" not in on_trace):
            raise RuntimeError("patched ON-hook bypass was not executed")
    report = {"firmware_version": "7.1.0.4421", "emulator_only": True,
              "physical_hardware_tested": False,
              "image_sha256": manifest["image_sha256"],
              "module_sha256": manifest["module_sha256"],
              "installer_sha256": manifest["installer_sha256"],
              "archive_address": f"0x{archive:08x}",
              "post_key_branch": f"0x{branch:08x}",
              "restore_session_epilogue": f"0x{epilogue:08x}",
              "first_key": "5", "branch_and_cleanup_traced": True,
              "on_hook_bypassed": args.expect_no_on_hook,
              "on_slot_before": f"0x{on_slot_before:08x}",
              "on_slot_after": f"0x{on_slot_after:08x}",
              "on_branch": f"0x{on_branch:08x}" if on_branch is not None else None,
              "normal_quit_marker": f"0x{marker:08x}",
              "os_allocation_baseline": list(baseline),
              "os_allocation_active": list(active),
              "os_allocation_released": list(released),
              "usual_smartpad_restored": True, "guest_reset_count": 0}
    (out / "validate.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
