"""Trace a far Thumb callback across an intact ARM Giac image in Archive.

The Giac bytes are stored and jumped over, not called. This proves the large
guest XIP delivery path, not a working Giac runtime or FlowCE port.
"""

from __future__ import annotations

import pathlib
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import hashlib
import json
import os
import re
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
from pack_module import package
from validate_launcher_hook import check_firmware, read_word
from validate_shell import checked

BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
ELF = ROOT / ".build/flowce/phase3/phase3_eval.elf"
MPY = ROOT / ".build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe"
EMU = ROOT.parent / "ti84evo-emu"
HEADER = 16


def main() -> None:
    check_firmware(BUNDLE)
    if not ELF.is_file() or not MPY.is_file():
        raise RuntimeError("build Phase 3 first: python demo/flowce/link_phase3.py --compile-all")
    out = pathlib.Path(tempfile.mkdtemp(prefix="giac-xip-", dir=ROOT / ".build/flowce"))
    giac = out / "giac.bin"
    checked(["arm-none-eabi-objcopy", "-j", ".text", "-j", ".rodata",
             "-O", "binary", str(ELF), str(giac)], ROOT)
    image = giac.read_bytes()
    if len(image) < 1_000_000 or len(image) % 4:
        raise RuntimeError("unexpected Giac image size or alignment")
    asm = out / "envelope.S"
    asm.write_text(""".syntax unified
.thumb
.text
.global evo_entry
.thumb_func
evo_entry:
    b.w far_callback
giac_image:
    .incbin \"giac.bin\"
far_callback:
    movw r2, #0xc798
    movt r2, #0x2009
    movs r3, #97
    str r3, [r2]
    movw r3, #0x43dd
    movt r3, #0x0067
    bx r3
""", encoding="ascii")
    obj = out / "envelope.o"
    code_file = out / "envelope.bin"
    checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-c",
             str(asm), "-o", str(obj)], out)
    if "There are no relocations in this file." not in checked(
            ["arm-none-eabi-readelf", "-r", str(obj)], ROOT):
        raise RuntimeError("XIP envelope has unresolved relocations")
    checked(["arm-none-eabi-objcopy", "-j", ".text", "-O", "binary",
             str(obj), str(code_file)], ROOT)
    code = code_file.read_bytes()
    if code[4:4 + len(image)] != image:
        raise RuntimeError("Giac image changed in the XIP envelope")
    far = 4 + len(image)
    source = out / "GIACTXT.py"
    source.write_text("# Native XIP storage carrier; never import.\n", encoding="ascii")
    compiled = out / "GIACTXT.mpy"
    checked([str(MPY), "-mcache-lookup-bc", "-msmall-int-bits=31", "-s", "GIACTXT.py",
             "-o", str(compiled), str(source)], ROOT)
    native = out / "GIACTXT.8mp2"
    # Two bytes before the image place this carrier on a word boundary in the
    # tested fresh-Archive layout. The validator checks the actual address.
    native.write_bytes(package("GIACTXT", compiled.read_bytes() + b"\0\0" + code))
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    checked(["cargo", "build", "--release", "-p", "evo-cli"], EMU, env)
    checked(["cargo", "build", "--release", "--bin", "evo-jailbreak",
             "--bin", "send_native"], ROOT, env)
    cli = str(EMU / "target/release/evo-cli.exe")
    sender = str(EMU / "target/release/evo-jailbreak.exe")
    native_sender = str(EMU / "target/release/send_native.exe")
    flash = out / "calc.flash"
    checked([cli, "provision", str(BUNDLE), "--flash-file", str(flash)], ROOT)
    sent = out / "carrier.state"
    checked([native_sender, str(BUNDLE), str(flash), str(native), str(sent)], ROOT)
    array = flash.read_bytes()[HEADER:HEADER + (16 << 20)]
    at = array.find(code)
    if at < 0 or array.find(code, at + 1) >= 0 or at % 4:
        raise RuntimeError(f"XIP code absent, duplicate, or unaligned at {at:#x}")
    template = (DEMO / "xip_hook_template.S").read_text(encoding="ascii")
    hook = out / "hook.S"
    hook.write_text(template.replace("__CODE_BASE__", f"0x{at:08x}")
                    .replace("__CODE_POINTER__", f"0x{at | 1:08x}")
                    .replace("__FIRST_WORD__", f"0x{int.from_bytes(code[:4], 'little'):08x}"),
                    encoding="ascii")
    program = out / "XIPLONG.py"
    checked([sys.executable, str(ROOT / "tools/build.py"), str(hook),
             "--output", str(program)], ROOT)
    installed_source = out / "installed.state"
    checked([sender, str(BUNDLE), str(flash), str(program), "XIPLONG",
             str(installed_source)], ROOT)

    def step(label: str, previous: pathlib.Path, keys: str, cycles: int,
             trace_range: str | None = None) -> tuple[pathlib.Path, str]:
        state = out / f"{label}.state"
        command = [cli, "run", str(BUNDLE), "--flash-file", str(flash),
                   "--load-state", str(previous), "--keys", keys,
                   "--max-cycles", str(cycles), "--save-state", str(state)]
        if trace_range:
            command += ["--trace-range", trace_range]
        report = checked(command, ROOT)
        (out / f"{label}.txt").write_text(report, encoding="utf-8")
        if "resets: 0" not in report or "stop: cycle-limit" not in report:
            raise RuntimeError(f"guest failed during {label}: {report[-600:]}")
        return state, report

    listing, _ = step("listing", installed_source,
                      "on wait=300 right right right down down enter wait=300", 450_000_000)
    installed, _ = step("install", listing, "enter wait=500", 180_000_000)
    if (read_word(cli, BUNDLE, flash, installed, 0x200a75e0)[0] != 0x2009c7a0 or
            read_word(cli, BUNDLE, flash, installed, 0x2009c7ac)[0] != at | 1):
        raise RuntimeError("SmartPad hook does not point at the XIP envelope")
    prompt, _ = step("quit-prompt", installed, "on wait=300", 120_000_000)
    home, _ = step("home", prompt, "enter wait=300", 120_000_000)
    pad, trace = step("smartpad", home, "down down down right right enter wait=300",
                      300_000_000, f"{at:08x}..{at + len(code):08x}")
    if (not re.search(rf"N {at:08x}: b.w 0x{at + far:x}", trace) or
            f"N {at + far:08x}: movw r2, #0xc798" not in trace or
            read_word(cli, BUNDLE, flash, pad, 0x2009c798)[0] != 97):
        raise RuntimeError("far callback did not execute through SmartPad")
    left, _ = step("leave", pad, "yequ wait=300", 120_000_000)
    again, _ = step("listing-again", left,
                    "right right right down down enter wait=300", 300_000_000)
    cleanup, _ = step("cleanup", again, "enter wait=500", 180_000_000)
    if read_word(cli, BUNDLE, flash, cleanup, 0x200a75e0)[0] != 0x00674390:
        raise RuntimeError("SmartPad slot was not restored")
    result = {"giac_image_bytes": len(image), "giac_image_sha256": hashlib.sha256(image).hexdigest(),
              "envelope_bytes": len(code), "envelope_flash_address": f"0x{at:08x}",
              "far_callback_address": f"0x{at + far:08x}",
              "guest_usb": True, "smartpad_native_trace": True, "cleanup": True,
              "giac_instructions_executed": False, "physical_hardware": "untested",
              "evidence_dir": str(out)}
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
