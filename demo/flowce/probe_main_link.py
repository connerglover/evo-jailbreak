"""Audit the pinned standard FlowCE main1 link against the Evo ARM runtime.

This intentionally reports missing platform services; a compiled object set is
not a runnable app. It never edits the pinned upstream checkout.
"""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
BUILD = ROOT / ".build/flowce"
OUT = BUILD / "phase3"
AUDIT = BUILD / "main-link"
UI = BUILD / "upstream-ui"


def checked(command: list[str]) -> None:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"command failed: {command[:5]}\n{result.stderr[-2000:]}")


def main() -> None:
    AUDIT.mkdir(parents=True, exist_ok=True)
    if not (OUT / "obj/phase3_eval.o").is_file():
        raise RuntimeError("run python demo/flowce/link_phase3.py --compile-all first")
    checked([sys.executable, str(DEMO / "probe_upstream_ui.py"), "--all"])
    units = json.loads((UI / "report.json").read_text(encoding="utf-8"))
    if len(units) != 22 or any(not unit["ok"] for unit in units):
        raise RuntimeError("top-level FlowCE units did not all compile")
    sources = [UI / f"{unit['unit']}.o" for unit in units]
    for stem in ("ui_gfx", "ui_font", "ui_fontdata"):
        object_path = AUDIT / f"{stem}.o"
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                 "-fdata-sections", "-DEVO_ARM", "-DTICE", "-I",
                 str(OUT / "src"), "-c", str(OUT / "src" / f"{stem}.c"),
                 "-o", str(object_path)])
        sources.append(object_path)
    display = AUDIT / "phase3_main_display.o"
    checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
             "-ffreestanding", "-fno-builtin", "-ffunction-sections",
             "-fdata-sections", "-I", str(OUT / "src"), "-c",
             str(DEMO / "phase3_main_display.c"), "-o", str(display)])
    sources.append(display)
    keyboard = AUDIT / "phase3_main_input.o"
    checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
             "-ffreestanding", "-fno-builtin", "-ffunction-sections",
             "-fdata-sections", "-I", str(OUT / "src"), "-c",
             str(DEMO / "phase3_main_input.c"), "-o", str(keyboard)])
    sources.append(keyboard)
    clock = AUDIT / "phase3_main_clock.o"
    services = AUDIT / "phase4_services.o"
    for source, target in ((DEMO / "phase3_main_clock.c", clock),
                           (DEMO / "phase4_services.c", services)):
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                 "-fdata-sections", "-I", str(DEMO), "-c", str(source),
                 "-o", str(target)])
        sources.append(target)
    fiber_runtime = AUDIT / "phase3_main_fiber.o"
    checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
             "-ffreestanding", "-fno-builtin", "-ffunction-sections",
             "-fdata-sections", "-c", str(DEMO / "phase3_main_fiber.c"),
             "-o", str(fiber_runtime)])
    sources.append(fiber_runtime)
    fiber_entry = AUDIT / "phase3_main_fiber_entry.o"
    checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
             "-c", str(DEMO / "phase3_main_fiber_entry.S"),
             "-o", str(fiber_entry)])
    sources.append(fiber_entry)
    for group in ("giac", "ustl", "tommath"):
        sources.extend(sorted((OUT / "obj" / group).glob("*.o")))
    if len(sources) != 201:
        raise RuntimeError(f"incomplete FlowCE object set: {len(sources)}")
    elf = AUDIT / "flowevo-main1.elf"
    command = ["arm-none-eabi-g++", "-mcpu=cortex-m33", "-mthumb", "-nostartfiles",
               "-specs=nosys.specs", f"-Wl,-T,{DEMO / 'phase3_guest.ld'}",
               "-Wl,--defsym=__image_base=0x00e00000", "-Wl,--gc-sections",
               "-Wl,-e,_Z5main1v", f"-Wl,-Map,{AUDIT / 'flowevo-main1.map'}",
               "-o", str(elf), *map(str, sources), "-Wl,--start-group",
               "-lc", "-lm", "-lgcc", "-lnosys", "-Wl,--end-group"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    log = AUDIT / "flowevo-main1-link.log"
    log.write_text(result.stdout + result.stderr, encoding="utf-8")
    missing = sorted(set(re.findall(r"undefined reference to [`']([^']+)'",
                                    result.stderr)))
    if result.returncode and not missing:
        raise RuntimeError(f"main1 link failed for a non-service reason: {log}")
    report = {"flowce_units": len(units), "object_count": len(sources),
              "entry_symbol": "_Z5main1v", "linked": result.returncode == 0,
              "missing_services": missing, "missing_count": len(missing),
              "log": str(log.relative_to(ROOT))}
    (AUDIT / "report.json").write_text(json.dumps(report, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
