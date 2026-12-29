"""Emulator control for the read-only resident-upgrade hardware preflight."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_resident_hardware_preflight import build
from build_resident_upgrade import SOURCE
from archive_checkpoint_scan import entries
from validate_archive_wrap import KEYS, run

ERASED_SCREEN_SHA256 = "95f366b8be1bf0a42157f614d0c6de32157e9826ad1412440a1126277158e6ab"
OCCUPIED_SCREEN_SHA256 = "61a203c9617c24027e161d1ea38553e6a26a9724be6376a0b8f3c61e57470fee"


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-preflight-",
                                   dir=ROOT / ".build"))
    program = output / "GCRES.py"
    manifest = build(program)
    before = SOURCE.read_bytes()
    flash = output / "working.flash"
    flash.write_bytes(before)
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "GCRES", str(sent))
    screen = output / "screen.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    if ("resets: 0 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() != ERASED_SCREEN_SHA256 or
            after[16 + 0x380000:16 + 0x1000000] !=
            before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("preflight reset or changed signed images / Archive")
    result = {"output": str(output), "program_sha256": manifest["program_sha256"],
              "expected_lines": manifest["expected_fixture_lines"],
              "screenshot_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
              "guest_resets": 0, "signed_images_and_archive_unchanged": True,
              "scope": "disposable emulator fixture; both outputs visually checked"}
    occupied = bytearray(before)
    free = entries(before)[-1].data - 44
    occupied[16 + free - 12288 + 100] = 0
    occupied_flash = output / "occupied.flash"
    occupied_flash.write_bytes(occupied)
    occupied_sent = output / "occupied-sent.state"
    run(output / "occupied-send.txt", str(sender), str(bundle),
        str(occupied_flash), str(program), "GCRES", str(occupied_sent))
    occupied_screen = output / "occupied.png"
    occupied_report = run(output / "occupied-run.txt", str(cli), "run",
                          str(bundle), "--flash-file", str(occupied_flash),
                          "--load-state", str(occupied_sent), "--keys", KEYS,
                          "--max-cycles", "650000000", "--screenshot",
                          str(occupied_screen))
    if ("resets: 0 " not in occupied_report or
            hashlib.sha256(occupied_screen.read_bytes()).hexdigest() !=
            OCCUPIED_SCREEN_SHA256 or
            occupied_flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            occupied[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("occupied-space control reset or changed flash")
    result["occupied_screenshot_sha256"] = hashlib.sha256(
        occupied_screen.read_bytes()).hexdigest()
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
