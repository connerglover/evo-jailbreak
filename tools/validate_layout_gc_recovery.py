"""Recover a deleted-record Archive layout with guest GarbageCollect, then install an App.

Uses disposable emulator flash and the pinned OS bundle. No hardware is touched.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_layout_app_installer import build_installer
from probe_prefilled_archive_app import USER_PROGRAMS
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_layout_app_installer import (EVO_COLOR_SHA256, INSTALL_SHA256,
                                           RAM_CLEARED_SHA256)
from validate_unsigned_archive_app import launcher_pointer


GC_MENU_SHA256 = "154139665ba87b21c24df848a2d204cba0f3706bdcd7668b403a697e807657a4"
GC_DONE_SHA256 = "bf34d3e0b04d7100f9da2c8a0cae8619d95accf0811bc54c3d3268bb023fd356"
DIAGNOSTIC_SHA256 = "e2bc43336c078a5497d6f40a77db622826ca82aae6714511c1c48bbe9822bdc5"
PYTHON_SCREEN_SHA256 = "19932ff45346120f4d45dd4e3646dd80bb04d69b8edcaa3013eacc2de429c2df"
EASYDATA_MENU_SHA256 = "005fac456e69ab889da7de43aed7171ad925bdceb2342c8adeb73a97a92bbc38"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked_screen(path: Path, expected: str) -> None:
    if digest(path) != expected:
        raise RuntimeError(f"unexpected guest screen: {path} ({digest(path)})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path,
                        default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    if not cli.is_file() or not sender.is_file():
        parser.error("missing emulator binaries")
    output = Path(tempfile.mkdtemp(prefix="layout-gc-recovery-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle), "--flash-file", str(flash))
    baseline_flash = output / "baseline.flash"
    shutil.copyfile(flash, baseline_flash)

    cursor = 0x00FFFFD4
    for name, contents in USER_PROGRAMS:
        program = output / f"{name}.py"
        program.write_bytes(contents)
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            str(program), name, str(output / f"send-{name}.state"), "--archive")
        data = flash.read_bytes()
        if data[16 + cursor:16 + cursor + 4] != b"2TE#":
            raise RuntimeError(f"guest did not archive {name}")
        length = struct.unpack_from("<I", data, 16 + cursor + 16)[0]
        cursor -= ((length + 3) & ~3) + 44

    before_delete = flash.read_bytes()
    run(output / "delete.txt", str(sender), str(bundle), str(flash),
        "UNUSED", "USERNEXT", str(output / "delete.state"), "--delete-python")
    deleted = flash.read_bytes()
    changes = [i for i in range(0x680000, 0x1000000)
               if before_delete[16 + i] != deleted[16 + i]]
    if (len(changes) != 1 or changes[0] != 0x00FFFF68 or
            before_delete[16 + changes[0]] != 0xff or deleted[16 + changes[0]] != 0):
        raise RuntimeError("deletion changed more than the expected Archive status byte")

    home_state = output / "home.state"
    run(output / "home.txt", str(cli), "run", str(bundle), "--flash-file", str(flash),
        "--max-cycles", "700000000", "--save-state", str(home_state),
        "--screenshot", str(output / "home.png"))
    checked_screen(output / "home.png", HOME_SHA256)
    menu_state = output / "gc-menu.state"
    run(output / "gc-menu.txt", str(cli), "run", str(bundle), "--flash-file", str(flash),
        "--load-state", str(home_state), "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
        "--max-cycles", "2400000000", "--save-state", str(menu_state),
        "--screenshot", str(output / "gc-menu.png"))
    checked_screen(output / "gc-menu.png", GC_MENU_SHA256)
    run(output / "gc-done.txt", str(cli), "run", str(bundle), "--flash-file", str(flash),
        "--load-state", str(menu_state), "--keys", "down enter wait=1000",
        "--max-cycles", "1000000000", "--screenshot", str(output / "gc-done.png"))
    checked_screen(output / "gc-done.png", GC_DONE_SHA256)
    compacted = flash.read_bytes()
    if (compacted[16 + 0x380000:16 + 0x680000] !=
            deleted[16 + 0x380000:16 + 0x680000] or
            compacted[16 + 0x680000:16 + 0x1000000] ==
            deleted[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("GarbageCollect did not compact only the Archive region")

    directory = run(output / "directory.txt", str(sender), str(bundle), str(flash),
                    str(output / "directory.cbor"), str(output / "UNUSED"),
                    str(output / "directory.state"),
                    "--app-directory")
    if (directory.splitlines().count("USERKEEP type=15 archived=true") != 1 or
            directory.splitlines().count("USERTHRD type=15 archived=true") != 1 or
            "USERNEXT type=15 archived=true" in directory):
        raise RuntimeError("compaction did not retain only the two live programs")

    diagnostic_flash = output / "diagnostic.flash"
    shutil.copyfile(flash, diagnostic_flash)
    run(output / "diagnostic-send.txt", str(sender), str(bundle), str(diagnostic_flash),
        str(ROOT / "deliver/ArchiveLayout.py"), "ARCHLAY", str(output / "diagnostic.state"))
    run(output / "diagnostic-run.txt", str(cli), "run", str(bundle),
        "--flash-file", str(diagnostic_flash), "--load-state", str(output / "diagnostic.state"),
        "--keys", KEYS, "--max-cycles", "650000000",
        "--screenshot", str(output / "diagnostic.png"))
    checked_screen(output / "diagnostic.png", DIAGNOSTIC_SHA256)
    if diagnostic_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != compacted[16 + 0x680000:16 + 0x1000000]:
        raise RuntimeError("read-only diagnostic changed Archive")
    layout = "ARCHIVE 42 0 2 16775856"
    manifest = build_installer(layout, bundle, output / "INSTALL.py")
    record = int(manifest["app_record_vma"], 16)
    run(output / "install-send.txt", str(sender), str(bundle), str(flash),
        str(output / "INSTALL.py"), "INSTALL", str(output / "install.state"))
    report = run(output / "install.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(output / "install.state"),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(output / "install.png"))
    checked_screen(output / "install.png", INSTALL_SHA256)
    if "resets: 0" not in report or flash.read_bytes()[16 + 0x380000:16 + 0x680000] != compacted[16 + 0x380000:16 + 0x680000]:
        raise RuntimeError("installer reset the guest or changed signed images")

    cold_state = output / "cold.state"
    run(output / "cold.txt", str(cli), "run", str(bundle), "--flash-file", str(flash),
        "--max-cycles", "700000000", "--save-state", str(cold_state),
        "--screenshot", str(output / "cold.png"))
    checked_screen(output / "cold.png", HOME_SHA256)
    if launcher_pointer(cli, bundle, flash, cold_state) != record:
        raise RuntimeError("App did not register after cold boot")
    installed_directory = run(output / "installed-directory.txt", str(sender), str(bundle),
                              str(flash), str(output / "installed-directory.cbor"),
                              str(output / "installed-directory-unused"),
                              str(output / "installed-directory.state"), "--app-directory")
    for name in ("USERKEEP", "USERTHRD", "APPIMG"):
        if installed_directory.splitlines().count(f"{name} type=15 archived=true") != 1:
            raise RuntimeError(f"{name} missing from installed guest directory")
    run(output / "open.txt", str(cli), "run", str(bundle), "--flash-file", str(flash),
        "--load-state", str(cold_state), "--keys", "down down down down enter wait=300",
        "--max-cycles", "300000000", "--screenshot", str(output / "open.png"))
    checked_screen(output / "open.png", EVO_COLOR_SHA256)

    installed = flash.read_bytes()
    (output / "installed.flash").write_bytes(installed)
    python_flash = output / "python-compat.flash"
    shutil.copyfile(flash, python_flash)
    python_source = output / "TRIVIAL.py"
    python_source.write_bytes(b"print(123)")
    run(output / "python-send.txt", str(sender), str(bundle), str(python_flash),
        str(python_source), "TRIVIAL", str(output / "python-sent.state"))
    python_report = run(output / "python-run.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(python_flash), "--load-state",
                        str(output / "python-sent.state"), "--keys", KEYS,
                        "--max-cycles", "650000000",
                        "--screenshot", str(output / "python-run.png"))
    checked_screen(output / "python-run.png", PYTHON_SCREEN_SHA256)
    if ("resets: 0" not in python_report or
            python_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            installed[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("running an ordinary Python program damaged the App or reset the guest")
    run(output / "python-cold.txt", str(cli), "run", str(bundle),
        "--flash-file", str(python_flash), "--max-cycles", "700000000",
        "--save-state", str(output / "python-cold.state"),
        "--screenshot", str(output / "python-cold.png"))
    checked_screen(output / "python-cold.png", HOME_SHA256)
    run(output / "python-open.txt", str(cli), "run", str(bundle),
        "--flash-file", str(python_flash), "--load-state", str(output / "python-cold.state"),
        "--keys", "down down down down enter wait=300", "--max-cycles", "300000000",
        "--screenshot", str(output / "python-open.png"))
    checked_screen(output / "python-open.png", EVO_COLOR_SHA256)
    reset_state = output / "reset.state"
    reset_report = run(output / "reset.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(flash), "--load-state", str(cold_state),
                       "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                       "--max-cycles", "800000000", "--save-state", str(reset_state),
                       "--screenshot", str(output / "reset.png"))
    checked_screen(output / "reset.png", RAM_CLEARED_SHA256)
    if ("resets: 1 " not in reset_report or
            flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != installed[16 + 0x680000:16 + 0x1000000] or
            flash.read_bytes()[16 + 0x380000:16 + 0x680000] != installed[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest Reset RAM did not preserve Archive")
    reset_home_state = output / "reset-home.state"
    run(output / "reset-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(reset_state),
        "--keys", "enter wait=300", "--max-cycles", "300000000",
        "--save-state", str(reset_home_state), "--screenshot", str(output / "reset-home.png"))
    checked_screen(output / "reset-home.png", HOME_SHA256)
    if launcher_pointer(cli, bundle, flash, reset_home_state) != record:
        raise RuntimeError("App did not register after guest Reset RAM")
    run(output / "reset-open.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(reset_home_state),
        "--keys", "down down down down enter wait=300", "--max-cycles", "300000000",
        "--screenshot", str(output / "reset-open.png"))
    checked_screen(output / "reset-open.png", EVO_COLOR_SHA256)
    postreset_flash = output / "postreset-python.flash"
    shutil.copyfile(flash, postreset_flash)
    run(output / "postreset-python-send.txt", str(sender), str(bundle), str(postreset_flash),
        str(python_source), "TRIVIAL", str(output / "postreset-python.state"))
    postreset_report = run(output / "postreset-python-run.txt", str(cli), "run",
                           str(bundle), "--flash-file", str(postreset_flash),
                           "--load-state", str(output / "postreset-python.state"),
                           "--keys", KEYS, "--max-cycles", "650000000",
                           "--screenshot", str(output / "postreset-python.png"))
    checked_screen(output / "postreset-python.png", PYTHON_SCREEN_SHA256)
    if ("resets: 0" not in postreset_report or
            postreset_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            installed[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("ordinary Python failed after guest Reset RAM")
    baseline_home_state = output / "baseline-home.state"
    run(output / "baseline-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(baseline_flash), "--max-cycles", "700000000",
        "--save-state", str(baseline_home_state),
        "--screenshot", str(output / "baseline-home.png"))
    checked_screen(output / "baseline-home.png", HOME_SHA256)
    for label, source_flash, home in (("baseline", baseline_flash, baseline_home_state),
                                       ("installed", output / "installed.flash", cold_state),
                                       ("postreset", flash, reset_home_state)):
        easydata_flash = output / f"easydata-{label}.flash"
        shutil.copyfile(source_flash, easydata_flash)
        easydata_report = run(output / f"easydata-{label}.txt", str(cli), "run",
                              str(bundle), "--flash-file", str(easydata_flash),
                              "--load-state", str(home),
                              "--keys", "down down down right enter wait=500 enter wait=500",
                              "--max-cycles", "500000000",
                              "--screenshot", str(output / f"easydata-{label}.png"))
        checked_screen(output / f"easydata-{label}.png", EASYDATA_MENU_SHA256)
        expected_resets = 1 if label == "postreset" else 0
        if f"resets: {expected_resets} " not in easydata_report:
            raise RuntimeError(f"stock EasyData reset the {label} guest")
    summary = {"deleted_status_byte_vma": "0x00ffff68", "layout_after_gc": layout,
               "surviving_programs": ["USERKEEP", "USERTHRD"],
               "unsigned_app_record_vma": f"0x{record:08x}",
               "pre_reset_flash_sha256": hashlib.sha256(installed).hexdigest(),
               "ordinary_python_and_subsequent_app_launch_work": True,
               "ordinary_python_works_after_reset_ram": True,
               "stock_easydata_menu_matches_control_after_reset": True,
               "cold_boot_and_reset_ram_opened_app": True,
               "evidence_dir": str(output),
               "scope": "disposable emulator flash and one deleted-record GC case; no hardware or OS updater"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
