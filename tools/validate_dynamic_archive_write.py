"""Check a layout-relative marker write and retry on disposable emulator flash.

This writes four bytes to emulator flash. Never run the generated program on
physical hardware.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_dynamic_archive_write_probe import build as build_probe
from validate_archive_chain import SOURCES, host_chain
from validate_archive_wrap import KEYS, run


MARKER = b"EVDY"
EXPECTED_SCREENS = {
    "archived_modules-first": "2785438b046f0f4ba221f5763b11e59397ecdd8d1ed034a4f1769453f510acfd",
    "archived_modules-retry": "6723730bf9ddfbeaca10c3bce98e8d63aab244fe3446d64b0381bbd2fa1b1e4b",
    "retired_gcboot-first": "bfa57529785c854f1c7e93632d111f63ec6f9fff28233299c10a9bee8c7ef08e",
    "retired_gcboot-retry": "796c82d4c3570f42de547ec1247f7b55016031db6480ca9606bbcd33e0488d50",
    "post_gc-first": "4aa2f782ee84aa791c62cc8b8f2123cd4d277d3ddb35fe3ade7b76c8eccd9a06",
    "post_gc-retry": "4dd09ca51729e2d4aa73defe9a2840acf5e06bfff1092ede1eb64d297cb72a9a",
    "occupied": "f1a675125d8048897545c57dc2ffdc61db77efe6e73915d5f4370458b7605220",
    "deep-occupied": "f1a675125d8048897545c57dc2ffdc61db77efe6e73915d5f4370458b7605220",
    "corrupt-retry": "f1a675125d8048897545c57dc2ffdc61db77efe6e73915d5f4370458b7605220",
}


def guest_run(output: Path, label: str, bundle: Path, cli: Path,
              sender: Path, flash: Path, program: Path) -> dict:
    sent = output / f"{label}.state"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(program), "DYNWRIT", str(sent))
    screen = output / f"{label}.png"
    report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    digest = hashlib.sha256(screen.read_bytes()).hexdigest()
    if "resets: 0 " not in report or digest != EXPECTED_SCREENS[label]:
        raise RuntimeError(f"{label}: unexpected marker status or guest reset")
    return {"screen_sha256": digest,
            "screenshot": str(screen), "guest_resets": 0}


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dynamic-archive-write-", dir=ROOT / ".build"))
    program = output / "DYNWRIT.py"
    build_probe(program)
    cases = {}
    for name, source in SOURCES:
        flash = output / f"{name}.flash"
        shutil.copyfile(source, flash)
        original = flash.read_bytes()
        free = host_chain(original)[2]
        address = free - 128
        if original[16 + address:16 + address + 4] != b"\xff" * 4:
            raise RuntimeError(f"{name}: target was not erased")
        first = guest_run(output, f"{name}-first", bundle, cli, sender,
                          flash, program)
        written = flash.read_bytes()
        changed = [at for at in range(0x680000, 0x1000000)
                   if original[16 + at] != written[16 + at]]
        if (changed != list(range(address, address + 4)) or
                written[16 + address:16 + address + 4] != MARKER or
                written[16 + 0x380000:16 + 0x680000] !=
                original[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"{name}: dynamic write changed unexpected flash")
        retry = guest_run(output, f"{name}-retry", bundle, cli, sender,
                          flash, program)
        if (flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                written[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{name}: retry changed Archive or signed images")
        cases[name] = {"free_header": free, "marker_address": address,
                       "first": first, "retry": retry,
                       "only_four_target_bytes_changed": True,
                       "retry_archive_and_signed_images_unchanged": True}
    occupied_cases = {}
    for label, offset, completed_marker in (("occupied", 128, False),
                                             ("deep-occupied", 2000, False),
                                             ("corrupt-retry", 2000, True)):
        occupied_flash = output / f"{label}.flash"
        shutil.copyfile(SOURCES[0][1], occupied_flash)
        image = bytearray(occupied_flash.read_bytes())
        free = host_chain(image)[2]
        address = free - offset
        if completed_marker:
            marker_address = free - 128
            if image[16 + marker_address:16 + marker_address + 4] != b"\xff" * 4:
                raise RuntimeError("retry marker target is not erased")
            image[16 + marker_address:16 + marker_address + 4] = MARKER
        if image[16 + address] != 255:
            raise RuntimeError(f"{label}: synthetic target is not erased")
        image[16 + address] = 0
        occupied_flash.write_bytes(image)
        before = occupied_flash.read_bytes()
        occupied = guest_run(output, label, bundle, cli, sender,
                             occupied_flash, program)
        if (occupied_flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                before[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: control changed Archive or signed images")
        occupied_cases[label] = {"occupied_address": address, **occupied,
                                 "archive_and_signed_images_unchanged": True}
    result = {"cases": cases, "occupied_cases": occupied_cases,
              "scope": "emulator-only dynamic marker writer; no hardware",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
