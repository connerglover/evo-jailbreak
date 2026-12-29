"""Emulator-only trial of the OS's deferred Reset RAM status writer.

Never transfer the generated TRESET.py to hardware. This is a behavior
probe, not an installer or a guarded production reset entry point.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

import cbor2

from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from validate_archive_wrap import HOME_SHA256, KEYS, run


EMPTY_SCREEN_SHA256 = "736bfe9a9cceb300cc2d328285e340f4758c68a5fa6275fe4b71dddff64b9118"
CONTROL_SCREEN_SHA256 = "e6ddaf38effbfe08bf7aff2aca5a599b942ae5819103a7d407284e70a1c4a0b7"


SOURCE = """/* Emulator-only deferred Reset RAM request. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {lr}
    movs r0,#12
    ldr r3,=0x00118725
    blx r3
    movs r0,#85
    pop {pc}
.ltorg
"""

CONTROL_SOURCE = """/* Emulator-only native return control. */
.syntax unified
.thumb
.section .text,"ax",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    movs r0,#85
    bx lr
"""

RESTORE_VTOR = """    cpsid i
    ldr r0,=0xe000ed08
    ldr r1,=0x00100400
    str r1,[r0]
    dsb
    isb
    cpsie i
    movs r0,#12"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_flash", type=Path)
    parser.add_argument("--control", action="store_true",
                        help="return 42 without requesting Reset RAM")
    parser.add_argument("--restore-vtor", action="store_true",
                        help="restore the OS flash vector table before the request")
    parser.add_argument("--exploratory", action="store_true",
                        help="record screens without stock-screen assertions")
    args = parser.parse_args()
    if args.control and args.restore_vtor:
        parser.error("control and restore-vtor are separate trials")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="deferred-reset-", dir=ROOT / ".build"))
    source = output / "reset_request.S"
    native_source = (CONTROL_SOURCE if args.control else
                     SOURCE.replace("    movs r0,#12", RESTORE_VTOR)
                     if args.restore_vtor else SOURCE)
    source.write_text(native_source, encoding="utf-8")
    payload, _ = compile_payload(source, output / "native")
    template = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    program = output / "TRESET.py"
    program.write_text("# Emulator-only Reset RAM status probe.\n" +
                       template.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                       encoding="utf-8")
    flash = output / "working.flash"
    shutil.copyfile(args.stock_flash.resolve(), flash)
    before = flash.read_bytes()
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "TRESET", str(sent))
    screen = output / "run.png"
    state = output / "run.state"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "900000000",
                 "--save-state", str(state), "--screenshot", str(screen))
    after = flash.read_bytes()
    screen_hash = hashlib.sha256(screen.read_bytes()).hexdigest()
    if (not args.exploratory and
            ("resets: 0 " not in report or
             screen_hash != (CONTROL_SCREEN_SHA256 if args.control else EMPTY_SCREEN_SHA256)) or
            after[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("unexpected screen, reset, or signed-image / Archive mutation")
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/inf/res?name=directory", "--usb-out", str(directory))
    entries = cbor2.loads(directory.read_bytes())["data"]
    program_present = any(entry.get("dispName") == b"TRESET" for entry in entries)
    if not args.exploratory and program_present != args.control:
        raise RuntimeError("Python RAM program presence did not match reset request")
    home_hash = None
    if not args.control:
        home = output / "home.png"
        home_report = run(output / "home.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(flash), "--load-state", str(state),
                          "--keys", "enter wait=300", "--max-cycles", "300000000",
                          "--screenshot", str(home))
        home_hash = hashlib.sha256(home.read_bytes()).hexdigest()
        if (not args.exploratory and
                ("resets: 0 " not in home_report or home_hash != HOME_SHA256)):
            raise RuntimeError("deferred reset did not return to stock Home")
    summary = {
        "control": args.control,
        "restore_vtor": args.restore_vtor,
        "exploratory": args.exploratory,
        "program": str(program),
        "program_sha256": hashlib.sha256(program.read_bytes()).hexdigest(),
        "emulator_report": report.splitlines()[:5],
        "screenshot_sha256": screen_hash,
        "python_program_present_after_run": program_present,
        "home_screen_sha256_after_enter": home_hash,
        "archive_unchanged":
            after[16 + 0x680000:16 + 0x1000000] ==
            before[16 + 0x680000:16 + 0x1000000],
        "signed_images_unchanged":
            after[16 + 0x380000:16 + 0x680000] ==
            before[16 + 0x380000:16 + 0x680000],
        "scope": "disposable emulator flash only",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
