"""Compare all six callback calculus step viewers with direct-input references."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

if sys.path and Path(sys.path[0]).resolve() == Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state
from demo.flowce.probe_main_session import parse_record
from demo.flowce.probe_main_session_archive import records as session_records
from demo.flowce.validate_xip_application_steps import FIRST_PAGES
from demo.flowce.validate_xip_archive_session import checked, guest
from demo.flowce.validate_xip_on_irq import symbol

REFERENCE = ROOT / "docs/flowce/evidence"
CROP = (0, 28, 320, 218)


def pixels(path: Path) -> str:
    with Image.open(path) as screenshot:
        return hashlib.sha256(screenshot.convert("RGB").crop(CROP).tobytes()).hexdigest()


def reference(label: str, index: int, total: int) -> Path | None:
    if label == "area":
        return REFERENCE / f"flowevo-application-steps-area-{index}.png"
    if index == 1:
        return REFERENCE / f"flowevo-application-steps-{label}.png"
    if index == total:
        return REFERENCE / f"flowevo-application-steps-{label}-final.png"
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    cards = json.loads((run / "callback-application-cards-summary.json").read_text())
    image = (run / "attempt-0.bin").read_bytes()
    image_sha = hashlib.sha256(image).hexdigest()
    if (not startup.get("callback_fiber_trial") or
            cards.get("native_image_sha256") != image_sha or
            not cards.get("all_cases_passed") or
            set(cards.get("cases", {})) != set(FIRST_PAGES)):
        raise RuntimeError("requires six checked callback application results")
    work = run / "callback-application-steps"
    work.mkdir(exist_ok=True)
    elf = run / "attempt-0.elf"
    archive = int(startup["archive_address"], 16)
    delta = (int(startup["actual_data_base"], 16) -
             int(startup["linked_data_base"], 16))
    focus_steps = symbol(elf, "_Z11focus_stepsPKcS0_") + int(
        startup["flash_delta"])

    def data(name: str) -> int:
        return symbol(elf, name) + delta

    def word(state: Path, flash: Path, address: int, label: str) -> int:
        return int.from_bytes(dump_state(state, flash, address, address + 4,
                                         work / f"{label}.bin"), "little")

    results = {}
    source = run / "callback-application-cards"
    for label, (total, _) in FIRST_PAGES.items():
        flash = work / f"{label}.flash"
        shutil.copyfile(source / f"{label}-result.flash", flash)
        answer = source / f"archive-xip-{label}-result.state"
        before = word(answer, flash, data("evo_diagnostic_missing_calls"),
                      f"{label}-before")
        if label == "area":
            trace_flash = work / "area-trace.flash"
            shutil.copyfile(flash, trace_flash)
        state = answer
        pages = []
        for index in range(1, total + 1):
            stage = f"{label}-page-{index}"
            state = guest(work, stage, flash, state,
                          ("enter" if index == 1 else "right") + " wait=300",
                          700_000_000 if index == 1 else 450_000_000)
            screen = work / f"archive-xip-{stage}.png"
            ref = reference(label, index, total)
            stable = pixels(screen)
            if ref and stable != pixels(ref):
                raise RuntimeError(f"{label}: step page {index} differs from direct input")
            pages.append({
                "index": index,
                "screenshot_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
                "content_sha256": stable,
                "matches_direct_reference": bool(ref),
            })
        if len({page["content_sha256"] for page in pages}) != total:
            raise RuntimeError(f"{label}: repeated or missing step page")
        if label == "area":
            trace = checked([str(CLI), "run", str(BUNDLE), "--flash-file",
                             str(trace_flash), "--load-state", str(answer),
                             "--keys", "enter wait=300", "--max-cycles",
                             "700000000", "--trace-range",
                             f"{focus_steps:08x}..{focus_steps + 4:08x}"],
                            work / "area-native-trace.log")
            if f"N {focus_steps:08x}:" not in trace:
                raise RuntimeError("original native focus_steps was not traced")
        returned = guest(work, f"{label}-return", flash, state,
                         "enter wait=300", 450_000_000)
        returned_screen = work / f"archive-xip-{label}-return.png"
        answer_screen = source / f"archive-xip-{label}-result.png"
        if pixels(returned_screen) != pixels(answer_screen):
            raise RuntimeError(f"{label}: step viewer did not return to answer")
        after = word(returned, flash, data("evo_diagnostic_missing_calls"),
                     f"{label}-after")
        if before != after or flash.read_bytes()[
                archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: placeholder call or changed XIP image")
        quit_state = guest(work, f"{label}-quit", flash, returned,
                           "yequ wait=300", 300_000_000)
        if (word(quit_state, flash, 0x2009c798, f"{label}-quit-marker") != 0x71 or
                word(quit_state, flash, 0x200a75e0, f"{label}-slot") !=
                0x00674390 or
                word(quit_state, flash, 0x2009b21c, f"{label}-released") != 0):
            raise RuntimeError(f"{label}: Quit failed to restore SmartPad")
        sessions = session_records(flash.read_bytes())
        saved = ([row["text"] for row in parse_record(
            max(sessions, key=lambda item: item["generation"])["bytes"])["rows"]]
                 if sessions else [])
        expected = cards["cases"][label]["exact_result"]
        if not saved or saved[-1] != expected:
            raise RuntimeError(f"{label}: steps answer not saved on Quit")
        results[label] = {
            "page_count": total,
            "pages": pages,
            "native_focus_steps_traced": label == "area",
            "placeholder_service_calls_before": before,
            "placeholder_service_calls_after": after,
            "answer_restored": True,
            "saved_answer": expected,
            "normal_quit_restored_smartpad": True,
            "archive_image_unchanged": True,
            "guest_resets": 0,
        }
        print(f"{label}: {total} pages", flush=True)
    report = {
        "firmware_version": "7.1.0.4421",
        "emulator_only": True,
        "native_image_sha256": image_sha,
        "native_focus_steps_address": f"0x{focus_steps:08x}",
        "cases": results,
        "all_cases_passed": len(results) == len(FIRST_PAGES),
        "physical_hardware": "untested",
    }
    (run / "callback-application-steps-summary.json").write_text(
        json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
