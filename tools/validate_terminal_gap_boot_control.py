"""Cold-boot and Reset RAM control for the saved no-GCFIXC guest boundary.

This is deliberately a negative control, not a recovery installer. It copies a
guest-produced EVJRNL1 stage-41 flash, executes OS 7.1 in the emulator, and
checks that the active older GCFIXD does not complete the new GCFIXC header.
No physical device or sibling emulator source is accessed or changed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import HOME_SHA256, run


SOURCE = ROOT / ".build/journal-full-guest-th09u68z/slot-41.flash"
SOURCE_SHA256 = "017c243af8529808485140363a95c433d0dcca18877d4c9ac6c63c446571157d"
NEW_HEADER = 0x00FA9E14
D_DATA_SHA256 = "752b7af2d02d7df4ba60b04070634c92f6da36ec543b14cc8cff65e143e8e3ec"
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_gap(image: bytes, baseline: bytes) -> None:
    records = entries(image)
    old = [item for item in records if item.name == "GCFIXC"]
    older = [item for item in records if item.name == "GCFIXD" and item.status == 255]
    journal = [item for item in records if item.name == "EVJOUR" and item.status == 255]
    if (len(old) != 1 or old[0].status != 0 or len(older) != 1 or
            len(journal) != 1 or journal[0].length != 1064 or
            sha(image[16 + older[0].data:16 + older[0].header]) != D_DATA_SHA256 or
            image[16 + journal[0].data + 36:16 + journal[0].data + 44] != b"EVJRNL1\0" or
            image[16 + NEW_HEADER:16 + NEW_HEADER + 4] != b"\xff" * 4 or
            image[PERSISTENT] != baseline[PERSISTENT] or
            image[SIGNED] != baseline[SIGNED]):
        raise RuntimeError("guest gap changed, new header activated, or protected flash changed")


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned guest-produced stage-41 flash differs")
    check_gap(source, source)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    if not cli.is_file():
        raise RuntimeError("OS 7.1 emulator CLI is unavailable")
    output = Path(tempfile.mkdtemp(prefix="terminal-gap-boot-control-", dir=ROOT / ".build"))
    flash = output / "guest.flash"
    shutil.copyfile(SOURCE, flash)
    home, state = output / "cold-home.png", output / "cold-home.state"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--keys", "wait=300",
               "--max-cycles", "700000000", "--save-state", str(state),
               "--screenshot", str(home))
    if "resets: 0 " not in cold or sha(home.read_bytes()) != HOME_SHA256:
        raise RuntimeError("guest did not cold-boot to the expected 12-tile Home")
    check_gap(flash.read_bytes(), source)
    steps = (
        ("memory", "wait=2500 2nd toggle wait=500", 850000000, 0),
        ("reset-menu", "7 wait=500", 300000000, 0),
        ("confirm", "1 wait=500", 300000000, 0),
        ("cleared", "2 wait=1000", 600000000, 1),
        ("home", "enter wait=300", 300000000, 1),
    )
    prior = state
    for label, keys, cycles, resets in steps:
        next_state, screen = output / f"{label}.state", output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(prior),
                     "--keys", keys, "--max-cycles", str(cycles),
                     "--save-state", str(next_state), "--screenshot", str(screen))
        if f"resets: {resets} " not in report:
            raise RuntimeError(f"{label}: guest reset count differs")
        check_gap(flash.read_bytes(), source)
        prior = next_state
    if sha((output / "home.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("Reset RAM did not return to the expected 12-tile Home")
    result = {
        "scope": "EVJRNL1 guest terminal-gap negative control; not EVJRNL2 intent recovery",
        "source_sha256": SOURCE_SHA256,
        "cold_boot": "Home; 0 guest resets; no new GCFIXC",
        "reset_ram": "Home; 1 guest reset; no new GCFIXC",
        "protected_flash": "Archive and signed images byte-identical",
        "output": str(output),
    }
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
