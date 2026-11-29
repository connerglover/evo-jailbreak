"""Link a diagnostic upstream FlowCE main1 image for emulator startup tracing.

This image deliberately supplies placeholder OS settings and files. It is not
an operational FlowEVO build or a hardware package.
"""

from __future__ import annotations

import json
import argparse
import os
import pathlib
import subprocess
import sys

sys.path.append(str(pathlib.Path(__file__).resolve().parent))
from probe_phase3 import CXX

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
BUILD = ROOT / ".build/flowce"
OUT = BUILD / "phase3"
UI = BUILD / "upstream-ui"
AUDIT = BUILD / "main-link"
DIAG = BUILD / "main-startup"
MPY = ROOT / ".build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe"


def checked(command: list[str]) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"command failed: {command[:5]}\n{result.stderr[-3000:]}")
    return result.stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=lambda value: int(value, 0), default=0x00e00000,
                        help="address-fixed Archive base for emulator placement")
    parser.add_argument("--direct-poll", action="store_true",
                        help="diagnostic long-running main1 with keypad matrix polling")
    parser.add_argument("--callback-fiber", action="store_true",
                        help="emulator trial: owned PIC main1 across SmartPad callbacks")
    parser.add_argument("--pic", action="store_true",
                        help="emulator-only r9 PIC image with fixed-RAM bootstrap")
    args = parser.parse_args()
    restore_trial = os.environ.get("EVO_MAIN_RAM_RESTORE_TRIAL") == "1"
    ram_file_trial = os.environ.get("EVO_MAIN_RAM_FILE_TRIAL") == "1"
    archive_file_trial = os.environ.get("EVO_MAIN_ARCHIVE_FILE_TRIAL") == "1"
    os_matrix_trial = os.environ.get("EVO_MAIN_OS_MATRIX_TRIAL") == "1"
    os_equation_trial = os.environ.get("EVO_MAIN_OS_EQUATION_TRIAL") == "1"
    os_equation_mirror_trial = os.environ.get("EVO_MAIN_OS_EQUATION_MIRROR_TRIAL") == "1"
    os_stack_trial = os.environ.get("EVO_MAIN_OS_STACK_TRIAL") == "1"
    owned_pic_data_trial = os.environ.get("EVO_MAIN_PIC_OWNED_DATA_TRIAL") == "1"
    owned_work_trial = os.environ.get("EVO_MAIN_PIC_OWNED_WORK_TRIAL") == "1"
    xip_reloc_trial = os.environ.get("EVO_MAIN_XIP_RELOC_TRIAL") == "1"
    on_trial = os.environ.get("EVO_MAIN_ON_TRIAL") == "1"
    irq13_mask_trial = os.environ.get("EVO_MAIN_IRQ13_MASK_TRIAL") == "1"
    rtc_set_trial = os.environ.get("EVO_MAIN_RTC_SET_TRIAL") == "1"
    battery_trial = os.environ.get("EVO_MAIN_BATTERY_TRIAL") == "1"
    battery_cache_trial = os.environ.get("EVO_MAIN_BATTERY_CACHE_TRIAL") == "1"
    if battery_trial and battery_cache_trial:
        raise RuntimeError("choose one battery service trial")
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
    if owned_pic_data_trial and not args.pic:
        raise RuntimeError("owned PIC data trial requires --pic")
    if bool_latch_control and not args.direct_poll:
        raise RuntimeError("boolean latch control requires direct keypad polling")
    if owned_work_trial and not owned_pic_data_trial:
        raise RuntimeError("owned PIC work trial requires owned PIC data")
    if owned_work_trial and (restore_trial or os_stack_trial):
        raise RuntimeError("owned PIC work trial cannot use RAM restore or OS stack trial")
    if xip_reloc_trial and not owned_work_trial:
        raise RuntimeError("XIP relocation trial requires owned PIC work mode")
    if on_trial and not (owned_work_trial and xip_reloc_trial and
                         (args.direct_poll or args.callback_fiber)):
        raise RuntimeError("ON trial requires relocated owned-work main-loop mode")
    if oom_trial and not (owned_work_trial and xip_reloc_trial and
                          (args.direct_poll or args.callback_fiber)):
        raise RuntimeError("OOM trial requires relocated owned-work main-loop mode")
    if args.callback_fiber and (args.direct_poll or not (
            args.pic and owned_pic_data_trial and owned_work_trial and xip_reloc_trial)):
        raise RuntimeError("callback fiber requires relocated owned PIC work and no direct polling")
    if args.pic and not (args.direct_poll or args.callback_fiber):
        raise RuntimeError("PIC trial requires direct poll or callback fiber")
    if restore_trial and not args.direct_poll:
        raise RuntimeError("RAM restore trial requires --direct-poll")
    if ram_file_trial and not (restore_trial or owned_work_trial):
        raise RuntimeError("RAM file trial requires RAM restore or owned PIC work mode")
    if archive_file_trial and not ram_file_trial:
        raise RuntimeError("Archive file trial requires EVO_MAIN_RAM_FILE_TRIAL=1")
    if os_matrix_trial and not archive_file_trial:
        raise RuntimeError("OS matrix trial requires EVO_MAIN_ARCHIVE_FILE_TRIAL=1")
    if os_equation_trial and not archive_file_trial:
        raise RuntimeError("OS equation trial requires EVO_MAIN_ARCHIVE_FILE_TRIAL=1")
    if os_equation_mirror_trial and not os_equation_trial:
        raise RuntimeError("OS equation mirror trial requires EVO_MAIN_OS_EQUATION_TRIAL=1")
    if os_stack_trial and not (args.direct_poll and restore_trial):
        raise RuntimeError("OS stack trial requires direct poll and RAM restore trial")
    DIAG.mkdir(parents=True, exist_ok=True)
    checked([sys.executable, str(DEMO / "probe_main_link.py")])
    report = json.loads((AUDIT / "report.json").read_text(encoding="utf-8"))
    expected_services = 30 + (2 if on_trial else 0)
    if report["linked"] or report["missing_count"] != expected_services or (
            on_trial and not {"evo_on_reset", "evo_on_take"}.issubset(
                report["missing_services"])):
        raise RuntimeError("main-loop service inventory changed; review diagnostic stubs")

    units = json.loads((UI / "report.json").read_text(encoding="utf-8"))
    objects = [UI / f"{unit['unit']}.o" for unit in units]
    if len(objects) != 22:
        raise RuntimeError(f"expected 22 FlowCE C++ units, found {len(objects)}")
    pic = BUILD / ("pic-objects-nontext" if owned_pic_data_trial else "pic-objects")
    pic_flags = (["-fPIC", "-msingle-pic-base", "-mpic-register=r9"] +
                 (["-mno-pic-data-is-text-relative"] if owned_pic_data_trial else [])
                 if args.pic else [])
    if args.pic:
        # probe_main_link regenerates the Evo overlay above. Rebuild these
        # PIC objects from that exact source so changed UI adapters cannot
        # silently link an older object from a previous run.
        checked([sys.executable, str(DEMO / "probe_pic_compile.py"),
                 "--scope", "ui", *(["--nontext-data"] if owned_pic_data_trial else [])])
        if len(list((pic / "ui").glob("*.o"))) != 22:
            raise RuntimeError("PIC UI rebuild did not produce 22 objects")
        objects = [pic / "ui" / f"{unit['unit']}.o" for unit in units]
    fast_splash = DIAG / "focus_menu_fast.o"
    checked([CXX[0], "-I", str(OUT), "-I", str(DEMO), *CXX[1:],
             "-D_POSIX_C_SOURCE=200809L", "-DM_PI=3.14159265358979323846",
             "-DFLOWCE_PYTHON=0", "-DEVO_MAIN_FAST_SPLASH", *pic_flags, "-c",
             str(OUT / "src/focus_menu.cc"), "-o", str(fast_splash)])
    objects = [fast_splash if path.name == "focus_menu.o" else path for path in objects]
    disabled = DIAG / "phase3_disabled_features.o"
    checked([CXX[0], "-I", str(OUT), "-I", str(DEMO), *CXX[1:],
             *pic_flags, "-c", str(DEMO / "phase3_disabled_features.cc"),
             "-o", str(disabled)])
    objects.append(disabled)
    objects += sorted((pic / "support" / path.name)
                      if args.pic and (pic / "support" / path.name).is_file() else path
                      for path in AUDIT.glob("*.o")
                      if not args.direct_poll or path.name != "phase3_main_input.o")
    if args.callback_fiber:
        for stem, suffix in (("phase3_main_input", ".c"),
                             ("phase3_main_fiber", ".c"),
                             ("phase3_main_fiber_entry", ".S")):
            target = DIAG / f"{stem}.o"
            checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                     "-ffreestanding", "-fno-builtin", *pic_flags,
                     "-DEVO_MAIN_CALLBACK_FIBER_TRIAL",
                     f"-DEVO_MAIN_HEAP_BYTES={heap_bytes}",
                     "-I", str(OUT / "src"),
                     "-c", str(DEMO / f"{stem}{suffix}"), "-o", str(target)])
            indices = [i for i, path in enumerate(objects) if path.name == target.name]
            if len(indices) != 1:
                raise RuntimeError(f"expected one {stem} object")
            objects[indices[0]] = target
    if owned_work_trial:
        gfx = DIAG / "ui_gfx_owned_work.o"
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                 "-fdata-sections", *pic_flags, "-DEVO_ARM", "-DTICE",
                 "-DEVO_MAIN_PIC_OWNED_WORK_TRIAL", "-I", str(OUT / "src"),
                 "-c", str(OUT / "src/ui_gfx.c"), "-o", str(gfx)])
        found = [i for i, path in enumerate(objects) if path.name == "ui_gfx.o"]
        if len(found) != 1:
            raise RuntimeError("expected one ui_gfx support object")
        objects[found[0]] = gfx
    if args.direct_poll:
        direct_input = DIAG / "phase3_main_direct_input.o"
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                 "-fdata-sections", *pic_flags, "-DEVO_MAIN_DIRECT_POLL",
                 *(["-DEVO_MAIN_RAM_RESTORE_TRIAL"] if restore_trial else []),
                 *(["-DEVO_MAIN_PIC_OWNED_WORK_TRIAL"] if owned_work_trial else []),
                 *(["-DEVO_MAIN_BOOL_LATCH_CONTROL_TRIAL"] if bool_latch_control else []),
                 "-I", str(OUT / "src"), "-c", str(DEMO / "phase3_main_input.c"),
                 "-o", str(direct_input)])
        objects.append(direct_input)
    for group in ("giac", "ustl", "tommath"):
        objects += sorted(((pic if args.pic else OUT / "obj") / group).glob("*.o"))
    if len(objects) != 202:
        raise RuntimeError(f"expected 202 audited objects, found {len(objects)}")

    entry_source = DIAG / "entry.S"
    entry_text = (DEMO / "phase4_entry.S").read_text(encoding="ascii")
    entry_text = entry_text.replace("0x200abef0", "0x2016fff0")
    if restore_trial or owned_work_trial:
        guard_site = "    mov r4, sp\n    cmp r0, #0"
        if guard_site not in entry_text:
            raise RuntimeError("SmartPad entry guard site changed")
        entry_text = entry_text.replace(
            guard_site,
            "    mov r4, sp\n"
            "    ldr r3, =0x2009c7bc\n"
            "    ldr r3, [r3]\n"
            "    ldr r2, =0x52535452\n"
            "    cmp r3, r2\n"
            "    beq quit_original\n"
            "    cmp r0, #0")
    if args.callback_fiber:
        quit_event_site = ("    ldr r3, =0xe0c8\n"
                           "    cmp r2, r3\n"
                           "    beq quit_original\n"
                           "    movs r5, #0")
        if entry_text.count(quit_event_site) != 1:
            raise RuntimeError("SmartPad Quit event site changed")
        entry_text = entry_text.replace(quit_event_site,
            quit_event_site.replace("    beq quit_original\n", ""), 1)
    if restore_trial:
        return_site = "    bl evo_app_main\n    mov sp, r4\n    mov r0, r5"
        if return_site not in entry_text:
            raise RuntimeError("SmartPad entry return site changed")
        entry_text = entry_text.replace(
            return_site,
            "    bl evo_app_main\n"
            "    mov r5, r0\n"
            "    mov sp, r4\n"
            "    ldr r3, =0x2009c7bc\n"
            "    ldr r3, [r3]\n"
            "    ldr r2, =0x52535452\n"
            "    cmp r3, r2\n"
            "    bne 2f\n"
            "    ldr r0, =0x2016d000\n"
            "    ldr r1, =0x20140400\n"
            "    ldr r2, =0x20170000\n"
            "1:\n"
            "    ldrb r3, [r1]\n"
            "    strb r3, [r0]\n"
            "    movs r3, #0\n"
            "    strb r3, [r1]\n"
            "    adds r0, #1\n"
            "    adds r1, #1\n"
            "    cmp r0, r2\n"
            "    bne 1b\n"
            "2:\n"
            "    mov r0, r5")
    if os_stack_trial:
        old_call = ("    ldr r0, [r4]\n"
                    "    ldr r1, [r4, #4]\n"
                    "    ldr sp, =0x2016fff0\n"
                    "    bl evo_app_main\n"
                    "    mov r5, r0\n"
                    "    mov sp, r4")
        if entry_text.count(old_call) != 1:
            raise RuntimeError("OS stack trial entry site changed")
        owned_call = ("    movs r0, #0\n"
                      "    ldr r1, =0x8000\n"
                      "    ldr r12, =0x00451021\n"
                      "    blx r12\n"
                      "    mov r6, r0\n"
                      "    cbz r6, 9f\n"
                      "    ldr r3, [r6]\n"
                      "    ldr r2, =0x8000\n"
                      "    add r3, r2\n"
                      "    bic r3, r3, #7\n"
                      "    mov sp, r3\n"
                      "    ldr r0, [r4]\n"
                      "    ldr r1, [r4, #4]\n"
                      "    bl evo_app_main\n"
                      "    mov r5, r0\n"
                      "    mov sp, r4\n"
                      "    mov r0, r6\n"
                      "    ldr r12, =0x0044ec6d\n"
                      "    blx r12\n"
                      "    b 8f\n"
                      "9:  bkpt #0\n"
                      "8:")
        entry_text = entry_text.replace(old_call, owned_call)
    if args.pic:
        save_site = "    mov r4, sp\n"
        if entry_text.count(save_site) != 1:
            raise RuntimeError("PIC entry stack-save site changed")
        entry_text = entry_text.replace(
            save_site, save_site + "    sub sp, #8\n    str r9, [sp]\n", 1)
        app_site = "    bl evo_app_main\n"
        if entry_text.count(app_site) != 1:
            raise RuntimeError("PIC entry app call site changed")
        if owned_pic_data_trial:
            bootstrap_call = (("    adr r0, evo_entry\n"
                               "    bic r0, r0, #1\n" if xip_reloc_trial else "") +
                              "    bl evo_pic_bootstrap\n"
                              "    mov r6, r0\n"
                              "    ldr r9, [r6]\n")
        else:
            bootstrap_call = ("    bl evo_pic_bootstrap\n"
                              # GNU ld resolves this image's R_ARM_GOT_BREL
                              # literals as offsets from __data_start.
                              "    ldr r9, =__data_start\n")
        entry_text = entry_text.replace(app_site, bootstrap_call + app_site, 1)
        if owned_work_trial:
            stack_site = "    ldr sp, =0x2016fff0\n" + bootstrap_call
            if entry_text.count(stack_site) != 1:
                raise RuntimeError("owned PIC work stack site changed")
            entry_text = entry_text.replace(stack_site,
                bootstrap_call +
                "    ldr r3, =__bss_end\n"
                "    ldr r2, =__data_start\n"
                "    sub r3, r2\n"
                f"    ldr r2, ={76800 + heap_bytes + (40960 if args.callback_fiber else 32768)}\n"
                "    add r3, r2\n"
                "    add r3, r9\n"
                "    bic r3, r3, #7\n"
                "    mov sp, r3\n", 1)
        if xip_reloc_trial:
            entry_text = entry_text.replace(app_site,
                "    adr r2, evo_entry\n"
                "    bic r2, r2, #1\n"
                "    ldr r3, =__image_base\n"
                "    sub r2, r3\n" + app_site, 1)
        if args.callback_fiber:
            # Bootstrap uses caller-saved r0/r1. The callback needs its OS
            # event and context pointers, not the allocator handle.
            entry_text = entry_text.replace(app_site,
                "    ldr r0, [r4]\n"
                "    ldr r1, [r4, #4]\n" + app_site, 1)
        return_site = ("    mov sp, r4\n    mov r0, r6\n" if os_stack_trial
                       else "    mov sp, r4\n    mov r0, r5\n")
        if entry_text.count(return_site) != 1:
            raise RuntimeError("PIC entry r9 restore site changed")
        pic_return = return_site.replace("    mov sp, r4\n",
                                         "    mov sp, r4\n    ldr r9, [r4, #-8]\n")
        if owned_pic_data_trial:
            cleanup = (("    ldr r3, =0x2009c7bc\n"
                        "    ldr r3, [r3]\n"
                        "    ldr r2, =0x52535452\n"
                        "    cmp r3, r2\n"
                        "    bne 7f\n") if args.callback_fiber else "")
            cleanup += (("    ldr r3, =0x2009c7b8\n"
                         "    movs r2, #0\n"
                         "    str r2, [r3]\n") if owned_work_trial else "")
            if args.callback_fiber:
                cleanup += ("    ldr r3, =0x2009c7b4\n"
                            "    str r2, [r3]\n"
                            "    ldr r3, =0x2009c7c0\n"
                            "    str r2, [r3]\n")
            cleanup += ("    mov r0, r6\n"
                        "    ldr r12, =0x0044ec6d\n"
                        "    blx r12\n")
            if args.callback_fiber:
                cleanup += "7:\n"
            pic_return = pic_return.replace("    mov r0, r5\n",
                                            cleanup + "    mov r0, r5\n")
        entry_text = entry_text.replace(return_site, pic_return, 1)
        quit_site = "quit_original:\n    ldr r2, [r4, #8]\n"
        if entry_text.count(quit_site) != 1:
            raise RuntimeError("PIC entry quit site changed")
        entry_text = entry_text.replace(
            quit_site, "quit_original:\n    mov sp, r4\n    ldr r2, [r4, #8]\n", 1)
    entry_source.write_text(entry_text, encoding="ascii")
    entry = DIAG / "entry.o"
    checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
             "-c", str(entry_source), "-o", str(entry)])
    objects.append(entry)
    if args.pic:
        bootstrap = DIAG / "phase3_pic_bootstrap.o"
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin",
                 *(["-DEVO_MAIN_PIC_OWNED_DATA_TRIAL"] if owned_pic_data_trial else []), "-c",
                 *(["-DEVO_MAIN_PIC_OWNED_WORK_TRIAL"] if owned_work_trial else []),
                 *(["-DEVO_MAIN_XIP_RELOC_TRIAL"] if xip_reloc_trial else []),
                 *(["-DEVO_MAIN_CALLBACK_FIBER_TRIAL"] if args.callback_fiber else []),
                 f"-DEVO_MAIN_HEAP_BYTES={heap_bytes}",
                 str(DEMO / "phase3_pic_bootstrap.c"), "-o", str(bootstrap)])
        objects.append(bootstrap)
    if archive_file_trial:
        if not MPY.is_file():
            raise RuntimeError("Archive file trial needs MPY v5 compiler")
        carrier_source = DIAG / "FESESS0.py"
        carrier_source.write_text("# FlowEVO session carrier; do not import.\n", encoding="ascii")
        carrier_mpy = DIAG / "FESESS0.mpy"
        checked([str(MPY), "-mcache-lookup-bc", "-msmall-int-bits=31", "-s",
                 "FESESS0.py", "-o", str(carrier_mpy), str(carrier_source)])
        name = b"FESESS0"
        mpy = carrier_mpy.read_bytes()
        prefix = (int(0x213).to_bytes(4, "little") + bytes(4) +
                  len(name).to_bytes(4, "little") + name + b"\0" +
                  bytes(4) + mpy + b"\0\0")
        if len(prefix) != 52 or prefix.count(b"FESESS0.py") != 1:
            raise RuntimeError("unexpected MPY carrier prefix; inspect format before storage trial")
        filename_digit = prefix.index(b"FESESS0.py") + 6
        header = (f"#define EVO_PREFIX_NAME_DIGIT_OFFSET 18u\n"
                  f"#define EVO_PREFIX_FILENAME_DIGIT_OFFSET {filename_digit}u\n"
                  f"#define EVO_PREFIX_NAME_OFFSET {prefix.index(name)}u\n"
                  f"#define EVO_PREFIX_FILENAME_OFFSET {prefix.index(b'FESESS0.py')}u\n"
                  f"#define EVO_PREFIX_NAME_FAMILY_OFFSET {prefix.index(name) + 4}u\n"
                  f"#define EVO_PREFIX_FILENAME_FAMILY_OFFSET {prefix.index(b'FESESS0.py') + 4}u\n"
                  f"#define EVO_MPY_BASE_BYTES {len(mpy) + 2}u\n"
                  "static const unsigned char evo_module_prefix[] = {\n" +
                  "".join("    " + ",".join(f"0x{value:02x}" for value in prefix[i:i + 12]) + ",\n"
                          for i in range(0, len(prefix), 12)) + "};\n")
        (DIAG / "phase3_main_archive_prefix.h").write_text(header, encoding="ascii")
    for stem in ("phase3_main_guest_runtime", "phase3_main_diagnostic_stubs"):
        target = DIAG / f"{stem}.o"
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                 "-fdata-sections", *pic_flags,
                 *(["-DEVO_MAIN_DIRECT_POLL"] if args.direct_poll else []),
                 *(["-DEVO_MAIN_CALLBACK_FIBER_TRIAL"] if args.callback_fiber else []),
                 *(["-DEVO_MAIN_RAM_RESTORE_TRIAL"] if restore_trial else []),
                 *(["-DEVO_MAIN_RAM_FILE_TRIAL"] if ram_file_trial else []),
                 *(["-DEVO_MAIN_ARCHIVE_FILE_TRIAL"] if archive_file_trial else []),
                 *(["-DEVO_MAIN_OS_MATRIX_TRIAL"] if os_matrix_trial else []),
                 *(["-DEVO_MAIN_OS_EQUATION_TRIAL"] if os_equation_trial else []),
                 *(["-DEVO_MAIN_OS_EQUATION_MIRROR_TRIAL"] if os_equation_mirror_trial else []),
                 *(["-DEVO_MAIN_OS_STACK_TRIAL"] if os_stack_trial else []),
                 *(["-DEVO_MAIN_PIC_OWNED_DATA_TRIAL"] if owned_pic_data_trial else []),
                 *(["-DEVO_MAIN_PIC_OWNED_WORK_TRIAL"] if owned_work_trial else []),
                 *(["-DEVO_MAIN_XIP_RELOC_TRIAL"] if xip_reloc_trial else []),
                 *(["-DEVO_MAIN_ON_TRIAL"] if on_trial else []),
                 *(["-DEVO_MAIN_IRQ13_MASK_TRIAL"] if irq13_mask_trial else []),
                 *(["-DEVO_MAIN_RTC_SET_TRIAL"] if rtc_set_trial else []),
                 *(["-DEVO_MAIN_BATTERY_TRIAL"] if battery_trial else []),
                 *(["-DEVO_MAIN_BATTERY_CACHE_TRIAL"] if battery_cache_trial else []),
                 f"-DEVO_MAIN_HEAP_BYTES={heap_bytes}",
                 *(["-DEVO_MAIN_OOM_TRIAL"] if oom_trial else []),
                 "-I", str(DEMO), "-c", str(DEMO / f"{stem}.c"),
                 "-o", str(target)])
        objects.append(target)
    if oom_trial:
        oom_object = DIAG / "phase3_main_oom_trial.o"
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                 "-fdata-sections", *pic_flags,
                 f"-DEVO_MAIN_OOM_HEADROOM={oom_headroom}", "-c",
                 str(DEMO / "phase3_main_oom_trial.c"), "-o", str(oom_object)])
        objects.append(oom_object)
    if archive_file_trial:
        archive = DIAG / "phase3_main_archive.o"
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                 "-fdata-sections", *pic_flags, "-I", str(DIAG), "-c",
                 str(DEMO / "phase3_main_archive.c"), "-o", str(archive)])
        objects.append(archive)
        named = DIAG / "phase3_main_archive_named.o"
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                 "-fdata-sections", *pic_flags, "-I", str(DIAG), "-c",
                 str(DEMO / "phase3_main_archive_named.c"), "-o", str(named)])
        objects.append(named)
    if os_matrix_trial:
        os_matrix = DIAG / "phase3_main_os_matrix.o"
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                 "-fdata-sections", *pic_flags, "-c",
                 str(DEMO / "phase3_main_os_matrix.c"), "-o", str(os_matrix)])
        objects.append(os_matrix)
    if os_equation_trial:
        os_equation = DIAG / "phase3_main_os_equation.o"
        checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
                 "-ffreestanding", "-fno-builtin", "-ffunction-sections",
                 "-fdata-sections", *pic_flags, "-c",
                 str(DEMO / "phase3_main_os_equation.c"), "-o", str(os_equation)])
        objects.append(os_equation)

    linker = DIAG / "main_guest.ld"
    original_linker = (DEMO / "phase3_guest.ld").read_text(encoding="ascii")
    old_ram = "ORIGIN = 0x200ab000, LENGTH = 0x6000"
    if original_linker.count(old_ram) != 1:
        raise RuntimeError("unexpected base linker RAM region")
    linker_text = original_linker.replace(
        old_ram, "ORIGIN = 0x20100000, LENGTH = 0x20000" if args.pic else
        "ORIGIN = 0x20100000, LENGTH = 0x10000")
    if owned_pic_data_trial:
        linker_text = linker_text.replace("  /DISCARD/ :",
            "  __rel_dyn_start = ADDR(.rel.dyn);\n"
            "  __rel_dyn_end = ADDR(.rel.dyn) + SIZEOF(.rel.dyn);\n"
            "  /DISCARD/ :")
    linker.write_text(linker_text, encoding="ascii")
    elf = DIAG / "flowevo-main1-diagnostic.elf"
    if args.pic:
        newlib = BUILD / (("newlib-pic-nontext-build" if owned_pic_data_trial else
                           "newlib-pic-build") + "/arm-none-eabi/newlib")
        if any(not (newlib / name).is_file() for name in ("libc.a", "libm.a")):
            raise RuntimeError("run build_pic_newlib_wsl.sh before the PIC guest trial")
        libraries = [str(newlib / "libc.a"), str(newlib / "libm.a"),
                     "-lgcc", "-lnosys"]
    else:
        libraries = ["-lc", "-lm", "-lgcc", "-lnosys"]
    command = ["arm-none-eabi-g++", "-mcpu=cortex-m33", "-mthumb", "-nostartfiles",
               "-specs=nosys.specs", *(("-nodefaultlibs", "-Wl,-pie") if args.pic else ()),
               *(["-Wl,--wrap=malloc", "-Wl,--wrap=realloc", "-Wl,--wrap=calloc"]
                 if oom_trial else []),
               f"-Wl,-T,{linker}",
               f"-Wl,--defsym=__image_base=0x{args.base:08x}", "-Wl,--gc-sections",
               "-Wl,-e,evo_entry", f"-Wl,-Map,{DIAG / 'flowevo-main1-diagnostic.map'}",
               "-o", str(elf), *map(str, objects), "-Wl,--start-group",
               *libraries, "-Wl,--end-group"]
    linked = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    (DIAG / "link.log").write_text(linked.stdout + linked.stderr, encoding="utf-8")
    if linked.returncode:
        raise RuntimeError(f"diagnostic main1 link failed: {linked.stderr[-3500:]}")
    if args.pic:
        import re
        entry_symbols = checked(["arm-none-eabi-nm", str(elf)])
        entry_match = re.search(r"^([0-9a-f]+) T evo_entry$", entry_symbols, re.M)
        if not entry_match or int(entry_match[1], 16) != args.base:
            raise RuntimeError("PIC entry address differs from Archive image base")
    binary = DIAG / "flowevo-main1-diagnostic.bin"
    checked(["arm-none-eabi-objcopy", "-O", "binary", str(elf), str(binary)])
    size = checked(["arm-none-eabi-size", str(elf)]).strip()
    summary = {"diagnostic_only": True, "upstream_main1_linked": True,
               "pic_trial": args.pic,
               "owned_pic_data_trial": owned_pic_data_trial,
               "owned_work_trial": owned_work_trial,
               "oom_trial": oom_trial,
               "oom_headroom_bytes": oom_headroom if oom_trial else None,
               "xip_reloc_trial": xip_reloc_trial,
               "direct_poll": args.direct_poll,
               "callback_fiber_trial": args.callback_fiber,
               "battery_trial": battery_trial,
               "battery_cache_trial": battery_cache_trial,
               "ram_restore_trial": restore_trial,
               "os_stack_trial": os_stack_trial,
               "ram_file_trial": ram_file_trial,
               "archive_file_trial": archive_file_trial,
               "os_matrix_trial": os_matrix_trial,
               "os_equation_trial": os_equation_trial,
               "os_equation_mirror_trial": os_equation_mirror_trial,
               "linked_address": f"0x{args.base:08x}",
               "object_count": len(objects), "image_bytes": binary.stat().st_size,
               "size": size,
               "missing_services_replaced_by_placeholders": 20 if ram_file_trial else 24,
               "disabled_giac_functions_trapped": 4,
               "disabled_giac_sheetptr_null": True,
               "diagnostic_ram_file_services": 4 if ram_file_trial else 0,
               "hardware_ready": False}
    (DIAG / "report.json").write_text(json.dumps(summary, indent=2) + "\n",
                                      encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
