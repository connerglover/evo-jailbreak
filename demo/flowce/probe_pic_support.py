"""Compile the current FlowEVO platform shims with r9-relative data access.

These shims are still diagnostic: several use fixed OS and scratch addresses.
The purpose is to identify remaining non-PIC code after the FlowCE source
objects themselves compile with PIC.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
OUT = ROOT / ".build/flowce/phase3"
STARTUP = ROOT / ".build/flowce/main-startup"
BUILD = ROOT / ".build/flowce/pic-objects/support"
PIC = ["-fPIC", "-msingle-pic-base", "-mpic-register=r9"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nontext-data", action="store_true")
    args = parser.parse_args()
    build = (ROOT / ".build/flowce/pic-objects-nontext/support"
             if args.nontext_data else BUILD)
    pic = PIC + (["-mno-pic-data-is-text-relative"] if args.nontext_data else [])
    build.mkdir(parents=True, exist_ok=True)
    units = [
        ("ui_gfx", OUT / "src/ui_gfx.c", ["-DEVO_ARM", "-DTICE", "-I", str(OUT / "src")]),
        ("ui_font", OUT / "src/ui_font.c", ["-DEVO_ARM", "-DTICE", "-I", str(OUT / "src")]),
        ("ui_fontdata", OUT / "src/ui_fontdata.c", ["-DEVO_ARM", "-DTICE", "-I", str(OUT / "src")]),
        ("phase3_main_display", DEMO / "phase3_main_display.c", ["-I", str(OUT / "src")]),
        ("phase3_main_clock", DEMO / "phase3_main_clock.c", ["-I", str(DEMO)]),
        ("phase4_services", DEMO / "phase4_services.c", ["-I", str(DEMO)]),
        ("phase3_main_fiber", DEMO / "phase3_main_fiber.c", []),
        ("phase3_main_direct_input", DEMO / "phase3_main_input.c",
         ["-DEVO_MAIN_DIRECT_POLL", "-DEVO_MAIN_RAM_RESTORE_TRIAL",
          "-I", str(OUT / "src")]),
        ("phase3_main_guest_runtime", DEMO / "phase3_main_guest_runtime.c",
         ["-DEVO_MAIN_DIRECT_POLL", "-DEVO_MAIN_RAM_RESTORE_TRIAL",
          "-DEVO_MAIN_RAM_FILE_TRIAL", "-DEVO_MAIN_ARCHIVE_FILE_TRIAL",
          "-DEVO_MAIN_OS_STACK_TRIAL", "-I", str(DEMO)]),
        ("phase3_main_diagnostic_stubs", DEMO / "phase3_main_diagnostic_stubs.c",
         ["-DEVO_MAIN_DIRECT_POLL", "-DEVO_MAIN_RAM_RESTORE_TRIAL",
          "-DEVO_MAIN_RAM_FILE_TRIAL", "-DEVO_MAIN_ARCHIVE_FILE_TRIAL",
          "-DEVO_MAIN_OS_STACK_TRIAL", "-I", str(DEMO)]),
        ("phase3_main_archive", DEMO / "phase3_main_archive.c", ["-I", str(STARTUP)]),
    ]
    if args.nontext_data:
        # The owned-data main trial does not link the Archive file adapter.
        # Its generated prefix header belongs to a separate storage trial.
        units = [item for item in units if item[0] != "phase3_main_archive"]
    report = []
    for name, source, extra in units:
        target = build / f"{name}.o"
        result = subprocess.run(
            ["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
             "-ffreestanding", "-fno-builtin", "-ffunction-sections", "-fdata-sections",
             *pic, *extra, "-c", str(source), "-o", str(target)],
            cwd=ROOT, capture_output=True, text=True)
        if result.returncode and target.exists():
            target.unlink()
        report.append({"unit": name, "ok": result.returncode == 0,
                       "error": result.stderr[-700:] if result.returncode else ""})
    output = {"units": report, "passed": sum(item["ok"] for item in report),
              "source_count": len(report), "guest_executed": False}
    (build.parent / "support-report.json").write_text(json.dumps(output, indent=2) + "\n",
                                                       encoding="utf-8")
    print(f"{output['passed']}/{len(report)} platform shim units compiled with PIC")
    for item in report:
        if not item["ok"]:
            print(f"FAIL {item['unit']}: {item['error']}")
    if output["passed"] != len(report):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
