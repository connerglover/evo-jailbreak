"""Compare the guest Archive chain probe with a host-side record walk."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_archive_chain_probe import build as build_probe
from validate_archive_wrap import KEYS, run


SOURCES = (
    ("archived_modules", ROOT / ".build/archived-stage-cleanup-m8qwdhe_/working.flash"),
    ("retired_gcboot", ROOT / ".build/gc-fix14-q4ma8xm4/working.flash"),
    ("post_gc", ROOT / ".build/gc-fix-physical-gc-6hpmyzwi/working.flash"),
)
EXPECTED_SCREENS = {
    "archived_modules": "274e0e4c00c186e5d3e435c7c09e0a671c3dc198e0d20ab8c0c0d8cfecdfdda2",
    "retired_gcboot": "28310d623d0b42cf6b4069c44b0c4174ef3d0db173e0c2fba52608d2f88324bd",
    "post_gc": "f475348f856e76c0128370fbebbc7ef9aec759d8c9c250e11f1b44cde5825017",
}
EXPECTED_SPAN_SCREENS = {
    "erased": "d9a9b50306ce89182749916f2f70b927497ac8891d24c7befbe8173859a92809",
    "occupied": "a76738381372311faa2f94f23d39b40acab2800aad1525fd27fb21818b2cf062",
}


def host_chain(flash: bytes) -> tuple[int, int, int]:
    cursor = 0x00FFFFD4
    physical = active = 0
    for _ in range(64):
        header = flash[16 + cursor:16 + cursor + 44]
        if header[:4] == b"\xff" * 4:
            return physical, active, cursor
        if header[:4] != b"2TE#" or header[4] not in (0, 255):
            raise RuntimeError("host oracle found an invalid Archive header")
        length = struct.unpack_from("<I", header, 16)[0]
        if not 0 < length <= 0x980000:
            raise RuntimeError("host oracle found an invalid length")
        physical += 1
        active += header[4] == 255
        cursor -= ((length + 3) & ~3) + 44
        if cursor < 0x680000:
            raise RuntimeError("host oracle crossed Archive lower bound")
    raise RuntimeError("host oracle exceeded 64 headers")


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archive-chain-", dir=ROOT / ".build"))
    program = output / "ARCHCHN.py"
    build_probe(program)
    cases = {}
    for label, source in SOURCES:
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        before = flash.read_bytes()
        expected = host_chain(before)
        sent = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "ARCHCHN", str(sent))
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        digest = hashlib.sha256(screen.read_bytes()).hexdigest()
        if ("resets: 0 " not in report or
                digest != EXPECTED_SCREENS[label] or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: probe reset or changed flash")
        cases[label] = {"host_expected": f"ARCHCHAIN 42 0 {expected[0]} {expected[1]} {expected[2]}",
                        "screen_sha256": digest,
                        "screenshot": str(screen), "guest_resets": 0,
                        "flash_unchanged": True}
    span_program = output / "ARCHSPAN.py"
    build_probe(span_program, span=4140)
    source = SOURCES[1][1]
    span_cases = {}
    for label, occupied in (("erased", False), ("occupied", True)):
        flash = output / f"span-{label}.flash"
        shutil.copyfile(source, flash)
        if occupied:
            image = bytearray(flash.read_bytes())
            free = host_chain(image)[2]
            if image[16 + free - 2000] != 255:
                raise RuntimeError("occupied-byte control is not initially erased")
            image[16 + free - 2000] = 0
            flash.write_bytes(image)
        before = flash.read_bytes()
        physical, active, free = host_chain(before)
        status = 4 if occupied else 0
        actual_status = (0 if before[16 + free - 4140:16 + free + 44] ==
                         b"\xff" * (4140 + 44) else 4)
        if actual_status != status:
            raise RuntimeError("host span control has the wrong erased state")
        expected = f"ARCHCHAIN 42 {status} {physical} {active} {free}"
        sent = output / f"span-{label}.state"
        run(output / f"span-{label}-send.txt", str(sender), str(bundle),
            str(flash), str(span_program), "ARCHSPAN", str(sent))
        screen = output / f"span-{label}.png"
        report = run(output / f"span-{label}-run.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(flash),
                     "--load-state", str(sent), "--keys", KEYS,
                     "--max-cycles", "650000000", "--screenshot", str(screen))
        digest = hashlib.sha256(screen.read_bytes()).hexdigest()
        if ("resets: 0 " not in report or
                digest != EXPECTED_SPAN_SCREENS[label] or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label} span probe reset or changed flash")
        span_cases[label] = {"host_expected": expected,
                             "screen_sha256": digest,
                             "screenshot": str(screen), "guest_resets": 0,
                             "flash_unchanged": True}
    result = {"cases": cases, "span_cases": span_cases,
              "evidence_dir": str(output),
              "scope": "disposable emulator flash; no hardware"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
