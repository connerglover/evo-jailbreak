"""Check ArchiveLayout's retired-header result after physical-order GCFIXA."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import HOME_SHA256, KEYS, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--post-gc", action="store_true")
    parser.add_argument("--source-flash", type=Path,
                        help="use a disposable installed replacement fixture")
    parser.add_argument("--finder", action="store_true",
                        help="run the bounded GCFIXA finder instead")
    parser.add_argument("--exit-python", action="store_true",
                        help="also exercise the Python quit confirmation")
    parser.add_argument("--check-apps-after-exit", action="store_true",
                        help="open both Apps from the live Home state after Python exit")
    args = parser.parse_args()
    if args.check_apps_after_exit and not args.exit_python:
        parser.error("--check-apps-after-exit requires --exit-python")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-fix-layout14-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    source = (args.source_flash.resolve() if args.source_flash else
              ROOT / ".build/gc-fix-physical-gc-524rmt1r/working.flash"
              if args.post_gc else ROOT / ".build/gc-fix14-q4ma8xm4/working.flash")
    shutil.copyfile(source, flash)
    before = flash.read_bytes()
    sent = output / "sent.state"
    program = ROOT / ("deliver/GcFixFind14.py" if args.finder else
                      "deliver/ArchiveLayout.py")
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "GCFINDER" if args.finder else "ARCHLAY", str(sent))
    screen = output / "screen.png"
    python_state = output / "python.state"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--save-state", str(python_state), "--screenshot", str(screen))
    if ("resets: 0 " not in report or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("ArchiveLayout reset or changed flash")
    result = {"guest_resets": 0, "flash_unchanged": True,
              "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
              "evidence_dir": str(output),
              "scope": "read-only Archive search on post-GC emulator flash"
              if args.post_gc else
              "read-only Archive search on final physical-order emulator flash"}
    if args.exit_python:
        exit_state = output / "exit.state"
        exit_screen = output / "exit.png"
        exit_report = run(output / "exit.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(flash), "--load-state", str(python_state),
                          "--keys", "2nd mode wait=300", "--max-cycles", "500000000",
                          "--save-state", str(exit_state),
                          "--screenshot", str(exit_screen))
        home_screen = output / "home.png"
        home_report = run(output / "home.txt", str(cli), "run", str(bundle),
                          "--flash-file", str(flash), "--load-state", str(exit_state),
                          "--keys", "enter wait=500", "--max-cycles", "700000000",
                          "--save-state", str(output / "home.state"),
                          "--screenshot", str(home_screen))
        if ("resets: 0 " not in exit_report or
                "resets: 0 " not in home_report or
                hashlib.sha256(home_screen.read_bytes()).hexdigest() != HOME_SHA256 or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError("Python quit reset, changed flash, or missed Home")
        result["python_quit_guest_resets"] = 0
        result["python_quit_home_screen"] = True
        if args.check_apps_after_exit:
            from probe_home_registry_state import read_state
            from validate_layout_app_installer import EVO_COLOR_SHA256
            from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256
            home_flash = output / "home.flash"
            shutil.copyfile(flash, home_flash)
            result["home_registry_after_python_exit"] = read_state(
                cli, bundle, home_flash, output / "home.state")
            cold_flash = output / "cold.flash"
            shutil.copyfile(home_flash, cold_flash)
            cold_state = output / "cold.state"
            cold_report = run(output / "cold.txt", str(cli), "run",
                              str(bundle), "--flash-file", str(cold_flash),
                              "--max-cycles", "700000000", "--save-state", str(cold_state))
            if "resets: 0 " not in cold_report:
                raise RuntimeError("comparison cold boot reset")
            result["home_registry_after_cold_boot"] = read_state(
                cli, bundle, cold_flash, cold_state)
            expected = {"evocolor": EVO_COLOR_SHA256,
                        "smartpad": SMARTPAD_OPEN_SHA256}
            for label, keys in (("evocolor", "down down down down enter wait=300"),
                                ("smartpad", "down down down right right enter wait=300")):
                app_screen = output / f"{label}-after-exit.png"
                app_flash = output / f"{label}-after-exit.flash"
                shutil.copyfile(home_flash, app_flash)
                app_report = run(output / f"{label}-after-exit.txt", str(cli),
                                 "run", str(bundle), "--flash-file", str(app_flash),
                                 "--load-state", str(output / "home.state"),
                                 "--keys", keys, "--max-cycles", "300000000",
                                 "--screenshot", str(app_screen))
                digest = hashlib.sha256(app_screen.read_bytes()).hexdigest()
                result[f"{label}_after_python_exit"] = {
                    "opened": digest == expected[label],
                    "screen_sha256": digest,
                    "screenshot": str(app_screen),
                    "guest_resets_zero": "resets: 0 " in app_report}
                if (app_flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                        before[16 + 0x380000:16 + 0x1000000]):
                    raise RuntimeError(f"{label} path changed signed images or Archive")
            if (flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                    before[16 + 0x380000:16 + 0x1000000]):
                raise RuntimeError("App launch after Python exit changed flash")
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
