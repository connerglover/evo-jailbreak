"""Exercise GCSDK read-only preflight, stage, and postflight probes in emulator."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_current_icon_gc import SOURCE, records
from validate_archive_wrap import KEYS, run


SCREEN_HASHES = {
    "span": "12d0365c4c0c2a3ad96e15a2db089ec26e00d2ff21d30f66d75dff13c3ae0161",
    "headers": "f5fbafbce8abaa675d4cce39224393036c237da542adf7261297aacfc4d3e8ac",
    "stage-erased": "8ad426390084cb03090ab40bd3ce8fd6dc8fc6e8129bd9fb39c7040faa8e882f",
    "stage-installed": "0270f986c8b5d14a3e64284a7e23689c61acbbb2ae328f8706c1496af6992dad",
    "post": "23f58e25c7347fbe33260ba52b435eca3784ad395cabe7b609e76e558c5db939",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    installed = args.installed_flash.resolve()
    archive = records(installed.read_bytes())
    if archive["GCBOOT"]["status"] != 255 or archive["GCBOOT"]["length"] != 4096:
        parser.error("expected the guest-installed runner fixture")
    manifest = json.loads((ROOT / "deliver/GcSdk16/manifest.json").read_text())
    cases = (
        ("span", "ARCHGC", SOURCE, manifest["preflight"]["archive_span_program"],
         manifest["preflight"]["archive_span_sha256"]),
        ("headers", "GCPREF", SOURCE, manifest["preflight"]["header_program"],
         manifest["preflight"]["header_sha256"]),
        ("stage-erased", "GCSTATT", SOURCE, manifest["stage_status"]["program"],
         manifest["stage_status"]["program_sha256"]),
        ("stage-installed", "GCSTATT", installed, manifest["stage_status"]["program"],
         manifest["stage_status"]["program_sha256"]),
        ("post", "GCPOST", installed, manifest["postflight"]["program"],
         manifest["postflight"]["program_sha256"]),
    )
    output = Path(tempfile.mkdtemp(prefix="gc-sdk-probes-", dir=ROOT / ".build"))
    results = {}
    for label, name, source, program_name, expected_hash in cases:
        program = ROOT / program_name
        if hashlib.sha256(program.read_bytes()).hexdigest() != expected_hash:
            raise RuntimeError(f"{label}: packaged probe hash changed")
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        before = flash.read_bytes()
        state = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), name, str(state))
        screen = output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        screen_hash = hashlib.sha256(screen.read_bytes()).hexdigest()
        if ("resets: 0 " not in report or
                screen_hash != SCREEN_HASHES[label] or
                flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
                before[16 + 0x680000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: wrong screen, guest reset, or Archive mutation")
        results[label] = {"screenshot_sha256": screen_hash,
                          "archive_unchanged": True}
    summary = {"cases": results, "scope": "synthetic emulator flash only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
