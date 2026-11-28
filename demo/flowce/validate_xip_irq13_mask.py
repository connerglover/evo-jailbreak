"""Compare full FlowEVO guest input with matrix IRQ 13 enabled and masked."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.validate_xip_archive_session import guest

NVIC_ISER0 = 0xe000e100
IRQ13 = 1 << 13
REVIEWED_EDITOR_PIXELS = "22abf67fddb23f5e4aa02db0a260b09d7f9b7a04527b57f90470c8ae13bdb224"


def symbol(elf: pathlib.Path, name: str) -> int:
    output = subprocess.check_output(["arm-none-eabi-nm", str(elf)], text=True)
    match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", output, re.M)
    if not match:
        raise RuntimeError(f"missing native symbol {name}")
    return int(match[1], 16)


def word(out: pathlib.Path, state: pathlib.Path, flash: pathlib.Path,
         address: int, label: str) -> int:
    data = dump_state(state, flash, address, address + 4, out / f"{label}.bin")
    return int.from_bytes(data, "little")


def reviewed_pixels(path: pathlib.Path) -> str:
    with Image.open(path) as source:
        screen = source.convert("RGB")
    # The upper-right OS status icon can vary between clean guest boots.
    screen.paste((0, 0, 0), (270, 0, 320, 18))
    return hashlib.sha256(screen.tobytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("masked_run", type=pathlib.Path)
    parser.add_argument("control_run", type=pathlib.Path)
    args = parser.parse_args()
    masked = args.masked_run.resolve()
    control = args.control_run.resolve()
    out = masked / "irq13-mask-validation"
    out.mkdir(parents=True, exist_ok=True)
    starts = [json.loads((run / "startup-summary.json").read_text())
              for run in (masked, control)]
    mask_start, control_start = starts
    shared = ("direct_poll", "owned_work_trial", "xip_scan_trial",
              "xip_reloc_trial", "on_trial")
    if (not all(start.get(key) for start in starts for key in shared) or
            not mask_start.get("irq13_mask_trial") or
            control_start.get("irq13_mask_trial") or
            mask_start["heap_bytes"] != control_start["heap_bytes"] or
            mask_start["heap_bytes"] != 200000):
        raise RuntimeError("requires matching ON-enabled direct XIP runs with only one IRQ mask")
    images = [(run / "attempt-0.bin").read_bytes() for run in (masked, control)]
    image_hashes = [hashlib.sha256(image).hexdigest() for image in images]
    if image_hashes[0] == image_hashes[1]:
        raise RuntimeError("masked and control images are identical")

    home = []
    splash = []
    for run, name in ((masked, "masked"), (control, "control")):
        home.append(word(out, run / "home.state", run / "before-smartpad.flash",
                         NVIC_ISER0, f"{name}-home-nvic"))
        splash.append(word(out, run / "smartpad.state",
                           run / "main-direct-before-first.flash", NVIC_ISER0,
                           f"{name}-splash-nvic"))
    if (home[0] != home[1] or not home[0] & IRQ13 or
            splash[0] != home[0] & ~IRQ13 or splash[1] != home[1]):
        raise RuntimeError(f"matrix IRQ enable transition differs: {home}, {splash}")

    first5 = []
    pixels = []
    for run, name in ((masked, "masked"), (control, "control")):
        flash = out / f"{name}-first5.flash"
        shutil.copyfile(run / "main-direct-before-first.flash", flash)
        state = guest(out, f"{name}-first5", flash, run / "smartpad.state",
                      "5 wait=300", 450_000_000)
        if "resets: 0 (" not in (out / f"archive-xip-{name}-first5.log").read_text():
            raise RuntimeError(f"{name} guest reset after first key")
        first5.append((state, flash))
        pixels.append(reviewed_pixels(out / f"archive-xip-{name}-first5.png"))
    if pixels != [REVIEWED_EDITOR_PIXELS] * 2:
        raise RuntimeError(f"first-key editor differs from reviewed pixels: {pixels}")
    first5_irq = word(out, *first5[0], NVIC_ISER0, "masked-first5-nvic")
    control_first5_irq = word(out, *first5[1], NVIC_ISER0,
                              "control-first5-nvic")
    if first5_irq & IRQ13 or not control_first5_irq & IRQ13:
        raise RuntimeError("IRQ 13 control or mask changed after first key")

    linked = int(mask_start["linked_data_base"], 16)
    actual = int(mask_start["actual_data_base"], 16)
    def relocated(name: str) -> int:
        return actual + symbol(masked / "attempt-0.elf", name) - linked

    mask_count = word(out, *first5[0], relocated("evo_irq13_mask_count"),
                      "mask-count-first5")
    restore_before = word(out, *first5[0], relocated("evo_irq13_restore_count"),
                          "restore-count-first5")
    input_returns = word(out, *first5[0], relocated("evo_input_returns"),
                         "input-returns-first5")
    if mask_count != 1 or restore_before != 0 or input_returns < 1:
        raise RuntimeError("native mask or first-key counters differ")

    quit_state = masked / "quit-home.state"
    quit_flash = masked / "quit-home.flash"
    after_quit = word(out, quit_state, quit_flash, NVIC_ISER0, "quit-nvic")
    restore_count = word(out, quit_state, quit_flash,
                         relocated("evo_irq13_restore_count"), "restore-count-quit")
    quit_report = json.loads((masked / "quit-summary.json").read_text())
    named = json.loads((masked / "named-archive-summary.json").read_text())
    on_irq = json.loads((masked / "on-irq-verify.json").read_text())
    cancel = json.loads((masked / "cancel-verify.json").read_text())
    native_on = (symbol(masked / "attempt-0.elf", "evo_on_irq") +
                 int(mask_start["flash_delta"])) | 1
    if (after_quit != home[0] or restore_count != 1 or
            not named.get("quit_preserved_files_and_released_os_ram") or
            named.get("image_bytes") != len(images[0]) or
            not quit_report.get("reopen_screen_matches") or
            on_irq.get("guest_reset_count") != 0 or
            on_irq.get("installed_callback") != f"0x{native_on:08x}" or
            on_irq.get("on_press_count_after") != 1 or
            not on_irq.get("native_irq_trace") or
            cancel.get("image_sha256") != image_hashes[0] or
            cancel.get("on_result") != "Interrupted" or
            not cancel.get("smartpad_and_os_allocation_restored")):
        raise RuntimeError("Quit, ON cancellation, or IRQ restoration differs")
    report = {
        "os_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "masked_image_sha256": image_hashes[0],
        "control_image_sha256": image_hashes[1],
        "nvic_iser0_home": f"0x{home[0]:08x}",
        "nvic_iser0_control_splash": f"0x{splash[1]:08x}",
        "nvic_iser0_masked_splash": f"0x{splash[0]:08x}",
        "nvic_iser0_masked_first_key": f"0x{first5_irq:08x}",
        "nvic_iser0_control_first_key": f"0x{control_first5_irq:08x}",
        "nvic_iser0_after_quit": f"0x{after_quit:08x}",
        "native_mask_count": mask_count,
        "native_restore_count_after_quit": restore_count,
        "native_input_returns_after_first_key": input_returns,
        "first_key": "5",
        "first_key_editor_pixels_sha256": pixels[0],
        "control_and_masked_first_key_pixels_equal": pixels[0] == pixels[1],
        "on_interrupt_and_giac_cancel_still_work": True,
        "named_archive_and_os_ram_restored_on_quit": True,
        "guest_reset_count": 0,
    }
    (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
