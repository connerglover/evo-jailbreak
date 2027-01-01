"""Probe import and source-read behavior of two host-seeded Archive modules.

Disposable OS 7.1 emulator control only. It does not write calculator flash.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import sha
from validate_combined_journal_two_stage_resume_guest import PERSISTENT, SIGNED

EXPECTED_BASE_SCREEN = "331ec28e51f94a847d754683a38f97b8a15ae4c6a55df0efd06845a8e1d97574"
EXPECTED_MUTATED_SCREEN = "696b3f1575e58ce108b7a5cfecca1f7e71c8bdefc3cbb81e4aa667fb880f61ad"


def aligned_source(text: str, name: str) -> tuple[bytes, bytes]:
    for padding in range(4):
        source = (text + "#" * padding + "\n").encode("ascii")
        try:
            return encode(name, source)
        except RuntimeError:
            pass
    raise RuntimeError("module source did not align")


def main() -> dict:
    base = SOURCE.read_bytes()
    if sha(base) != SOURCE_SHA256:
        raise RuntimeError("stock source differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archive-import-open-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    program = output / "JCTRL.py"
    program.write_text("import COMBA\nimport COMBB\n" +
                       "try:\n f=open('COMBA.py')\n print('OPEN',len(f.read()))\n f.close()\n" +
                       "except Exception as e:\n print('OPENERR',type(e).__name__)\n",
                       encoding="ascii")
    screens = {}
    for label, first_text in (("base", "print('IMPORTA')\n"),
                              ("mutated", "print('ALTERED')\n")):
        seeded = bytearray(base)
        free = entries(base)[-1].data - 44
        for name, text in (("COMBA", first_text),
                           ("COMBB", "print('IMPORTB')\n")):
            data, header = aligned_source(text, name)
            address = free - len(data)
            if seeded[16 + address:16 + free + 44] != b"\xff" * (len(data) + 44):
                raise RuntimeError("host seed target is occupied")
            seeded[16 + address:16 + free] = data
            seeded[16 + free:16 + free + 44] = header
            free = address - 44
        flash = output / f"{label}.flash"
        flash.write_bytes(seeded)
        state = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "JCTRL", str(state))
        if flash.read_bytes()[PERSISTENT] != seeded[PERSISTENT]:
            raise RuntimeError("send changed persistent flash")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", KEYS, "--max-cycles", "900000000",
                     "--screenshot", str(screen))
        after = flash.read_bytes()
        screen_sha = hashlib.sha256(screen.read_bytes()).hexdigest()
        expected_sha = (EXPECTED_BASE_SCREEN if label == "base" else
                        EXPECTED_MUTATED_SCREEN)
        if ("resets: 0 " not in report or after[PERSISTENT] != seeded[PERSISTENT] or
                after[SIGNED] != base[SIGNED] or screen_sha != expected_sha):
            raise RuntimeError(f"{label}: import control reset, wrote flash, or screen differs")
        screens[label] = screen_sha
    result = {"scope": "host-seeded import/open experiment; emulator only",
              "output": str(output), "guest_resets": 0,
              "persistent_unchanged": True,
              "screens": screens}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
