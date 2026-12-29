"""Measure sequential archived-module imports in disposable emulator RAM.

The modules allocate RAM but write no flash. This is an installation-memory
probe, not a calculator-ready installer.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import KEYS, run


EXPECTED_SCREEN_SHA256 = "c46009e352f93492cb7fbd613ed540ffc4758be12baab2b6fc94df0abf658033"


LAUNCHER = """import gc
import sys
gc.collect()
print('FREE0', gc.mem_free())
for name in ('STAGEA', 'STAGEB'):
    stage = __import__(name)
    print('LIVE', stage.VALUE, gc.mem_free())
    del stage
    del sys.modules[name]
    gc.collect()
    print('FREE', gc.mem_free())
"""


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archived-stage-cleanup-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(flash))
    for index, name in enumerate(("STAGEA", "STAGEB"), 1):
        source = output / f"{name}.py"
        source.write_text(f"VALUE = {index}\nBLOCK = bytearray(4096)\n",
                          encoding="ascii")
        run(output / f"{name}-transfer.txt", str(sender), str(bundle),
            str(flash), str(source), name, str(output / f"{name}.state"),
            "--archive")
    launcher = output / "STAGELA.py"
    launcher.write_text(LAUNCHER, encoding="ascii")
    launcher_state = output / "launcher.state"
    run(output / "launcher-transfer.txt", str(sender), str(bundle), str(flash),
        str(launcher), "STAGELA", str(launcher_state))
    before = flash.read_bytes()
    screen = output / "screen.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(launcher_state),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    digest = hashlib.sha256(screen.read_bytes()).hexdigest()
    if ("resets: 0 " not in report or
            digest != EXPECTED_SCREEN_SHA256 or
            after[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("stage import reset or changed flash")
    result = {"guest_resets": 0, "archive_and_signed_images_unchanged": True,
              "screen_sha256": digest,
              "screenshot": str(screen), "evidence_dir": str(output),
              "scope": "two archived type-15 modules on disposable stock emulator flash"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
