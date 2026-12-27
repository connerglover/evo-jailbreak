"""Exercise the OS Reset RAM menu with unsigned SmartPad on disposable emulator flash.

Input is a completed validate_repeat_compaction.py evidence directory. This
tests an actual guest-requested system reset, not physical calculator hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import run
from validate_unsigned_archive_app import HEADER, RECORD, START, launcher_pointer


SCREENS = {
    "memory": "e3a5170d95b1942c03b984a3eddf7e8e126b7d562308c532246d3adabea6bc13",
    "reset_menu": "ebbf755730fdbc353cdf6f014e366b56b883a914a149d3a82ec83255f8609c56",
    "confirm": "0174e5d11095b8fd7d1aafd31721ccb329936b282e7411c87431b2cd19c2ce75",
    "cleared": "bb283e691c89714d4daf16a01ebadd25ddbdd8e7eb6f3bbf847ffbe1d6a4db30",
    "home": "a9e46fe62a7024878c4efe26ccd08f247e0ab0c06e2983e6d41504fce91b8e44",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path,
                        default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    source, bundle, target = args.evidence_dir.resolve(), args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    prior = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    if (prior.get("app_source") != "relocated_stock_smartpad" or
            not prior.get("fresh_boot_registered_app") or
            not prior.get("callback_reached")):
        parser.error("input evidence must show relocated SmartPad after two compaction cycles")
    first = json.loads((Path(prior["first_cycle_evidence_dir"]) / "summary.json")
                       .read_text(encoding="utf-8"))
    app = json.loads((Path(first["source_evidence_dir"]) / "summary.json")
                     .read_text(encoding="utf-8"))
    callback = int(app["image_manifest"]["callback_vma"], 16) & ~1
    cli = target / "evo-cli.exe"
    if not cli.is_file():
        parser.error(f"missing emulator CLI: {cli}")

    output = Path(tempfile.mkdtemp(prefix="ram-reset-menu-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(source / "cold.flash", flash)
    original = flash.read_bytes()
    if original[:8] != b"EVOFLASH" or len(original) < 16 + 0x1000000:
        raise RuntimeError("unexpected emulator flash format")

    stages = (
        ("memory", None, "wait=2500 2nd toggle wait=500", 850000000, 0),
        ("reset_menu", "memory", "7 wait=500", 300000000, 0),
        ("confirm", "reset_menu", "1 wait=500", 300000000, 0),
        ("cleared", "confirm", "2 wait=1000", 600000000, 1),
        ("home", "cleared", "enter wait=300", 300000000, 1),
    )
    before_reset = None
    for name, previous, keys, cycles, resets in stages:
        state = output / f"{name}.state"
        screenshot = output / f"{name}.png"
        command = [str(cli), "run", str(bundle), "--flash-file", str(flash)]
        if previous:
            command += ["--load-state", str(output / f"{previous}.state")]
        command += ["--keys", keys, "--max-cycles", str(cycles),
                    "--save-state", str(state), "--screenshot", str(screenshot)]
        report = run(output / f"{name}.txt", *command)
        if (f"resets: {resets} " not in report or
                "stop: cycle-limit" not in report or
                hashlib.sha256(screenshot.read_bytes()).hexdigest() != SCREENS[name]):
            raise RuntimeError(f"OS Reset RAM stage {name} did not match the observed guest path")
        if name == "confirm":
            before_reset = flash.read_bytes()

    assert before_reset is not None
    after_reset = flash.read_bytes()
    if (after_reset[16 + 0x380000:16 + 0x680000] !=
            before_reset[16 + 0x380000:16 + 0x680000] or
            after_reset[16 + 0x680000:16 + 0x1000000] !=
            before_reset[16 + 0x680000:16 + 0x1000000] or
            after_reset[16 + START:16 + HEADER + 44] !=
            original[16 + START:16 + HEADER + 44]):
        raise RuntimeError("Reset RAM altered signed firmware or the unsigned Archive App")
    if launcher_pointer(cli, bundle, flash, output / "home.state") != RECORD:
        raise RuntimeError("unsigned App launcher did not register after OS Reset RAM")

    launch_flash = output / "callback.flash"
    shutil.copyfile(flash, launch_flash)
    launched = run(output / "callback.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(launch_flash), "--load-state",
                   str(output / "home.state"), "--keys",
                   "down down down down enter wait=300", "--break", f"{callback:08x}",
                   "--max-cycles", "300000000")
    if (f"stop: breakpoint pc=0x{callback:08x}" not in launched or
            "resets: 1 " not in launched):
        raise RuntimeError("relocated SmartPad callback did not run after OS Reset RAM")
    open_flash = output / "open.flash"
    shutil.copyfile(flash, open_flash)
    open_screen = output / "open.png"
    opened = run(output / "open.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(open_flash), "--load-state", str(output / "home.state"),
                 "--keys", "down down down down enter wait=300", "--max-cycles", "300000000",
                 "--screenshot", str(open_screen))
    if ("resets: 1 " not in opened or
            hashlib.sha256(open_screen.read_bytes()).hexdigest() != prior["open_sha256"]):
        raise RuntimeError("relocated SmartPad opening screen changed after OS Reset RAM")

    summary = {
        "source_evidence_dir": str(source),
        "guest_requested_system_resets": 1,
        "reset_ram_screen_sha256": SCREENS["cleared"],
        "firmware_and_archive_unchanged_by_ram_reset": True,
        "fresh_launcher_registered": True,
        "smartpad_callback_reached": True,
        "smartpad_open_sha256": prior["open_sha256"],
        "evidence_dir": str(output),
        "scope": "OS Reset RAM menu in emulator; no physical hardware or OS-managed installation",
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
