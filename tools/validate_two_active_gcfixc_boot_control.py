"""Probe a host-seeded two-active-GCFIXC interruption on disposable OS 7.1 flash.

The source files are ignored products of a prior guest stage sequence. This
control changes only the new four-byte Archive magic on copies. It is not an
installer or evidence that a native two-write transaction is safe.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from validate_archive_wrap import run


SOURCE40 = ROOT / ".build/journal-full-guest-th09u68z/slot-40.flash"
SOURCE41 = ROOT / ".build/journal-full-guest-th09u68z/slot-41.flash"
SHA40 = "d7279962d581e9c78545764d640b5b2f651eafdfe65237661c1f59bdc4c1e1cb"
SHA41 = "017c243af8529808485140363a95c433d0dcca18877d4c9ac6c63c446571157d"
LOADING_SHA256 = "df6f2368832e994566e81e8ef427d8e03acce87b078b93559219fa39cc43b27a"
NEW_HEADER = 0x00FA9E14
OLD_HEADER = 0x00FABAF8
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def seeded(source: bytes, old_status: int) -> bytes:
    if (source[16 + NEW_HEADER:16 + NEW_HEADER + 4] != b"\xff" * 4 or
            source[16 + OLD_HEADER + 4] != old_status):
        raise RuntimeError("pinned old status or erased new magic differs")
    image = bytearray(source)
    image[16 + NEW_HEADER:16 + NEW_HEADER + 4] = b"2TE#"
    changed = {at for at, (before, after) in enumerate(zip(source, image))
               if before != after}
    if changed != set(range(16 + NEW_HEADER, 16 + NEW_HEADER + 4)):
        raise RuntimeError("synthetic fixture changed more than new magic")
    active = [item for item in entries(image)
              if item.name == "GCFIXC" and item.status == 255]
    if len(active) != (2 if old_status == 255 else 1):
        raise RuntimeError("Archive parser did not see expected active-name count")
    return bytes(image)


def cold(output: Path, label: str, source: bytes, cli: Path, bundle: Path) -> tuple[int, Path, Path]:
    flash, state, screen = (output / f"{label}.flash", output / f"{label}.state",
                            output / f"{label}.png")
    flash.write_bytes(source)
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "700000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    match = re.search(r"resets: (\d+) ", report)
    if not match or flash.read_bytes()[PERSISTENT] != source[PERSISTENT] or \
            flash.read_bytes()[SIGNED] != source[SIGNED]:
        raise RuntimeError(f"{label}: reset report missing or protected flash changed")
    return int(match.group(1)), flash, state


def main() -> dict:
    if not SOURCE40.is_file() or not SOURCE41.is_file():
        raise RuntimeError("saved ignored guest slot-40/41 flash fixtures are required")
    before40, before41 = SOURCE40.read_bytes(), SOURCE41.read_bytes()
    if sha(before40) != SHA40 or sha(before41) != SHA41:
        raise RuntimeError("saved guest-produced slot-40/41 fixtures differ")
    # Stage 41 should change the old one-byte status and the EVJRNL1 slot.
    if before40[16 + OLD_HEADER + 4] != 255 or before41[16 + OLD_HEADER + 4] != 0:
        raise RuntimeError("old GCFIXC retirement boundary differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    if not cli.is_file():
        raise RuntimeError("OS 7.1 emulator CLI is unavailable")
    output = Path(tempfile.mkdtemp(prefix="two-active-gcfixc-", dir=ROOT / ".build"))
    double = seeded(before40, 255)
    double_resets, double_flash, _ = cold(output, "two-active", double, cli, bundle)
    double_screen = output / "two-active.png"
    if double_resets != 2 or sha(double_screen.read_bytes()) != LOADING_SHA256:
        raise RuntimeError("two-active interruption reset count or loading screen differs")
    one = seeded(before41, 0)
    one_resets, one_flash, one_state = cold(output, "one-active", one, cli, bundle)
    ram = read_ram(cli, bundle, one_flash, one_state,
                   {"source": (0x200A74F0, 2), "grid": (0x200E6508, 2)})
    if (one_resets != 0 or ram["source"] != b"\x12\0" or
            ram["grid"] != b"\x12\0"):
        raise RuntimeError("one-active final control did not reach 18-tile Home")
    result = {
        "scope": "host-seeded, disposable EVJRNL1 interruption control only",
        "two_active": {"archive_active_GCFIXC": 2, "guest_resets": double_resets,
                       "home": False, "flash": str(double_flash)},
        "one_active": {"archive_active_GCFIXC": 1, "guest_resets": one_resets,
                       "home_tiles": 18, "flash": str(one_flash)},
        "signed_images": "byte-identical in both controls",
    }
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
