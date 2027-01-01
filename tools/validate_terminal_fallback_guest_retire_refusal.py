"""Guest refusal control for a damaged distinct E before old C retirement."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import KEYS as PYTHON_KEYS, run
from validate_terminal_fallback_guest_retire import (INPUT, INPUT_SHA256,
                                                      PERSISTENT, SIGNED)


PROGRAM = ROOT / ".build/terminal-fallback-guest-retire-ifgjwrpc/retire-C-after-E.py"
PROGRAM_SHA256 = "f323c6892f86951b97d629d3b27ee4f7e02e369af39f5afe9f175ec5bff20d94"
REFUSAL_SCREEN_SHA256 = "5e0e9f8e0a14137c7775bd32534db0632284038df16b6cd4e668e7687d89ad24"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> dict:
    source = INPUT.read_bytes()
    program = PROGRAM.read_bytes()
    if sha(source) != INPUT_SHA256 or sha(program) != PROGRAM_SHA256:
        raise RuntimeError("pinned guest-installed E or retirement program differs")
    old = [r for r in entries(source) if r.name == "GCFIXC" and r.status == 255]
    new = [r for r in entries(source) if r.name == "GCFIXE" and r.status == 255]
    if len(old) != 1 or len(new) != 1:
        raise RuntimeError("source has no unique active C/E pair")
    # This byte is erased padding in the new E data, outside executable slots.
    address = new[0].data + 7168
    before = bytearray(source)
    if before[16 + address] != 255:
        raise RuntimeError("negative-control E padding differs")
    before[16 + address] = 254
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="terminal-fallback-retire-refusal-", dir=ROOT / ".build"))
    flash = output / "damaged-e.flash"
    flash.write_bytes(before)
    state = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(PROGRAM), "RETIRE", str(state))
    if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
        raise RuntimeError("negative-control transfer changed persistent flash")
    screen = output / "refused.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", PYTHON_KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    if ("resets: 0 " not in report or
            after[PERSISTENT] != before[PERSISTENT] or
            after[SIGNED] != source[SIGNED] or
            after[16 + old[0].header + 4] != 255 or
            sha(screen.read_bytes()) != REFUSAL_SCREEN_SHA256):
        raise RuntimeError("damaged E did not refuse old-C retirement")
    result = {"scope": "guest negative control on damaged E padding; emulator only",
              "program_sha256": PROGRAM_SHA256,
              "damage_address": address,
              "screen_sha256": sha(screen.read_bytes()),
              "old_c_status_stayed_active": True,
              "persistent_flash_unchanged": True,
              "guest_resets": 0,
              "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
