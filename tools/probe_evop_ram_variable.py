"""Locate a stock RAM Python variable in saved emulator states, read-only."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from validate_archive_wrap import run


BASE = 0x20100000
SIZE = 0x80000
CHUNK = 0x800


def read_region(flash: Path, state: Path) -> bytes:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    spans = {str(at): (BASE + at * CHUNK, CHUNK)
             for at in range(SIZE // CHUNK)}
    parts = read_ram(cli, bundle, flash, state, spans)
    return b"".join(parts[str(at)] for at in range(SIZE // CHUNK))


def hits(data: bytes, pattern: bytes) -> list[dict]:
    result = []
    cursor = 0
    while len(result) < 16:
        at = data.find(pattern, cursor)
        if at < 0:
            break
        result.append({"address": f"0x{BASE + at:08x}",
                       "context": data[max(0, at - 16):at + len(pattern) + 32].hex()})
        cursor = at + 1
    return result


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-ram-var-probe-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(flash))
    module = output / "EVMOD.py"
    module.write_text("VALUE = 42\n", encoding="ascii")
    run(output / "module-transfer.txt", str(sender), str(bundle), str(flash),
        str(module), "EVMOD", str(output / "module.state"), "--archive")
    module_flash = output / "module.flash"
    shutil.copyfile(flash, module_flash)
    launcher = output / "LOADMOD.py"
    launcher.write_text("import EVMOD\nprint('IMPORT', EVMOD.VALUE)\n", encoding="ascii")
    run(output / "launcher-transfer.txt", str(sender), str(bundle), str(flash),
        str(launcher), "LOADMOD", str(output / "launcher.state"))
    launcher_flash = output / "launcher.flash"
    shutil.copyfile(flash, launcher_flash)
    before = read_region(module_flash, output / "module.state")
    after = read_region(launcher_flash, output / "launcher.state")
    token_name = b"".join(struct.pack("<H", 0xe800 + ord(char) - ord("A"))
                          for char in "LOADMOD")
    patterns = {"ascii_name": b"LOADMOD", "token_name": token_name,
                "source": b"import EVMOD", "source_tail": b"EVMOD.VALUE"}
    result = {name: {"before": hits(before, pattern),
                     "after": hits(after, pattern)}
              for name, pattern in patterns.items()}
    result["scope"] = "disposable stock emulator RAM states; no calculator write"
    result["evidence_dir"] = str(output)
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
