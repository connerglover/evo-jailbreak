"""Cold-boot a disposable emulator Archive immediately after guest PF0."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_current_icon_gc import records
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_unsigned_archive_app import launcher_pointer


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="pf0-cold-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(ROOT / ".build/post-gc-order-hypothesis/lower-appvar-variant.flash",
                    flash)
    before = flash.read_bytes()
    program = ROOT / "deliver/GcFixPhysical14/PF0.py"
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "PF0", str(sent))
    stage_screen = output / "stage.png"
    stage_state = output / "stage.state"
    stage_report = run(output / "stage.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(flash), "--load-state", str(sent),
                       "--keys", KEYS, "--max-cycles", "650000000",
                       "--save-state", str(stage_state),
                       "--screenshot", str(stage_screen))
    installed = flash.read_bytes()
    changed = [at for at in range(0x680000, 0x1000000)
               if before[16 + at] != installed[16 + at]]
    if ("resets: 0 " not in stage_report or not changed or
            min(changed) < 0x00FBF8E8 or max(changed) >= 0x00FBFCE8 or
            records(installed)["GCBOOT"]["status"] != 255):
        raise RuntimeError("PF0 changed unexpected flash or old hook status")
    exit_screen = output / "exit-python.png"
    exit_state = output / "exit-python.state"
    exit_report = run(output / "exit-python.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(stage_state),
                      "--keys", "2nd mode wait=300", "--max-cycles", "500000000",
                      "--save-state", str(exit_state), "--screenshot", str(exit_screen))
    confirm_screen = output / "confirm-exit.png"
    confirm_report = run(output / "confirm-exit.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(flash), "--load-state", str(exit_state),
                         "--keys", "enter wait=500", "--max-cycles", "700000000",
                         "--screenshot", str(confirm_screen))
    state = output / "cold.state"
    screen = output / "cold.png"
    cold_report = run(output / "cold.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--max-cycles", "700000000",
                      "--save-state", str(state), "--screenshot", str(screen))
    pointer = launcher_pointer(cli, bundle, flash, state)
    result = {"pf0_guest_resets": 0, "pf0_archive_changed_bytes": len(changed),
              "old_gcboot_active": True,
              "cold_report": cold_report.strip().splitlines()[:5],
              "cold_home_screen": hashlib.sha256(screen.read_bytes()).hexdigest() == HOME_SHA256,
              "cold_launcher_pointer": f"0x{pointer:08x}",
              "python_exit_report": exit_report.strip().splitlines()[:5],
              "python_exit_screen_sha256": hashlib.sha256(exit_screen.read_bytes()).hexdigest(),
              "python_confirm_exit_report": confirm_report.strip().splitlines()[:5],
              "python_confirm_exit_screen_sha256": hashlib.sha256(confirm_screen.read_bytes()).hexdigest(),
              "evidence_dir": str(output),
              "scope": "disposable physical-order emulator fixture"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
