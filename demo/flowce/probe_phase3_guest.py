"""Validate native Giac math or calculator-key UI through guest SmartPad.

This is an emulator-only, address-fixed experiment. It must not be transferred
to physical hardware: the trial RAM/heap/stack regions are not OS reservations.
"""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import json
import argparse
import hashlib
import os
import re
import subprocess
import tempfile
import shutil
import struct

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(DEMO))
from probe_phase3 import CXX, OUT
sys.path.insert(0, str(ROOT / "tools"))
from pack_module import package
from validate_launcher_hook import check_firmware, read_word
from validate_shell import checked

BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
MPY = ROOT / ".build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe"
EMU = ROOT.parent / "ti84evo-emu"
HEADER = 16


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--break-at", help="stop before this Thumb address, for GDB diagnosis")
    parser.add_argument("--watch-address",
                        help="stop after a guest write to this address for diagnosis")
    parser.add_argument("--ui", action="store_true",
                        help="exercise calculator key entry and display with native Giac")
    parser.add_argument("--flowce-splash", action="store_true",
                        help="also execute pinned FlowCE's real splash renderer on first entry")
    parser.add_argument("--flowce-answer", action="store_true",
                        help="run calculator input through pinned FlowCE answer logic")
    parser.add_argument("--flowce-math", action="store_true",
                        help="draw input and answer with pinned FlowCE 2D math code")
    parser.add_argument("--flowce-edit", action="store_true",
                        help="edit a fraction with pinned FlowCE structural key code")
    parser.add_argument("--main-display", action="store_true",
                        help="exercise the Evo adapter for FlowCE legacy screen calls")
    parser.add_argument("--ce-input", action="store_true",
                        help="exercise FlowCE GetKey codes through SmartPad fiber events")
    parser.add_argument("--main-startup", action="store_true",
                        help="launch upstream main1 with diagnostic-only missing services")
    parser.add_argument("--main-key", action="store_true",
                        help="trace one key through upstream main1 and record the host lifecycle")
    parser.add_argument("--main-direct", action="store_true",
                        help="diagnostic main1 takeover with direct keypad polling")
    parser.add_argument("--main-fiber", action="store_true",
                        help="emulator trial: owned PIC main1 across SmartPad callbacks")
    parser.add_argument("--fiber", action="store_true",
                        help="exercise a blocking input loop across SmartPad callbacks")
    args = parser.parse_args()
    pic_trial = os.environ.get("EVO_MAIN_PIC_TRIAL") == "1"
    owned_pic_data_trial = os.environ.get("EVO_MAIN_PIC_OWNED_DATA_TRIAL") == "1"
    owned_work_trial = os.environ.get("EVO_MAIN_PIC_OWNED_WORK_TRIAL") == "1"
    xip_reloc_trial = os.environ.get("EVO_MAIN_XIP_RELOC_TRIAL") == "1"
    xip_scan_trial = os.environ.get("EVO_MAIN_XIP_SCAN_TRIAL") == "1"
    on_trial = os.environ.get("EVO_MAIN_ON_TRIAL") == "1"
    irq13_mask_trial = os.environ.get("EVO_MAIN_IRQ13_MASK_TRIAL") == "1"
    rtc_set_trial = os.environ.get("EVO_MAIN_RTC_SET_TRIAL") == "1"
    battery_trial = os.environ.get("EVO_MAIN_BATTERY_TRIAL") == "1"
    battery_cache_trial = os.environ.get("EVO_MAIN_BATTERY_CACHE_TRIAL") == "1"
    if battery_trial and battery_cache_trial:
        raise RuntimeError("choose one battery service trial")
    os_matrix_trial = os.environ.get("EVO_MAIN_OS_MATRIX_TRIAL") == "1"
    os_equation_mirror_trial = os.environ.get("EVO_MAIN_OS_EQUATION_MIRROR_TRIAL") == "1"
    bool_latch_control = os.environ.get("EVO_MAIN_BOOL_LATCH_CONTROL_TRIAL") == "1"
    oom_trial = os.environ.get("EVO_MAIN_OOM_TRIAL") == "1"
    heap_bytes = int(os.environ.get("EVO_MAIN_HEAP_BYTES_TRIAL", "100000"))
    oom_headroom = int(os.environ.get("EVO_MAIN_OOM_HEADROOM_TRIAL", "24576"))
    if oom_trial and not 8192 <= oom_headroom < heap_bytes:
        raise RuntimeError("OOM headroom trial must fit inside the bounded heap")
    if heap_bytes != 100000 and not (owned_work_trial and
                                      100000 < heap_bytes <= 250000 and
                                      heap_bytes % 16 == 0):
        raise RuntimeError("larger heap trial requires aligned owned work memory")
    if owned_pic_data_trial and not pic_trial:
        raise RuntimeError("owned PIC data trial requires EVO_MAIN_PIC_TRIAL=1")
    if owned_work_trial and not owned_pic_data_trial:
        raise RuntimeError("owned PIC work trial requires owned PIC data")
    if xip_reloc_trial and not owned_work_trial:
        raise RuntimeError("XIP relocation trial requires owned PIC work mode")
    if xip_scan_trial and not xip_reloc_trial:
        raise RuntimeError("XIP scanner trial requires XIP relocation mode")
    if on_trial and not (xip_scan_trial and (args.main_direct or args.main_fiber)):
        raise RuntimeError("ON trial requires XIP scanner and a main-loop input mode")
    if irq13_mask_trial and not (xip_scan_trial and args.main_direct):
        raise RuntimeError("IRQ 13 mask trial requires XIP scanner and direct polling")
    if rtc_set_trial and not (xip_scan_trial and (args.main_direct or args.main_fiber)):
        raise RuntimeError("RTC set trial requires XIP scanner and a main-loop input mode")
    if oom_trial and not (xip_scan_trial and (args.main_direct or args.main_fiber)):
        raise RuntimeError("OOM trial requires XIP scanner and a main-loop input mode")
    if bool_latch_control and not args.main_direct:
        raise RuntimeError("boolean latch control requires direct keypad polling")
    if pic_trial and not (args.main_direct or args.main_fiber):
        raise RuntimeError("PIC main trial requires --main-direct or --main-fiber")
    if args.main_fiber and not (pic_trial and owned_pic_data_trial and
                                owned_work_trial and xip_reloc_trial and xip_scan_trial):
        raise RuntimeError("main fiber requires scanner and relocated owned PIC work")
    if args.main_key:
        args.main_startup = True
    if args.main_direct:
        args.main_startup = True
    if args.main_fiber:
        args.main_startup = True
    if sum((args.main_key, args.main_direct, args.main_fiber)) > 1:
        parser.error("choose one main1 input mode")
    if args.main_startup:
        if args.fiber or args.flowce_splash or args.flowce_math or args.flowce_edit or args.main_display or args.ce_input or args.flowce_answer:
            parser.error("main startup is a separate diagnostic guest probe")
        args.ui = True
    if args.fiber and args.flowce_splash:
        parser.error("fiber and splash are separate guest probes")
    if args.flowce_edit:
        args.flowce_math = True
    if args.main_display:
        args.flowce_math = True
    if args.ce_input and (args.fiber or args.flowce_math or args.flowce_splash):
        parser.error("CE key adapter is a separate guest probe")
    if args.ce_input:
        args.flowce_answer = True
    if args.flowce_math:
        if args.fiber:
            parser.error("math renderer and fiber are separate guest probes")
        args.flowce_splash = True
        args.flowce_answer = True
    if args.flowce_splash or args.flowce_answer or args.fiber or args.ce_input:
        args.ui = True
    check_firmware(BUNDLE)
    if not (OUT / "obj/phase3_eval.o").is_file() or not MPY.is_file():
        raise RuntimeError("run python demo/flowce/link_phase3.py --compile-all first")
    out = pathlib.Path(tempfile.mkdtemp(prefix="giac-guest-", dir=ROOT / ".build/flowce"))
    entry = out / "entry.o"
    runtime = out / "runtime.o"
    entry_source = DEMO / "phase3_guest_entry.S"
    if args.ui:
        entry_source = out / "ui_entry.S"
        entry_source.write_text((DEMO / "phase4_entry.S").read_text(encoding="ascii")
                                .replace("0x200abef0", "0x2016fff0"), encoding="ascii")
    checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os", "-c",
             str(entry_source), "-o", str(entry)], ROOT)
    checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
             "-ffreestanding", "-fno-builtin", "-ffunction-sections",
             "-fdata-sections", *(["-DEVO_GIAC_UI"] if args.ui else []),
             *(["-DEVO_FLOWCE_SPLASH"] if args.flowce_splash else []),
             "-c", str(DEMO / "phase3_guest_runtime.c"),
             "-o", str(runtime)], ROOT)
    evaluator = out / "guest_eval.o"
    checked([CXX[0], "-I", str(OUT), *CXX[1:],
             *(["-DEVO_GIAC_UI"] if args.ui else []),
             *(["-DEVO_FLOWCE_ANSWER"] if args.flowce_answer else []),
             "-c", str(DEMO / "phase3_guest_eval.cc"), "-o", str(evaluator)], ROOT)
    link_stubs = OUT / "obj/phase3_link_stubs.o"
    if args.main_display or args.ce_input:
        link_stubs = out / "link_stubs.o"
        checked([CXX[0], "-I", str(OUT), *CXX[1:],
                 *(["-DEVO_MAIN_DISPLAY"] if args.main_display else []),
                 *(["-DEVO_MAIN_INPUT", "-DEVO_MAIN_CLOCK"] if args.ce_input else []), "-c",
                 str(DEMO / "phase3_link_stubs.cc"),
                 "-o", str(link_stubs)], ROOT)
    ui_objects = []
    if args.ui:
        font_source = ROOT / ".build/flowce/phase4/phase4_font.c"
        if not font_source.is_file():
            checked([sys.executable, str(DEMO / "build_phase4.py")], ROOT)
        ui = out / "ui.o"
        ui_source = DEMO / ("phase3_ce_input_ui.cc" if args.ce_input else
                            "phase3_fiber_ui.cc" if args.fiber else
                            "phase3_guest_ui.cc")
        checked([*CXX, "-I", str(DEMO),
                 *(["-DEVO_FLOWCE_SPLASH"] if args.flowce_splash else []),
                 *(["-DEVO_FLOWCE_MATH"] if args.flowce_math else []),
                 *(["-DEVO_FLOWCE_EDIT"] if args.flowce_edit else []),
                 "-c", str(ui_source),
                 "-o", str(ui)], ROOT)
        ui_objects.append(ui)
        if args.fiber or args.ce_input:
            fiber_entry = out / "fiber_entry.o"
            checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                     "-c", str(DEMO / ("phase3_main_fiber_entry.S" if args.ce_input
                                       else "phase3_fiber_entry.S")),
                     "-o", str(fiber_entry)], ROOT)
            ui_objects.append(fiber_entry)
        if args.ce_input:
            fiber_runtime = out / "main_fiber.o"
            checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                     "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                     "-fdata-sections", "-c", str(DEMO / "phase3_main_fiber.c"),
                     "-o", str(fiber_runtime)], ROOT)
            ui_objects.append(fiber_runtime)
            ce_input = out / "main_input.o"
            checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                     "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                     "-fdata-sections", "-I", str(OUT / "src"),
                     "-c", str(DEMO / "phase3_main_input.c"),
                     "-o", str(ce_input)], ROOT)
            ui_objects.append(ce_input)
            clock = out / "main_clock.o"
            checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                     "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                     "-fdata-sections", "-I", str(DEMO),
                     "-c", str(DEMO / "phase3_main_clock.c"),
                     "-o", str(clock)], ROOT)
            ui_objects.append(clock)
        for source in (DEMO / "phase4_services.c", font_source):
            target = out / (source.stem + ".o")
            checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                     "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                     "-fdata-sections", "-I", str(DEMO), "-c", str(source),
                     "-o", str(target)], ROOT)
            ui_objects.append(target)
    if args.flowce_splash:
        checked([sys.executable, str(DEMO / "probe_upstream_ui.py"),
                 "--units", "focus_menu"], ROOT)
        ui_objects.append(ROOT / ".build/flowce/upstream-ui/focus_menu.o")
        splash = out / "flowce_splash.o"
        checked([CXX[0], "-I", str(OUT), "-I", str(DEMO), *CXX[1:],
                 "-c", str(DEMO / "phase3_flowce_splash.cc"),
                 "-o", str(splash)], ROOT)
        ui_objects.append(splash)
        for stem in ("ui_gfx", "ui_font", "ui_fontdata"):
            target = out / f"{stem}.o"
            checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                     "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                     "-fdata-sections", "-DEVO_ARM", "-DTICE", "-I",
                     str(OUT / "src"), "-c", str(OUT / "src" / f"{stem}.c"),
                     "-o", str(target)], ROOT)
            ui_objects.append(target)
    if args.flowce_answer:
        checked([sys.executable, str(DEMO / "probe_upstream_ui.py"),
                 "--units", "answer,steps,tiinput_glue,tiinput"], ROOT)
        ui_objects.extend(ROOT / ".build/flowce/upstream-ui" / f"{stem}.o"
                          for stem in ("answer", "steps", "tiinput_glue", "tiinput"))
    if args.flowce_math:
        checked([sys.executable, str(DEMO / "probe_upstream_ui.py"),
                 "--units", "mathinput,ui_math" + (",mathedit" if args.flowce_edit else "")], ROOT)
        ui_objects.extend(ROOT / ".build/flowce/upstream-ui" / f"{stem}.o"
                          for stem in ("mathinput", "ui_math"))
        if args.flowce_edit:
            ui_objects.append(ROOT / ".build/flowce/upstream-ui/mathedit.o")
        math = out / "flowce_math.o"
        checked([CXX[0], "-I", str(OUT), "-I", str(DEMO), *CXX[1:],
                 *(["-DEVO_MAIN_DISPLAY"] if args.main_display else []),
                 "-c", str(DEMO / "phase3_flowce_math.cc"),
                 "-o", str(math)], ROOT)
        ui_objects.append(math)
    if args.main_display:
        display = out / "main_display.o"
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                 "-fdata-sections", "-I", str(OUT / "src"),
                 "-c", str(DEMO / "phase3_main_display.c"),
                 "-o", str(display)], ROOT)
        ui_objects.append(display)
    source = out / "GIACTXT.py"
    source.write_text("# Native storage carrier; do not import.\n", encoding="ascii")
    mpy = out / "GIACTXT.mpy"
    checked([str(MPY), "-mcache-lookup-bc", "-msmall-int-bits=31", "-s", "GIACTXT.py",
             "-o", str(mpy), str(source)], ROOT)
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], EMU, env)
    checked(["cargo", "build", "--release", "--bin", "evo-jailbreak",
             "--bin", "send_native"], ROOT, env)
    cli = str(EMU / "target/release/evo-cli.exe")
    native_sender = str(EMU / "target/release/send_native.exe")
    sender = str(EMU / "target/release/evo-jailbreak.exe")
    objects = [entry, runtime, evaluator, link_stubs,
               OUT / "obj/phase3_disabled_features.o", *ui_objects]
    objects += sorted((OUT / "obj/giac").glob("*.o"))
    objects += sorted((OUT / "obj/ustl").glob("*.o"))
    objects += sorted((OUT / "obj/tommath").glob("*.o"))
    expected_objects = (175 + (3 if args.ui else 0) + (5 if args.flowce_splash else 0) +
                        (4 if args.flowce_answer else 0) +
                        (1 if args.fiber or args.ce_input else 0) +
                        (3 if args.ce_input else 0) +
                        (3 if args.flowce_math else 0) + (1 if args.flowce_edit else 0) +
                        (1 if args.main_display else 0))
    if len(objects) != expected_objects:
        raise RuntimeError(f"incomplete object set: {len(objects)}")
    base = 0x00ee2f60 if args.ui else 0x00ee3c60
    selected = None
    for attempt in range(4):
        elf = out / f"attempt-{attempt}.elf"
        binary = out / f"attempt-{attempt}.bin"
        if args.main_startup:
            checked([sys.executable, str(DEMO / "probe_main_startup.py"),
                     "--base", f"0x{base:x}",
                     *(["--direct-poll"] if args.main_direct else []),
                     *(["--callback-fiber"] if args.main_fiber else []),
                     *(["--pic"] if pic_trial else [])], ROOT)
            shutil.copy2(ROOT / ".build/flowce/main-startup/flowevo-main1-diagnostic.elf", elf)
            shutil.copy2(ROOT / ".build/flowce/main-startup/flowevo-main1-diagnostic.bin", binary)
        else:
            link_command = ["arm-none-eabi-g++", "-mcpu=cortex-m33", "-mthumb",
                     "-nostartfiles", "-specs=nosys.specs",
                     f"-Wl,-T,{DEMO / 'phase3_guest.ld'}",
                     f"-Wl,--defsym=__image_base=0x{base:x}", "-Wl,--gc-sections",
                     f"-Wl,-Map,{out / f'attempt-{attempt}.map'}", "-o", str(elf),
                     *map(str, objects), "-Wl,--start-group", "-lc", "-lm", "-lgcc",
                     "-lnosys", "-Wl,--end-group"]
            linked = subprocess.run(link_command, cwd=ROOT, capture_output=True, text=True)
            (out / f"attempt-{attempt}-link.log").write_text(linked.stdout + linked.stderr)
            if linked.returncode:
                errors = [line for line in linked.stderr.splitlines()
                          if "undefined reference" in line or "multiple definition" in line or
                          "overflowed" in line or "region" in line]
                raise RuntimeError(f"guest link failed: {errors[:20]}; "
                                   f"full log: {out / f'attempt-{attempt}-link.log'}")
            checked(["arm-none-eabi-objcopy", "-O", "binary", str(elf), str(binary)], ROOT)
        image = binary.read_bytes()
        image_ceiling = 2_100_000 if owned_pic_data_trial else 2_000_000
        if not (1_000_000 < len(image) < image_ceiling):
            raise RuntimeError(f"unexpected guest Giac image length: {len(image)}")
        hits = []
        # Archive placement moves with carrier length. Try the measured
        # word-aligned classes first, then the remaining positions.
        candidates = ((16, 2), (8, 2), (12, 2), (20, 2), (24, 2),
                      (16, 6), (16, 10), (16, 14), (4, 2), (8, 6)) if pic_trial else (
                          (4, 2), (8, 2), (8, 6), (12, 2),
                          (4, 0), (4, 1), (4, 3), (4, 4))
        for total, padding in candidates:
            native = out / f"attempt-{attempt}-pad-{total}-{padding}.8mp2"
            native.write_bytes(package("GIACTXT", mpy.read_bytes() + bytes(padding) +
                                       image + bytes(total - padding)))
            flash = out / f"attempt-{attempt}-pad-{total}-{padding}.flash"
            checked([cli, "provision", str(BUNDLE), "--flash-file", str(flash)], ROOT)
            sent = out / f"attempt-{attempt}-pad-{total}-{padding}.state"
            checked([native_sender, str(BUNDLE), str(flash), str(native), str(sent)], ROOT)
            array = flash.read_bytes()[HEADER:HEADER + (16 << 20)]
            at = array.find(image)
            if (at >= 0 and array.find(image, at + 1) < 0 and
                    at % (16 if pic_trial else 8) == 0):
                hits.append((at, flash, sent, native, elf, image))
                break
        if not hits:
            raise RuntimeError(f"attempt {attempt}: no unique aligned Archive image")
        actual, flash, sent, native, elf, image = hits[0]
        print(f"attempt {attempt}: linked {base:#010x}, archived {actual:#010x}, bytes {len(image)}", flush=True)
        if actual == base or xip_reloc_trial:
            selected = hits[0]
            break
        base = actual
    if selected is None:
        raise RuntimeError("address-fixed image did not converge in four iterations")
    actual, flash, sent, native, elf, image = selected
    if xip_scan_trial:
        hook = out / "xip_scan_hook.c"
        template = (DEMO / "xip_scan_hook_template.c").read_text(encoding="ascii")
        image_hash = 2166136261
        for byte in image:
            image_hash = ((image_hash ^ byte) * 16777619) & 0xffffffff
        template = template.replace("__IMAGE_BYTES__", str(len(image)))
        template = template.replace("__IMAGE_HASH__", f"0x{image_hash:08x}")
        for index in range(4):
            word = int.from_bytes(image[index * 4:index * 4 + 4], "little")
            template = template.replace(f"__SIG{index}__", f"0x{word:08x}")
        hook.write_text(template, encoding="ascii")
    else:
        hook = out / "hook.S"
        template = (DEMO / "xip_hook_template.S").read_text(encoding="ascii")
        hook.write_text(template.replace("cmp r2, #97", "cmp r2, #79")
                        .replace("__CODE_BASE__", f"0x{actual:08x}")
                        .replace("__CODE_POINTER__", f"0x{actual | 1:08x}")
                        .replace("__FIRST_WORD__", f"0x{int.from_bytes(image[:4], 'little'):08x}"),
                        encoding="ascii")
    program = out / ("XIPSCAN.py" if xip_scan_trial else "XIPLONG.py")
    checked([sys.executable, str(ROOT / "tools/build.py"), str(hook),
             "--output", str(program)], ROOT)
    installed_source = out / "installed.state"
    checked([sender, str(BUNDLE), str(flash), str(program),
             "XIPSCAN" if xip_scan_trial else "XIPLONG",
             str(installed_source)], ROOT)

    def step(label: str, previous: pathlib.Path, keys: str, cycles: int,
             trace_range: str | None = None, break_at: str | None = None) -> tuple[pathlib.Path, str]:
        state = out / f"{label}.state"
        command = [cli, "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(previous), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(state)]
        if args.ui:
            command += ["--screenshot", str(out / f"{label}.png")]
        if trace_range:
            command += ["--trace-range", trace_range]
        if break_at:
            command += ["--break", break_at]
        if args.watch_address and label == "smartpad":
            command += ["--watch-write", args.watch_address]
        report = checked(command, ROOT)
        (out / f"{label}.txt").write_text(report, encoding="utf-8")
        expected_stop = ("stop: watchpoint" if args.watch_address and label == "smartpad"
                         else "stop: breakpoint" if break_at else "stop: cycle-limit")
        expected_resets = "resets: 0"
        if expected_resets not in report or expected_stop not in report:
            raise RuntimeError(f"guest failed during {label}: {report[-600:]}")
        return state, report

    listing, _ = step("listing", installed_source,
                      "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed, _ = step("install", listing, "enter wait=500",
                        450_000_000 if xip_scan_trial else 180_000_000)
    if read_word(cli, BUNDLE, flash, installed, 0x200a75e0)[0] != 0x2009c7a0:
        raise RuntimeError("SmartPad hook did not install")
    scanner_bytes = None
    if xip_scan_trial:
        scanner_bytes = (out / "payload.bin").stat().st_size
        scanner_pointer = read_word(cli, BUNDLE, flash, installed, 0x2009c7ac)[0]
        if (scanner_bytes > 4096 or scanner_pointer != (actual | 1) or
                f"0x{actual:08x}" in hook.read_text(encoding="ascii")):
            raise RuntimeError("guest scanner did not discover the unique Archive image")
    prompt, _ = step("quit-prompt", installed, "on wait=300", 120_000_000)
    home, _ = step("home", prompt, "enter wait=300", 120_000_000)
    startup_entry = None
    startup_trace_range = None
    if args.main_startup:
        start_symbols = checked(["arm-none-eabi-nm", str(elf)], ROOT)
        match = re.search(r"^([0-9a-f]+) T _Z5main1v$", start_symbols, re.M)
        if not match:
            raise RuntimeError("diagnostic image has no upstream main1 symbol")
        startup_entry = int(match[1], 16)
        if xip_reloc_trial:
            entry_match = re.search(r"^([0-9a-f]+) T evo_entry$", start_symbols, re.M)
            if not entry_match:
                raise RuntimeError("diagnostic image has no evo_entry symbol")
            startup_entry += actual - int(entry_match[1], 16)
        startup_trace_range = f"{startup_entry:08x}..{startup_entry + 4:08x}"
    if args.watch_address or pic_trial:
        shutil.copy2(flash, out / "before-smartpad.flash")
    pad, trace = step("smartpad", home, "down down down right right enter wait=300",
                      450_000_000,
                      startup_trace_range if args.main_startup else
                      f"{actual:08x}..{actual + len(image):08x}",
                      args.break_at)
    if args.break_at or args.watch_address:
        print(json.dumps({"breakpoint": args.break_at,
                          "watch_address": args.watch_address, "state": str(pad),
                          "flash": str(flash), "elf": str(elf),
                          "evidence_dir": str(out)}, indent=2))
        return
    if args.main_startup:
        symbols = checked(["arm-none-eabi-nm", str(elf)], ROOT)

        def raw_address(name: str) -> int:
            match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", symbols, re.M)
            if not match:
                raise RuntimeError(f"missing diagnostic symbol {name}")
            return int(match[1], 16)

        linked_data = raw_address("__data_start")
        linked_ram_end = raw_address("__bss_end")
        linked_flash = raw_address("evo_entry")
        flash_delta = actual - linked_flash
        actual_data = linked_data
        if args.main_fiber:
            actual_data = read_word(cli, BUNDLE, flash, pad, 0x2009c7c0)[0]
        elif owned_pic_data_trial:
            process = subprocess.Popen(
                [cli, "run", str(BUNDLE), "--flash-file", str(flash),
                 "--load-state", str(pad), "--gdb", "0"],
                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                assert process.stderr is not None
                port_line = process.stderr.readline()
                port = re.search(r"127\.0\.0\.1:(\d+)", port_line)
                if not port:
                    raise RuntimeError(f"GDB did not start: {port_line}")
                register_report = checked(
                    ["arm-none-eabi-gdb", "-q", "-batch",
                     "-ex", f"target remote 127.0.0.1:{port[1]}",
                     "-ex", "info registers r9", "-ex", "detach"], ROOT)
                register = re.search(r"^r9\s+0x([0-9a-f]+)", register_report, re.M)
                if not register:
                    raise RuntimeError("could not read PIC base register")
                actual_data = int(register[1], 16)
            finally:
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        if owned_pic_data_trial and (
                actual_data == linked_data or actual_data < 0x20000000 or
                actual_data + linked_ram_end - linked_data > 0x20180000):
            raise RuntimeError(f"PIC data was not placed in a distinct RAM block: "
                               f"{actual_data:#x}")

        def address(name: str) -> int:
            linked = raw_address(name)
            return (actual_data + linked - linked_data
                    if linked_data <= linked < linked_ram_end else
                    linked + flash_delta if xip_reloc_trial and
                    linked_flash <= linked < raw_address("__data_load_start") else linked)

        heap_low = (actual_data + linked_ram_end - linked_data + 76800
                    if owned_work_trial else 0x200c4c00)
        heap_high = heap_low + (heap_bytes if owned_work_trial else 0x200f0000 - heap_low)
        def in_heap(pointer: int) -> bool:
            return heap_low <= pointer < heap_high

        progress = pad
        waits = 0
        for index in range(8):
            progress, _ = step(f"startup-progress-{index}", progress,
                               "wait=300", 100_000_000)
            waits = read_word(cli, BUNDLE, flash, progress, address("evo_input_waits"))[0]
            if waits:
                break
        phase = read_word(cli, BUNDLE, flash, progress, address("evo_main_startup_phase"))[0]
        fiber = (0 if args.main_direct else read_word(
            cli, BUNDLE, flash, progress, address("evo_main_fiber_state_code"))[0])
        missing = read_word(cli, BUNDLE, flash, progress,
                            address("evo_diagnostic_missing_calls"))[0]
        reads = read_word(cli, BUNDLE, flash, progress,
                          address("evo_diagnostic_file_reads"))[0]
        stops = read_word(cli, BUNDLE, flash, progress,
                          address("evo_diagnostic_stops"))[0]
        main_traced = f"N {startup_entry:08x}:" in trace
        summary = {"diagnostic_only": True, "direct_poll": args.main_direct,
                   "callback_fiber_trial": args.main_fiber,
                   "owned_pic_data_trial": owned_pic_data_trial,
                   "owned_work_trial": owned_work_trial,
                   "xip_reloc_trial": xip_reloc_trial,
                   "xip_scan_trial": xip_scan_trial,
                   "on_trial": on_trial,
                   "irq13_mask_trial": irq13_mask_trial,
                   "rtc_set_trial": rtc_set_trial,
                   "battery_trial": battery_trial,
                   "battery_cache_trial": battery_cache_trial,
                   "os_matrix_trial": os_matrix_trial,
                   "os_equation_mirror_trial": os_equation_mirror_trial,
                   "bool_latch_control": bool_latch_control,
                   "oom_trial": oom_trial,
                   "oom_headroom_bytes": oom_headroom if oom_trial else None,
                   "heap_bytes": heap_bytes if owned_work_trial else None,
                   "scanner_native_bytes": scanner_bytes,
                   "actual_data_base": f"0x{actual_data:08x}",
                   "linked_data_base": f"0x{linked_data:08x}",
                   "linked_address": f"0x{linked_flash:08x}",
                   "archive_address": f"0x{actual:08x}",
                   "flash_delta": flash_delta,
                   "image_bytes": len(image), "main1_traced": main_traced,
                   "startup_phase": phase, "fiber_state": fiber,
                   "key_waits": waits,
                   "placeholder_calls": missing, "file_read_calls": reads,
                   "stops": stops, "physical_hardware": "untested",
                   "evidence_dir": str(out)}
        (out / "startup-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        print(json.dumps(summary, indent=2))
        if not main_traced or phase < 2 or not waits:
            raise RuntimeError("upstream main1 did not reach GetKey; inspect startup state")
        if args.main_key:
            offered, offer_report = step("main-key-offered", progress, "1 wait=300",
                                         100_000_000,
                                         break_at=f"0x{address('evo_main_fiber_resume'):08x}")
            console, console_report = step("main-key-console", offered, "wait=300",
                                           200_000_000,
                                           break_at=f"0x{address('_Z15Console_GetLinev'):08x}")
            resumed, _ = step("main-key-getkey", console, "wait=300", 10_000_000,
                              break_at=f"0x{address('GetKey'):08x}")
            returns = read_word(cli, BUNDLE, flash, resumed,
                                address("evo_input_returns"))[0]
            key_events = read_word(cli, BUNDLE, flash, resumed,
                                   address("evo_main_guest_key_events"))[0]
            if returns < 1 or key_events < 1:
                raise RuntimeError("key did not return through upstream console input")
            pre_reload_flash = out / "main-key-pre-reload.flash"
            shutil.copy2(flash, pre_reload_flash)
            finished, _ = step("main-key-after", resumed, "wait=300", 200_000_000)
            slot = read_word(cli, BUNDLE, flash, finished, 0x200a75e0)[0]
            guard = read_word(cli, BUNDLE, flash, finished, 0x2009c7b8)[0]
            def stop_cycles(report: str) -> int:
                match = re.search(r"stop: breakpoint pc=0x[0-9a-f]+ cycles=(\d+)", report)
                if not match:
                    raise RuntimeError("breakpoint report has no cycle count")
                return int(match[1])

            key_summary = {"diagnostic_only": True,
                           "upstream_console_getline_reached": True,
                           "upstream_getkey_reached_again": True,
                           "cycles_resume_to_console": (stop_cycles(console_report) -
                                                        stop_cycles(offer_report)),
                           "input_returns": returns, "key_events": key_events,
                           "post_key_smartpad_slot": f"0x{slot:08x}",
                           "post_key_guard": f"0x{guard:08x}",
                           "lifecycle_survived": slot == 0x2009c7a0 and guard == 0x4d41494e,
                           "pre_reload_state": str(resumed),
                           "pre_reload_flash": str(pre_reload_flash),
                           "physical_hardware": "untested", "evidence_dir": str(out)}
            (out / "key-summary.json").write_text(json.dumps(key_summary, indent=2) + "\n")
            print(json.dumps(key_summary, indent=2))
        if args.main_direct:
            archive_file_trial = os.environ.get("EVO_MAIN_ARCHIVE_FILE_TRIAL") == "1"
            if archive_file_trial:
                shutil.copy2(flash, out / "main-direct-before-first.flash")
            first, _ = step("main-direct-first", progress,
                            ("wait=1000 1 wait=300 1 wait=300 add wait=300 1 wait=300 enter wait=500"
                            if archive_file_trial or pic_trial else "1 add 1 enter wait=300"),
                            600_000_000)
            if archive_file_trial:
                shutil.copy2(flash, out / "main-direct-first.flash")
            second, _ = step("main-direct-second", first,
                             "2 add 3 enter wait=300", 600_000_000)
            if archive_file_trial:
                shutil.copy2(flash, out / "main-direct-second.flash")
            third, _ = step("main-direct-third", second,
                            "lparen 2 add 3 rparen mul 2 enter wait=300",
                            800_000_000)
            if archive_file_trial:
                shutil.copy2(flash, out / "main-direct-third.flash")
            line_base = read_word(cli, BUNDLE, flash, third, address("Line"))[0]
            line_count = read_word(cli, BUNDLE, flash, third, address("Last_Line"))[0]
            if line_count != 6 or not in_heap(line_base):
                raise RuntimeError(f"upstream console history invalid: {line_count}, {line_base:#x}")
            lines = []
            for index in range(line_count):
                pointer = read_word(cli, BUNDLE, flash, third,
                                    line_base + 16 * index)[0]
                if not in_heap(pointer):
                    raise RuntimeError(f"console line {index} points outside diagnostic heap")
                raw = b"".join(read_word(cli, BUNDLE, flash, third, pointer + offset)[0]
                               .to_bytes(4, "little") for offset in range(0, 16, 4))
                lines.append(raw.split(b"\0", 1)[0].decode("ascii"))
            slot = read_word(cli, BUNDLE, flash, third, 0x200a75e0)[0]
            guard = read_word(cli, BUNDLE, flash, third, 0x2009c7b8)[0]
            returns = read_word(cli, BUNDLE, flash, third,
                                address("evo_input_returns"))[0]
            writes = read_word(cli, BUNDLE, flash, third,
                               address("evo_diagnostic_file_writes"))[0]
            direct_summary = {"diagnostic_only": True, "direct_poll": True,
                              "console_lines": lines, "input_returns": returns,
                              "file_write_calls": writes,
                              "smartpad_slot": f"0x{slot:08x}",
                              "lifecycle_survived": (slot == 0x2009c7a0 and
                                                     guard == 0x4d41494e),
                              "physical_hardware": "untested", "evidence_dir": str(out)}
            if (lines != ["1+1", "2", "2+3", "5", "(2+3)*2", "10"] or
                    returns < 17 or not direct_summary["lifecycle_survived"]):
                raise RuntimeError("direct upstream main1 calculation or lifecycle failed")
            popover = address("_Z13focus_popoveriPPKcPi")
            menu, menu_trace = step("main-direct-f1-menu", third,
                                    "yequ wait=300", 300_000_000,
                                    f"{popover:08x}..{popover + 4:08x}")
            selected, _ = step("main-direct-factor-selected", menu,
                               "down down enter wait=300", 300_000_000)
            evaluated, _ = step("main-direct-factor-answer", selected,
                                "enter wait=300", 400_000_000)
            final_count = read_word(cli, BUNDLE, flash, evaluated,
                                    address("Last_Line"))[0]
            final_base = read_word(cli, BUNDLE, flash, evaluated,
                                   address("Line"))[0]
            menu_lines = []
            if final_count == 8 and in_heap(final_base):
                for index in (6, 7):
                    pointer = read_word(cli, BUNDLE, flash, evaluated,
                                        final_base + 16 * index)[0]
                    if not in_heap(pointer):
                        raise RuntimeError("menu result points outside diagnostic heap")
                    raw = b"".join(read_word(cli, BUNDLE, flash, evaluated,
                                             pointer + offset)[0].to_bytes(4, "little")
                                   for offset in range(0, 32, 4))
                    menu_lines.append(raw.split(b"\0", 1)[0].decode("ascii"))
            final_slot = read_word(cli, BUNDLE, flash, evaluated, 0x200a75e0)[0]
            if (f"N {popover:08x}:" not in menu_trace or
                    menu_lines != ["factor(ans())", "10"] or
                    final_slot != 0x2009c7a0):
                raise RuntimeError(f"upstream F1 menu/action failed: {menu_lines}, "
                                   f"slot={final_slot:#x}")
            symbolic, _ = step("main-direct-symbolic", evaluated,
                               "xton square add 1 enter wait=300", 600_000_000)
            symbolic_count = read_word(cli, BUNDLE, flash, symbolic,
                                       address("Last_Line"))[0]
            symbolic_base = read_word(cli, BUNDLE, flash, symbolic,
                                      address("Line"))[0]
            symbolic_lines = []
            if symbolic_count == 10 and in_heap(symbolic_base):
                for index in (8, 9):
                    pointer = read_word(cli, BUNDLE, flash, symbolic,
                                        symbolic_base + 16 * index)[0]
                    if not in_heap(pointer):
                        raise RuntimeError("symbolic result points outside diagnostic heap")
                    raw = b"".join(read_word(cli, BUNDLE, flash, symbolic,
                                             pointer + offset)[0].to_bytes(4, "little")
                                   for offset in range(0, 32, 4))
                    symbolic_lines.append(raw.split(b"\0", 1)[0].decode("ascii"))
            symbolic_slot = read_word(cli, BUNDLE, flash, symbolic, 0x200a75e0)[0]
            if (symbolic_lines != ["x^(2)+1", "x^2+1"] or
                    symbolic_slot != 0x2009c7a0):
                raise RuntimeError(f"symbolic keypad calculation failed: "
                                   f"{symbolic_lines}, slot={symbolic_slot:#x}")
            graph_entry = address("_Z17focus_graph_inputPKc")
            graph, graph_trace = step("main-direct-graph", symbolic,
                                      "right right right enter wait=300", 500_000_000,
                                      f"{graph_entry:08x}..{graph_entry + 4:08x}")
            graph_pixel = read_word(cli, BUNDLE, flash, graph,
                                    0x2006d800 + 2 * (106 * 320 + 160))[0] & 0xffff
            graph_slot = read_word(cli, BUNDLE, flash, graph, 0x200a75e0)[0]
            if (f"N {graph_entry:08x}:" not in graph_trace or
                    graph_pixel != 0x22d9 or graph_slot != 0x2009c7a0):
                raise RuntimeError(f"upstream graph failed: pixel={graph_pixel:#x}, "
                                   f"slot={graph_slot:#x}")
            graph_vx0 = address("_ZL3vx0")
            window_before = struct.unpack("<f", read_word(cli, BUNDLE, flash,
                                                            graph, graph_vx0)[0]
                                          .to_bytes(4, "little"))[0]
            panned_pixel_address = 0x2006d800 + 2 * (106 * 320 + 150)
            panned_pixel_before = (read_word(cli, BUNDLE, flash, graph,
                                              panned_pixel_address)[0] & 0xffff)
            panned, _ = step("main-direct-graph-pan", graph,
                             "+right wait=80 -right wait=300", 450_000_000)
            window_after = struct.unpack("<f", read_word(cli, BUNDLE, flash,
                                                           panned, graph_vx0)[0]
                                         .to_bytes(4, "little"))[0]
            panned_pixel_after = (read_word(cli, BUNDLE, flash, panned,
                                             panned_pixel_address)[0] & 0xffff)
            pan_slot = read_word(cli, BUNDLE, flash, panned, 0x200a75e0)[0]
            if (not 0.4 < window_after - window_before < 0.8 or
                    panned_pixel_before == 0x22d9 or
                    panned_pixel_after != 0x22d9 or pan_slot != 0x2009c7a0):
                raise RuntimeError(f"upstream graph pan failed: "
                                   f"{window_before}->{window_after}, pixels "
                                   f"{panned_pixel_before:#x}->{panned_pixel_after:#x}, "
                                   f"slot={pan_slot:#x}")
            def graph_float(state: pathlib.Path, name: str) -> float:
                bits = read_word(cli, BUNDLE, flash, state, address(name))[0]
                return struct.unpack("<f", bits.to_bytes(4, "little"))[0]

            zoomed, _ = step("main-direct-graph-zoom", graph,
                             "+add wait=80 -add wait=300", 450_000_000)
            width_before = (graph_float(graph, "_ZL3vx1") -
                            graph_float(graph, "_ZL3vx0"))
            width_after = (graph_float(zoomed, "_ZL3vx1") -
                           graph_float(zoomed, "_ZL3vx0"))
            zoom_slot = read_word(cli, BUNDLE, flash, zoomed, 0x200a75e0)[0]
            if not 0.879 < width_after / width_before < 0.881 or zoom_slot != 0x2009c7a0:
                raise RuntimeError(f"upstream graph zoom failed: "
                                   f"{width_before}->{width_after}, slot={zoom_slot:#x}")
            trace_mode, _ = step("main-direct-graph-trace", graph,
                                  "yequ wait=300", 300_000_000)
            mode_address = address("_ZL4mode")
            mode = read_word(cli, BUNDLE, flash, trace_mode, mode_address)[0]
            trace_x_before = graph_float(trace_mode, "_ZL2tx")
            trace_right, _ = step("main-direct-graph-trace-right", trace_mode,
                                  "+right wait=80 -right wait=300", 450_000_000)
            trace_x_after = graph_float(trace_right, "_ZL2tx")
            trace_slot = read_word(cli, BUNDLE, flash, trace_right, 0x200a75e0)[0]
            if (mode != 1 or trace_x_before != 0.0 or
                    not 0.04 < trace_x_after < 0.08 or trace_slot != 0x2009c7a0):
                raise RuntimeError(f"upstream graph trace failed: "
                                   f"mode={mode}, x={trace_x_before}->{trace_x_after}, "
                                   f"slot={trace_slot:#x}")
            card_entry = address("_Z15focus_card_listiPKcPKS0_S2_S2_ii")
            zoom_menu, zoom_menu_trace = step("main-direct-graph-zoom-menu", graph,
                                               "window wait=300", 300_000_000,
                                               f"{card_entry:08x}..{card_entry + 4:08x}")
            zoom_menu_pixel = read_word(cli, BUNDLE, flash, zoom_menu,
                                        0x2006d800 + 2 * (50 * 320 + 100))[0] & 0xffff
            zoom_menu_slot = read_word(cli, BUNDLE, flash, zoom_menu, 0x200a75e0)[0]
            if (f"N {card_entry:08x}:" not in zoom_menu_trace or
                    zoom_menu_pixel != 0x22d9 or zoom_menu_slot != 0x2009c7a0):
                raise RuntimeError("upstream graph zoom menu failed")
            table_entry = address("_Z11focus_tablePKPKciS2_iS0_")
            table, table_trace = step("main-direct-graph-table", graph,
                                      "trace wait=300", 300_000_000,
                                      f"{table_entry:08x}..{table_entry + 4:08x}")
            table_pixel = read_word(cli, BUNDLE, flash, table,
                                    0x2006d800 + 2 * (30 * 320 + 80))[0] & 0xffff
            table_slot = read_word(cli, BUNDLE, flash, table, 0x200a75e0)[0]
            if (f"N {table_entry:08x}:" not in table_trace or
                    table_pixel != 0x22d9 or table_slot != 0x2009c7a0):
                raise RuntimeError("upstream graph table failed")
            direct_summary["f1_factor_menu"] = True
            direct_summary["menu_console_lines"] = menu_lines
            direct_summary["symbolic_console_lines"] = symbolic_lines
            direct_summary["upstream_graph_parabola"] = True
            direct_summary["upstream_graph_pan"] = True
            direct_summary["graph_window_x0_before"] = window_before
            direct_summary["graph_window_x0_after"] = window_after
            direct_summary["graph_zoom_widths"] = [width_before, width_after]
            direct_summary["graph_trace_x"] = [trace_x_before, trace_x_after]
            direct_summary["graph_zoom_menu"] = True
            direct_summary["graph_table"] = True
            (out / "direct-summary.json").write_text(
                json.dumps(direct_summary, indent=2) + "\n")
            print(json.dumps(direct_summary, indent=2))
        return
    if args.ui:
        symbols = checked(["arm-none-eabi-nm", str(elf)], ROOT)

        def symbol(name: str) -> int:
            match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", symbols, re.M)
            if not match:
                raise RuntimeError(f"missing UI symbol {name}")
            return int(match[1], 16)

        def ram_text(state: pathlib.Path, name: str, size: int) -> str:
            address = symbol(name)
            raw = b"".join(read_word(cli, BUNDLE, flash, state, address + i)[0]
                           .to_bytes(4, "little") for i in range(0, size, 4))
            return raw.split(b"\0", 1)[0].decode("utf-8", "replace")

        if read_word(cli, BUNDLE, flash, pad, 0x2009c798)[0] != 0x4f:
            raise RuntimeError("native Giac UI did not start")
        if args.flowce_splash:
            calls = read_word(cli, BUNDLE, flash, pad,
                              symbol("evo_flowce_splash_calls"))[0]
            if calls != 1 or f"N {symbol('_Z12focus_splashi'):08x}:" not in trace:
                raise RuntimeError(f"upstream FlowCE splash did not run: calls={calls}")
            # The blue wave is unchanged by the FlowEVO wordmark overlay.
            pixel_address = 0x2006d800 + 2 * (161 + 152 * 320)
            accent = read_word(cli, BUNDLE, flash, pad, pixel_address & ~3)[0] >> 16
            if accent != 0x22d9:
                raise RuntimeError(f"FlowEVO splash pixel missing: {accent:#06x}")
        expression = "(1)/(2)" if args.flowce_edit else "1/2" if args.flowce_math else "1+1"
        keys = "1 div 2 wait=300" if args.flowce_math else "1 add 1 wait=300"
        typed, typed_trace = step("typed", pad, keys, 180_000_000,
                                  f"{actual:08x}..{actual + len(image):08x}"
                                  if args.flowce_edit else None)
        if ram_text(typed, "evo_giac_input", 64) != expression:
            raise RuntimeError(f"calculator keys did not enter {expression}")
        if args.flowce_edit:
            before = read_word(cli, BUNDLE, flash, typed, symbol("evo_giac_caret"))[0]
            moved, move_trace = step("caret-left", typed, "left wait=300", 100_000_000,
                                     f"{actual:08x}..{actual + len(image):08x}")
            after = read_word(cli, BUNDLE, flash, moved, symbol("evo_giac_caret"))[0]
            if (before != 6 or after >= before or
                    f"N {symbol('_Z7mi_movePKciiiRK10mi_metrics'):08x}:" not in move_trace):
                raise RuntimeError(f"FlowCE 2D caret did not move left: {before}->{after}")
            typed, _ = step("caret-right", moved, "right wait=300", 100_000_000)
            if read_word(cli, BUNDLE, flash, typed, symbol("evo_giac_caret"))[0] != before:
                raise RuntimeError("FlowCE 2D caret did not move right")
        submitted, report = step("submitted", typed, "enter wait=300", 250_000_000,
                                 f"{actual:08x}..{actual + len(image):08x}")
        answer = ram_text(submitted, "evo_giac_output", 160)
        count = read_word(cli, BUNDLE, flash, submitted, symbol("evo_giac_evaluations"))[0]
        expected_answer = "1/2" if args.flowce_math else "2"
        if answer != expected_answer or count != 1 or f"N {symbol('evo_giac_eval'):08x}:" not in report:
            raise RuntimeError(f"calculator UI did not evaluate {expression}: {answer!r}, count={count}")
        if args.flowce_answer:
            for name in ("_Z14answer_prepassPcib",
                         "_Z13answer_beforeRN4giac3genER10answer_ctxPKcb",
                         "_Z12answer_afterRN4giac3genERK10answer_ctxRN4ustl6stringES1_",
                         "_Z12answer_printRKN4giac3genES2_RK10answer_ctx"):
                if f"N {symbol(name):08x}:" not in report:
                    raise RuntimeError(f"upstream FlowCE answer stage not traced: {name}")
        fraction_bars = None
        if args.flowce_math:
            fraction_bars = read_word(cli, BUNDLE, flash, submitted,
                                      symbol("evo_math_fraction_bars"))[0]
            draws = read_word(cli, BUNDLE, flash, submitted,
                              symbol("evo_math_draws"))[0]
            if fraction_bars < 2 or draws < 2:
                raise RuntimeError(f"upstream 2D math layout missing: "
                                   f"bars={fraction_bars}, draws={draws}")
            for name in ("_Z8mi_buildPKciiRK10mi_metricsR9mi_layout",
                         "_Z12ui_math_drawRK9mi_layoutPKciiiiiii"):
                if f"N {symbol(name):08x}:" not in report:
                    raise RuntimeError(f"upstream math renderer not traced: {name}")
            if args.flowce_edit and f"N {symbol('_Z6me_keyPciPii'):08x}:" not in typed_trace:
                raise RuntimeError("upstream structural editor not traced")
        if args.main_display:
            pixel = read_word(cli, BUNDLE, flash, submitted,
                              (0x2006d800 + 2 * (305 + 225 * 320)) & ~3)[0]
            pixel = (pixel >> 16) if (305 & 1) else (pixel & 0xffff)
            if pixel != 0x001f:
                raise RuntimeError(f"legacy FlowCE draw adapter pixel missing: {pixel:#06x}")
            for name in ("os_fill_rect", "os_draw_string_medium", "sync_screen"):
                if f"N {symbol(name):08x}:" not in report:
                    raise RuntimeError(f"legacy FlowCE screen call not traced: {name}")
        fiber_counts = None
        if args.fiber:
            yields = read_word(cli, BUNDLE, flash, submitted,
                               symbol("evo_fiber_yields"))[0]
            resumes = read_word(cli, BUNDLE, flash, submitted,
                                symbol("evo_fiber_resumes"))[0]
            frame_errors = read_word(cli, BUNDLE, flash, submitted,
                                     symbol("evo_fiber_frame_errors"))[0]
            destructed = read_word(cli, BUNDLE, flash, submitted,
                                   symbol("evo_fiber_destructed"))[0]
            if resumes < 4 or yields <= resumes or frame_errors or destructed:
                raise RuntimeError(f"blocking key fiber state invalid: "
                                   f"{yields}/{resumes}, frame={frame_errors}, "
                                   f"destructed={destructed}")
            if f"N {symbol('evo_fiber_enter'):08x}:" not in trace:
                raise RuntimeError("blocking key fiber entry not traced")
            fiber_counts = {"yields": yields, "resumes": resumes,
                            "frame_errors": frame_errors, "destructed": destructed}
        ce_input_counts = None
        ce_clock = None
        if args.ce_input:
            def input_word(name: str) -> int:
                return read_word(cli, BUNDLE, flash, submitted, symbol(name))[0]

            ce_input_counts = {
                "waits": input_word("evo_input_waits"),
                "returns": input_word("evo_input_returns"),
                "dropped": input_word("evo_input_dropped"),
                "unmapped": input_word("evo_input_unmapped"),
                "last_code": input_word("evo_input_last_code"),
                "yields": input_word("evo_ce_input_yields"),
                "resumes": input_word("evo_ce_input_resumes"),
                "frame_errors": input_word("evo_ce_input_frame_errors"),
            }
            if (ce_input_counts["returns"] != 4 or
                    ce_input_counts["last_code"] != 30201 or
                    ce_input_counts["waits"] < 5 or
                    ce_input_counts["resumes"] < 4 or
                    ce_input_counts["dropped"] or
                    ce_input_counts["unmapped"] or
                    ce_input_counts["frame_errors"]):
                raise RuntimeError(f"FlowCE GetKey event bridge failed: {ce_input_counts}")
            for name in ("GetKey", "getkey", "evo_input_yield"):
                if f"N {symbol(name):08x}:" not in report:
                    raise RuntimeError(f"FlowCE keyboard service not traced: {name}")
            ce_clock = {"hour": input_word("evo_ce_clock_hour"),
                        "minute": input_word("evo_ce_clock_minute"),
                        "ticks_seen": bool(input_word("evo_ce_clock_ticks_seen"))}
            if ce_clock["hour"] >= 24 or ce_clock["minute"] >= 60 or not ce_clock["ticks_seen"]:
                raise RuntimeError(f"FlowCE clock adapter invalid: {ce_clock}")
        screenshots = [hashlib.sha256((out / f"{name}.png").read_bytes()).digest()
                       for name in ("smartpad", "typed", "submitted")]
        if len(set(screenshots)) != 3:
            raise RuntimeError("native Giac UI did not redraw for typing and answer")
        exit_state = submitted
        ce_fiber_finished = None
        if args.ce_input:
            exit_state, _ = step("fiber-finished", submitted, "enter wait=300",
                                 100_000_000)
            ce_fiber_finished = {
                "state": read_word(cli, BUNDLE, flash, exit_state,
                                   symbol("evo_main_fiber_state_code"))[0],
                "finishes": read_word(cli, BUNDLE, flash, exit_state,
                                      symbol("evo_main_fiber_finishes"))[0],
            }
            if ce_fiber_finished != {"state": 2, "finishes": 1}:
                raise RuntimeError(f"FlowCE fiber did not return: {ce_fiber_finished}")
            returns_before = read_word(cli, BUNDLE, flash, exit_state,
                                       symbol("evo_input_returns"))[0]
            exit_state, _ = step("finished-key", exit_state, "1 wait=300",
                                 100_000_000)
            returns_after = read_word(cli, BUNDLE, flash, exit_state,
                                      symbol("evo_input_returns"))[0]
            if returns_after != returns_before or returns_before != 5:
                raise RuntimeError("finished application fiber accepted another key")
            ce_fiber_finished["ignored_later_key"] = True
        left, _ = step("leave", exit_state, "yequ wait=300", 120_000_000)
        again, _ = step("listing-again", left,
                        "right right right down down enter wait=300", 300_000_000)
        cleanup, _ = step("cleanup", again, "enter wait=500", 180_000_000)
        if read_word(cli, BUNDLE, flash, cleanup, 0x200a75e0)[0] != 0x00674390:
            raise RuntimeError("SmartPad slot was not restored")
        result = {"linked_address": f"0x{actual:08x}", "image_bytes": len(image),
                  "typed_on_guest": expression, "native_giac_output": answer,
                  "evaluations": count, "screen_redraws": True,
                  "upstream_flowce_splash": bool(args.flowce_splash),
                  "upstream_flowce_answer": bool(args.flowce_answer),
                  "upstream_flowce_math": bool(args.flowce_math),
                  "upstream_flowce_edit": bool(args.flowce_edit),
                  "legacy_display_adapter": bool(args.main_display),
                  "fraction_bars": fraction_bars,
                  "blocking_key_fiber": bool(args.fiber),
                  "fiber_counts": fiber_counts,
                  "flowce_getkey_adapter": bool(args.ce_input),
                  "ce_input_counts": ce_input_counts,
                  "ce_clock": ce_clock,
                  "ce_fiber_finished": ce_fiber_finished,
                  "smartpad_restored": True,
                  "physical_hardware": "untested", "evidence_dir": str(out)}
        (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result, indent=2))
        return
    marker = read_word(cli, BUNDLE, flash, pad, 0x2009c798)[0]
    symbols = checked(["arm-none-eabi-nm", str(elf)], ROOT)
    match = re.search(r"^([0-9a-f]+) B phase3_results$", symbols, re.M)
    if not match:
        raise RuntimeError("guest result buffer not found")
    result_address = int(match[1], 16)
    process = subprocess.Popen(
        [cli, "run", str(BUNDLE), "--flash-file", str(flash),
         "--load-state", str(pad), "--gdb", "0"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        port = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not port:
            raise RuntimeError(f"GDB server did not start: {line}")
        captured = out / "results.bin"
        checked(["arm-none-eabi-gdb", "-q", "-batch",
                 "-ex", f"target remote 127.0.0.1:{port[1]}",
                 "-ex", f"dump binary memory {captured} 0x{result_address:08x} "
                        f"0x{result_address + 1440:08x}", "-ex", "detach"], ROOT)
    finally:
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    raw = captured.read_bytes()
    outputs = [raw[i * 160:(i + 1) * 160].split(b"\0", 1)[0].decode("utf-8", "replace")
               for i in range(9)]
    expected = ["2", "(x-1)*(x+1)", "3*x^2", "x^2/2",
                "ln(abs(x+1))", "1/2/(x-1)-1/2/(x+1)",
                "list[-sqrt(2), sqrt(2)]", "x+1", "1"]
    mask_symbol = re.search(r"^([0-9a-f]+) B phase3_pass_mask$", symbols, re.M)
    if not mask_symbol:
        raise RuntimeError("guest pass mask not found")
    pass_mask = read_word(cli, BUNDLE, flash, pad, int(mask_symbol[1], 16))[0]
    main_symbol = re.search(r"^([0-9a-f]+) T main$", symbols, re.M)
    main_traced = bool(main_symbol and f"N {int(main_symbol[1], 16):08x}:" in trace)
    if marker != 0x4f or pass_mask != 511 or outputs != expected or not main_traced:
        raise RuntimeError(f"Giac guest mismatch: marker={marker:#x}, mask={pass_mask:#x}, outputs={outputs}, "
                           f"main_traced={main_traced}; evidence: {out}")
    left, _ = step("leave", pad, "yequ wait=300", 120_000_000)
    again, _ = step("listing-again", left,
                    "right right right down down enter wait=300", 300_000_000)
    cleanup, _ = step("cleanup", again, "enter wait=500", 180_000_000)
    restored = read_word(cli, BUNDLE, flash, cleanup, 0x200a75e0)[0] == 0x00674390
    if not restored:
        raise RuntimeError(f"SmartPad slot was not restored; evidence: {out}")
    result = {"linked_address": f"0x{actual:08x}", "image_bytes": len(image),
              "marker": f"0x{marker:08x}", "pass_mask": f"0x{pass_mask:08x}",
              "outputs": outputs,
              "giac_main_traced": main_traced, "smartpad_restored": restored,
              "trace_file": str(out / "smartpad.txt"), "evidence_dir": str(out)}
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
