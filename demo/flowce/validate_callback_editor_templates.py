"""Replay standard FlowCE's multi-field math templates through SmartPad."""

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

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.probe_main_session_archive import records as session_records
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_cancel import last_lines
from demo.flowce.validate_xip_on_irq import symbol


# Host strings: pinned FlowCE v2.4 hostgiac-phase0 with -k -p, not raw Giac -p.
CASES = {
    "definite_integral": {
        "menu": "down right", "template": "integrate(,x,,)",
        "fill": "xton up 1 down 0", "expression": "integrate(x,x,0,1)",
        "answer": "1/2", "host": "1/2  ~ 0.5",
        "template_screen": "241613ab269ad17cdf6d1e3155e2e9b0482ea9faf3d3844c64dc6e8f74f09907",
        "result_screen": "76c5ac093b5f150535c2458088a094b9fb72348e3660d1c4fdaabde97d015f13",
    },
    "sum": {
        "menu": "down down right", "template": "sum(,k,,)",
        "fill": "xton up 3 down down 1", "expression": "sum(x,k,1,3)",
        "answer": "3*x", "host": "3*x",
        "template_screen": "02c88667069ae6fc59d93bc78bbe21599f8e86d8df070a456cda2874bb45e257",
        "result_screen": "c0472b7d28a27ec198c4ef53e55279a6b1a782830ca9850eda341b8a0da42794",
    },
    "limit": {
        "menu": "down down", "template": "limit(,x,)",
        "fill": "xton down 0", "expression": "limit(x,x,0)",
        "answer": "0", "host": "0",
        "template_screen": "c399d97986f462a3655226bdede57ee18c3868df345e8eb455328efd89e365d7",
        "result_screen": "a9977f6d80a30576a11d1d79a264995e884b1f4d4c71e925f544dc111b638aff",
    },
    "log_base": {
        "menu": "down down down", "template": "logb(,)",
        "fill": "2 right 8", "expression": "logb(8,2)",
        "answer": "3", "host": "3",
        "template_screen": "da41598eebc83ac561935b96f7f3eb58a1ed580c64cf1e48236dd2dd0680d542",
        "result_screen": "978810b119aaffcee434fa9ad14991be9f9d9b62241fa747d7bbd48608ab1a7b",
    },
    "nth_root": {
        "menu": "down down down right", "template": "surd(,)",
        "fill": "8 up 3", "expression": "surd(8,3)",
        "answer": "2", "host": "2",
        "template_screen": "5255988ffb2dc46cd8e1bbeefc4044bbc975ce157faf203f3ec098c7057a875c",
        "result_screen": "c3c0c9de16b4716942d548510268412fcd18995981859bf8a2da218ee31354d0",
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    image = (run / "attempt-0.bin").read_bytes()
    image_hash = hashlib.sha256(image).hexdigest()
    if (not startup.get("callback_fiber_trial") or
            not callback.get("callback_graph_quit_saved") or
            callback.get("image_sha256") != image_hash):
        raise RuntimeError("requires the validated full callback image")
    delta = (int(startup["actual_data_base"], 16) -
             int(startup["linked_data_base"], 16))
    elf = run / "attempt-0.elf"
    data = lambda name: symbol(elf, name) + delta
    edit_at = data("_ZL9Edit_Line")
    missing_at = data("evo_diagnostic_missing_calls")
    archive = int(startup["archive_address"], 16)
    work = run / "callback-editor-templates"
    work.mkdir(exist_ok=True)
    source = run / "startup-progress-0.state"

    def raw(flash: pathlib.Path, state: pathlib.Path,
            address: int, length: int, label: str) -> bytes:
        return dump_state(state, flash, address, address + length,
                          work / f"{label}.bin")

    def word(flash: pathlib.Path, state: pathlib.Path,
             address: int, label: str) -> int:
        return int.from_bytes(raw(flash, state, address, 4, label), "little")

    before_missing = word(run / "before-smartpad.flash", source,
                          missing_at, "missing-before")
    report = {}
    for label, spec in CASES.items():
        if spec["answer"] != spec["host"].split("  ~ ", 1)[0]:
            raise RuntimeError(f"{label}: frozen host answer and guest target differ")
        flash = work / f"{label}.flash"
        shutil.copyfile(run / "before-smartpad.flash", flash)
        template = guest(work, f"{label}-template", flash, source,
                         f"5 wait=300 math {spec['menu']} enter wait=500",
                         850_000_000)
        pointer = word(flash, template, edit_at, f"{label}-edit-pointer")
        if not 0x20000000 <= pointer < 0x20180000:
            raise RuntimeError(f"{label}: invalid editor pointer {pointer:#x}")
        inserted = raw(flash, template, pointer, 64, f"{label}-template-edit").split(
            b"\0", 1)[0].decode("latin1")
        template_screen = work / f"archive-xip-{label}-template.png"
        template_hash = hashlib.sha256(template_screen.read_bytes()).hexdigest()
        if inserted != spec["template"] or template_hash != spec["template_screen"]:
            raise RuntimeError(f"{label}: original math template changed: {inserted!r}")
        evaluated = guest(work, f"{label}-result", flash, template,
                          f"{spec['fill']} enter wait=700", 950_000_000)
        lines = last_lines(work, evaluated, flash, data, f"{label}-result")
        result_screen = work / f"archive-xip-{label}-result.png"
        result_hash = hashlib.sha256(result_screen.read_bytes()).hexdigest()
        missing = word(flash, evaluated, missing_at, f"{label}-missing-after")
        if (lines != [spec["expression"], spec["answer"]] or
                result_hash != spec["result_screen"] or
                missing != before_missing):
            raise RuntimeError(f"{label}: template calculation differs: {lines!r}")
        quit_state = guest(work, f"{label}-quit", flash, evaluated,
                           "yequ wait=300", 400_000_000)
        if (word(flash, quit_state, 0x2009c798, f"{label}-quit-marker") != 0x71 or
                word(flash, quit_state, 0x200a75e0, f"{label}-quit-slot") != 0x00674390 or
                word(flash, quit_state, 0x2009b21c, f"{label}-quit-allocation") != 0 or
                not session_records(flash.read_bytes()) or
                flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image):
            raise RuntimeError(f"{label}: Quit, session, or XIP image differed")
        report[label] = {
            "template": inserted,
            "expression": lines[0],
            "guest_answer": lines[1],
            "pinned_host_flowce_answer": spec["host"],
            "template_screen_sha256": template_hash,
            "result_screen_sha256": result_hash,
            "placeholder_service_calls_before": before_missing,
            "placeholder_service_calls_after": missing,
            "normal_quit_restored_smartpad": True,
            "guest_reset_count": 0,
        }
        if label in ("definite_integral", "sum", "nth_root"):
            shutil.copyfile(template_screen,
                            ROOT / f"docs/flowce/evidence/flowevo-callback-editor-{label}-template.png")
            shutil.copyfile(result_screen,
                            ROOT / f"docs/flowce/evidence/flowevo-callback-editor-{label}-result.png")
        print(f"{label}: {lines}", flush=True)
    summary = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "physical_hardware_tested": False,
        "native_image_sha256": image_hash,
        "host_reference": "pinned FlowCE v2.4 hostgiac-phase0 -k -p",
        "cases": report,
        "all_cases_passed": True,
        "guest_reset_count": 0,
    }
    (work / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (ROOT / "demo/flowce/evidence/flowevo-callback-editor-templates.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"work_dir: {work}")


if __name__ == "__main__":
    main()
