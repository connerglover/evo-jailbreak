"""Read the first OS event dispatched for Home Down and Enter guest keys."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from trace_boot_validation import read_registers
from validate_archive_wrap import run


FLASH = ROOT / ".build/v7-prompt-hook-install-tocdwyr5/working.flash"
STATE = ROOT / ".build/v7-prompt-hook-install-tocdwyr5/reset-run.state"
FLASH_SHA = "8bff5634a5adfeda142650b845ebea41458ca981c6351fffc5d27e579745d8bd"
STATE_SHA = "0930e11ea9d80d0cb1964a086be6329c391df1721a6714eaa7c81311fcbcb89a"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> dict:
    if digest(FLASH) != FLASH_SHA or digest(STATE) != STATE_SHA:
        raise RuntimeError("pinned Home fixture differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-home-events-", dir=ROOT / ".build"))
    cases = {}
    for label in ("down", "enter"):
        flash = output / f"{label}.flash"
        shutil.copyfile(FLASH, flash)
        state = output / f"{label}.state"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(STATE),
                     "--keys", f"{label} wait=300", "--break", "00444410",
                     "--max-cycles", "300000000", "--save-state", str(state))
        regs = read_registers(cli, bundle, flash, state, (0, 1, 2, 15))
        if ("stop: breakpoint pc=0x00444410" not in report or
                regs[15] != 0x00444410 or flash.read_bytes() != FLASH.read_bytes()):
            raise RuntimeError(f"{label} did not dispatch a key event without flash writes")
        cases[label] = {"token": f"0x{regs[0]:04x}",
                        "registers": {str(k): f"0x{v:08x}" for k, v in regs.items()}}
    if cases["down"]["token"] == cases["enter"]["token"]:
        raise RuntimeError("Down and Enter unexpectedly share an OS event token")
    result = {"scope": "read-only disposable guest, manually injected keys", "output": str(output),
              "cases": cases, "persistent_flash_unchanged": True}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
