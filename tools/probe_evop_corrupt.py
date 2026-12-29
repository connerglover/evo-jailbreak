"""Guest-transfer a corrupt newer EVOP carrier and open the older valid one."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import parse_transfer_source
from probe_current_icon_gc import records
from validate_archive_wrap import HOME_SHA256, run


VALID_SCREEN = "108d3ece222454367f681ff7cb8371eb5dffa014bba2e1029e78f55754ca13b6"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-corrupt-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash.resolve(), flash)
    original = flash.read_bytes()
    valid = ROOT / "sdk/examples/color_toggle.c"
    from build_evo_program import build
    carrier = output / "GOODPROG.py"
    build(valid, output / "GOODPROG.evop", carrier)
    lines = carrier.read_text(encoding="ascii").splitlines()
    final = lines[-1]
    lines[-1] = final[:-1] + ("0" if final[-1] != "0" else "1")
    corrupt = output / "BADNEW.py"
    corrupt.write_text("\n".join(lines) + "\n", encoding="ascii")
    try:
        parse_transfer_source(corrupt.read_text(encoding="ascii"))
    except ValueError:
        pass
    else:
        raise RuntimeError("the newer carrier did not fail its checksum")
    for label, source in (("GOODPROG", carrier), ("BADNEW", corrupt)):
        run(output / f"send-{label}.txt", str(sender), str(bundle), str(flash),
            str(source), label, str(output / f"sent-{label}.state"), "--archive")
    after_send = flash.read_bytes()
    live = records(after_send)
    if (live["GOODPROG"]["status"] != 255 or live["BADNEW"]["status"] != 255 or
            after_send[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest transfer changed signed images or lost a carrier")
    home = output / "home.state"
    boot = run(output / "home.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--max-cycles", "700000000",
               "--save-state", str(home), "--screenshot", str(output / "home.png"))
    if ("resets: 0 " not in boot or
            hashlib.sha256((output / "home.png").read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("fixture did not cold boot")
    opened = run(output / "opened.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(home),
                 "--keys", "down down down down enter wait=300",
                 "--max-cycles", "400000000",
                 "--screenshot", str(output / "opened.png"))
    screen = hashlib.sha256((output / "opened.png").read_bytes()).hexdigest()
    if "resets: 0 " not in opened or screen != VALID_SCREEN:
        raise RuntimeError("corrupt newer carrier blocked the older valid program")
    summary = {"newer_corrupt_carrier_skipped": True,
               "older_valid_screen_sha256": screen,
               "signed_images_preserved": True,
               "scope": "guest-transferred programs on disposable emulator flash",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
