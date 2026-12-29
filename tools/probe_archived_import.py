"""Check whether a Python script archived through USB can be imported.

This uses disposable stock emulator flash. It does not run an exploit payload
or produce a calculator installer.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import KEYS, run


EXPECTED_SCREEN_SHA256 = "b734da244bc9433cd8916d63ea458513574e14cbd98a31863996e3eb86dc54d0"


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archived-import-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(flash))
    module = output / "EVMOD.py"
    module.write_text("VALUE = 42\n", encoding="ascii")
    module_state = output / "module.state"
    run(output / "module-transfer.txt", str(sender), str(bundle), str(flash),
        str(module), "EVMOD", str(module_state), "--archive")
    launcher = output / "LOADMOD.py"
    launcher.write_text("import EVMOD\nprint('IMPORT', EVMOD.VALUE)\n", encoding="ascii")
    launcher_state = output / "launcher.state"
    run(output / "launcher-transfer.txt", str(sender), str(bundle), str(flash),
        str(launcher), "LOADMOD", str(launcher_state))
    screen = output / "screen.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(launcher_state),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    digest = hashlib.sha256(screen.read_bytes()).hexdigest()
    if "resets: 0 " not in report or digest != EXPECTED_SCREEN_SHA256:
        raise RuntimeError("archived script did not print IMPORT 42")
    result = {"guest_resets": 0 if "resets: 0 " in report else None,
              "screen_sha256": digest,
              "screenshot": str(screen), "evidence_dir": str(output),
              "scope": "archived type-15 Python import on disposable stock emulator flash"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
