"""Transfer one EVOP carrier into disposable emulator flash and launch it."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import parse_transfer_source
from probe_gc_boot_app import fixture
from validate_archive_wrap import HOME_SHA256, run


ENTRY = 0x20170040


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("carrier", type=Path, help="built #EVOP1 Python carrier")
    parser.add_argument("--name", required=True,
                        help="1..8 uppercase letters for the calculator variable")
    parser.add_argument("--installed-flash", type=Path,
                        help="guest-installed runner flash instead of a host prototype")
    parser.add_argument("--keys", default="down down down down enter wait=300")
    parser.add_argument("--break-entry", action="store_true",
                        help="stop before program entry and save a GDB-ready state")
    parser.add_argument("--expect-screen-sha256",
                        help="fail if the launched program screen differs")
    args = parser.parse_args()
    if (not 1 <= len(args.name) <= 8 or
            any(letter not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for letter in args.name)):
        parser.error("--name must be 1..8 uppercase letters")
    carrier = args.carrier.resolve()
    container = parse_transfer_source(carrier.read_text(encoding="ascii"))
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-emulate-", dir=ROOT / ".build"))
    if args.installed_flash:
        flash = output / "working.flash"
        shutil.copyfile(args.installed_flash.resolve(), flash)
    else:
        flash, _ = fixture(output, runner=True)
    original = flash.read_bytes()
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), args.name, str(output / "sent.state"), "--archive")
    if flash.read_bytes()[16 + 0x380000:16 + 0x680000] != original[16 + 0x380000:16 + 0x680000]:
        raise RuntimeError("program transfer changed signed images")
    home = output / "home.state"
    boot = run(output / "home.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--max-cycles", "700000000",
               "--save-state", str(home), "--screenshot", str(output / "home.png"))
    if ("resets: 0 " not in boot or
            hashlib.sha256((output / "home.png").read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("runner did not boot to Home")
    command = [str(cli), "run", str(bundle), "--flash-file", str(flash),
               "--load-state", str(home), "--keys", args.keys,
               "--max-cycles", "400000000", "--save-state", str(output / "program.state"),
               "--screenshot", str(output / "program.png")]
    if args.break_entry:
        command += ["--break", f"{ENTRY:08x}"]
    report = run(output / "program.txt", *command)
    expected = (f"stop: breakpoint pc=0x{ENTRY:08x}" if args.break_entry
                else "stop: cycle-limit")
    if expected not in report or "resets: 0 " not in report:
        raise RuntimeError(f"EVOP program did not reach its expected stop: {report}")
    screen_hash = hashlib.sha256((output / "program.png").read_bytes()).hexdigest()
    if args.expect_screen_sha256 and screen_hash != args.expect_screen_sha256.lower():
        raise RuntimeError(f"program screen differs: {screen_hash}")
    result = {"variable": args.name, "container_sha256": hashlib.sha256(container).hexdigest(),
              "breakpoint_reached": args.break_entry,
              "program_screenshot": str(output / "program.png"),
              "program_state": str(output / "program.state"),
              "program_screenshot_sha256": screen_hash,
              "scope": "disposable emulator flash only", "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
