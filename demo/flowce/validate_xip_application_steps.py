"""Check original FlowCE worked steps for all six calculus application cards."""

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

from demo.flowce.audit_main_memory import BUNDLE, CLI, dump_state
from demo.flowce.validate_flowevo_hardware_launcher import SMARTPAD_SHA256
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol

FIRST_PAGES = {
    "area": (4, "30e435ffe888bce6470cf20fa4f9ec5cbe146e66d07c00c8bf34b8e637fc756e"),
    "volume-discs": (6, "a3b225e3644e81cf3e93d8e8e38bbd98bbacf59bb2fcd08bb5b14c9ccf60d446"),
    "volume-shells": (6, "beba89177b720d9f52df90b514af276245b383e90fb35f39490ef371210f31b6"),
    "arclength": (5, "6394204b78af0c5c06c0271457a5a7b6c0dc845213242d6af4c99cb14e76155b"),
    "surfacearea": (7, "5f78a878d89fee0dddd16d8b093086e96631b3f6e08ea9b8c352f07cb887107a"),
    "average": (6, "0ba78cf2d229d159224ffaf738aa699c2aeb6cb32954f104365a3d936922d9be"),
}
AREA_PAGES = (
    FIRST_PAGES["area"][1],
    "8f98c08338c4fc861d45eec304a89eff84bc0a4a3564e1484d8ee5f2d2a71c73",
    "f2def2ca156efdf4c4c381db208cd80e06d960550fec70a2101cddaaf9d1bcd3",
    "5769d7c32a0e4b39063e22fc4c2532bb75b26d078227896542b622b0a60acc0d",
)
AREA_RETURN = "60e6a1e9f60085aa24961da76a314e4a4ba23a41f77a034ce037bb891965ea0c"
FINAL_PAGES = {
    "area": AREA_PAGES[-1],
    "volume-discs": "c9c7d35fd36300ecb29df1bca1f9c667577a935f1171c489246f4ebad5e18fea",
    "volume-shells": "f4f2f1f5c9494498df6e05764d8e835d4a76956fdad4643079934b66ec278e99",
    "arclength": "f9c380b9284a9dd332828edcb4f42e250c68bf521f1710af401e60d6099d6364",
    "surfacearea": "c375044d387e93847d0de85207849a2c33cb10a1a0e38040b1fc5d73375083d8",
    "average": "fddcb41ea8606c6ed83075ead92eb7e3217024bcfcaf8e90a9f78a536f16faf7",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("direct_poll") and startup.get("xip_scan_trial") and
            startup.get("owned_work_trial") and startup["heap_bytes"] >= 200000):
        raise RuntimeError("requires the OS-owned XIP direct-keypad guest run")
    elf = run / "attempt-0.elf"
    actual_data = int(startup["actual_data_base"], 16)
    linked_data = int(startup["linked_data_base"], 16)
    archive = int(startup["archive_address"], 16)
    image = (run / "attempt-0.bin").read_bytes()

    def data(name: str) -> int:
        return actual_data + symbol(elf, name) - linked_data

    def word(state: pathlib.Path, flash: pathlib.Path, address: int,
             label: str) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         run / f"app-steps-{label}.bin")
        return int.from_bytes(raw, "little")

    def screen_hash(label: str) -> str:
        return hashlib.sha256((run / f"archive-xip-app-steps-{label}.png").read_bytes()).hexdigest()

    results = {}
    area_return = area_flash = None
    missing_before = None
    focus_steps = symbol(elf, "_Z11focus_stepsPKcS0_") + int(startup["flash_delta"])
    for label, (total, expected_hash) in FIRST_PAGES.items():
        source_state = run / ("archive-xip-app-form-result.state" if label == "area"
                              else f"archive-xip-app-cards-{label}-result.state")
        source_flash = run / ("app-form-result.flash" if label == "area"
                              else f"app-cards-{label}.flash")
        flash = run / f"app-steps-{label}.flash"
        shutil.copyfile(source_flash, flash)
        before = word(source_state, flash, data("evo_diagnostic_missing_calls"),
                      f"{label}-missing-before")
        if missing_before is None:
            missing_before = before
        trace_flash = None
        if label == "area":
            trace_flash = run / "app-steps-area-trace.flash"
            shutil.copyfile(flash, trace_flash)
        state = guest(run, f"app-steps-{label}", flash, source_state,
                      "enter wait=500", 700_000_000)
        if screen_hash(label) != expected_hash:
            raise RuntimeError(f"{label}: first worked-step screen changed")
        after = word(state, flash, data("evo_diagnostic_missing_calls"),
                     f"{label}-missing-after")
        if after != before:
            raise RuntimeError(f"{label}: worked steps called placeholder service")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: worked steps changed Archive image")
        if trace_flash is not None:
            trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file",
                             str(trace_flash), "--load-state", str(source_state),
                             "--keys", "enter wait=500", "--max-cycles", "700000000",
                             "--trace-range", f"{focus_steps:08x}..{focus_steps + 4:08x}"],
                            run / "app-steps-native-trace.log")
            if f"N {focus_steps:08x}:" not in trace:
                raise RuntimeError("original native focus_steps did not run")
        for index in range(2, total + 1):
            page_label = f"{label}-page-{index}"
            state = guest(run, f"app-steps-{page_label}", flash, state,
                          "right wait=300", 450_000_000)
            expected = (AREA_PAGES[index - 1] if label == "area"
                        else FINAL_PAGES[label] if index == total else None)
            if expected and screen_hash(page_label) != expected:
                raise RuntimeError(f"{label}: worked-step page {index} changed")
        returned = guest(run, f"app-steps-{label}-return", flash, state,
                         "enter wait=300", 450_000_000)
        answer = run / ("archive-xip-app-form-result.png" if label == "area"
                        else f"archive-xip-app-cards-{label}-result.png")
        with Image.open(answer) as expected_screen, Image.open(
                run / f"archive-xip-app-steps-{label}-return.png") as actual_screen:
            expected_pixels = expected_screen.convert("RGB").crop((0, 16, 320, 240)).tobytes()
            actual_pixels = actual_screen.convert("RGB").crop((0, 16, 320, 240)).tobytes()
        if expected_pixels != actual_pixels:
            raise RuntimeError(f"{label}: worked steps did not return to answer")
        after_return = word(returned, flash, data("evo_diagnostic_missing_calls"),
                            f"{label}-missing-return")
        if after_return != before:
            raise RuntimeError(f"{label}: later worked steps called placeholder service")
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: later worked steps changed Archive image")
        if label == "area":
            if screen_hash("area-return") != AREA_RETURN:
                raise RuntimeError("Area answer screen changed")
            area_return, area_flash = returned, flash
        results[label] = {
            "reviewed_first_page": f"STEPS 1 / {total}",
            "first_page_sha256": expected_hash,
            "reviewed_final_page": f"STEPS {total} / {total}",
            "final_page_sha256": FINAL_PAGES[label],
            "returned_to_answer": True,
            "guest_reset_count": 0,
        }
    assert area_return is not None and area_flash is not None
    active = (word(area_return, area_flash, 0x2009b21c, "active-pointer"),
              word(area_return, area_flash, 0x2009b24c, "active-refcount"))
    quit_state = guest(run, "app-steps-quit", area_flash, area_return,
                       "+r1c5 +r1c4 wait=150 -r1c4 -r1c5", 350_000_000)
    released = (word(quit_state, area_flash, 0x2009b21c, "released-pointer"),
                word(quit_state, area_flash, 0x2009b24c, "released-refcount"))
    marker = word(quit_state, area_flash, 0x2009c7bc, "quit-marker")
    if active[0] == 0 or released != (0, active[1] - 1) or marker != 0x52535452:
        raise RuntimeError(f"normal Quit failed: {active} -> {released}, {marker:#x}")
    home = guest(run, "app-steps-home", area_flash, quit_state,
                 "r1c4", 200_000_000)
    reopened = guest(run, "app-steps-reopen", area_flash, home,
                     "down down down right right enter wait=300", 350_000_000)
    slot = word(reopened, area_flash, 0x200a75e0, "reopened-slot")
    with Image.open(run / "archive-xip-app-steps-reopen.png") as screen:
        pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    if slot != 0x00674390 or pixels != SMARTPAD_SHA256:
        raise RuntimeError("usual SmartPad did not reopen")
    report = {
        "firmware_version": "7.1.0.4421",
        "diagnostic_only": True,
        "physical_hardware_tested": False,
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "native_focus_steps_address": f"0x{focus_steps:08x}",
        "native_focus_steps_traced": True,
        "area_page_sha256": list(AREA_PAGES),
        "area_return_sha256": AREA_RETURN,
        "cases": results,
        "placeholder_calls": missing_before,
        "normal_quit_released_os_allocation": True,
        "usual_smartpad_restored": True,
    }
    (run / "app-steps-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
