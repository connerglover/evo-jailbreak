"""Validate a guarded deferred Reset RAM request on disposable GCFIXC flash."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

import cbor2

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_resident_reset_request import build
from validate_archive_wrap import KEYS, run


DEFAULT_FLASH = ROOT / ".build/resident-gc-final-gc-h93hjir2/working.flash"
PROTECTED = slice(16 + 0x380000, 16 + 0x1000000)
EXPECTED_SCREEN = {
    "bad-hook": "6be6665b653a737b84bf357bd83d2e4d39d7a257b0e388e0034e9456cc5457a4",
    "bad-checkpoint": "8f20583bd89488ed820a48408ca4ebc9b72f137a9e55751de37d6f4b2cf505c2",
    "run": "bb283e691c89714d4daf16a01ebadd25ddbdd8e7eb6f3bbf847ffbe1d6a4db30",
}


def run_case(output: Path, label: str, flash: Path, state: Path,
             expected_resets: int) -> str:
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(ROOT.parent /
                 "ti84evo-emu/target/release/evo-cli.exe"), "run",
                 str(ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "900000000",
                 "--save-state", str(output / f"{label}.state"),
                 "--screenshot", str(screen))
    if f"resets: {expected_resets} " not in report:
        raise RuntimeError(f"{label}: unexpected reset count")
    screen_sha = hashlib.sha256(screen.read_bytes()).hexdigest()
    if screen_sha != EXPECTED_SCREEN[label]:
        raise RuntimeError(f"{label}: result screen changed")
    return screen_sha


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path, default=DEFAULT_FLASH)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-reset-request-",
                                    dir=ROOT / ".build"))
    program = output / "GCRESET.py"
    built = build(program, args.installed_flash)
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash, flash)
    before = flash.read_bytes()
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "GCRESET", str(sent))
    if flash.read_bytes()[PROTECTED] != before[PROTECTED]:
        raise RuntimeError("RAM transfer changed protected flash")

    controls = {}
    chain = {entry.name: entry for entry in entries(before)
             if entry.name in ("GCFIXC", "EVCKPA") and entry.status == 255}
    for label, name in (("bad-hook", "GCFIXC"),
                        ("bad-checkpoint", "EVCKPA")):
        damaged = bytearray(before)
        entry = chain[name]
        damaged[16 + entry.data + entry.length - 1] ^= 1
        trial = output / f"{label}.flash"
        trial.write_bytes(damaged)
        trial_state = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(trial), str(program), "GCRESET", str(trial_state))
        if trial.read_bytes()[PROTECTED] != damaged[PROTECTED]:
            raise RuntimeError(f"{label}: RAM transfer changed protected flash")
        screen_sha = run_case(output, label, trial, trial_state, 0)
        if trial.read_bytes()[PROTECTED] != damaged[PROTECTED]:
            raise RuntimeError(f"{label}: guard wrote flash")
        controls[label] = {"screen_sha256": screen_sha,
                           "protected_flash_unchanged": True}

    success_sha = run_case(output, "run", flash, sent, 1)
    after = flash.read_bytes()
    if after[PROTECTED] != before[PROTECTED]:
        raise RuntimeError("deferred reset changed protected flash")
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(output / "run.state"),
        "--usb-get", "hh01/inf/res?name=directory", "--usb-out", str(directory))
    names = [entry.get("dispName") for entry in cbor2.loads(directory.read_bytes())["data"]]
    if b"GCRESET" in names:
        raise RuntimeError("RAM reset did not remove the reset request program")

    # The existing recovery validator checks Home, both Apps, the Apps list,
    # checkpoint tag, and exact Archive/signed-image preservation.
    (output / "summary.json").write_text(json.dumps({
        "control": False, "exploratory": True,
        "python_program_present_after_run": False,
        "archive_unchanged": True, "signed_images_unchanged": True,
        "emulator_report": (output / "run.txt").read_text().splitlines()[:5],
    }, indent=2) + "\n", encoding="utf-8")
    recovered = run(output / "recovery.txt", "python",
                    str(ROOT / "tools/validate_deferred_checkpoint_recovery.py"),
                    str(output))
    recovery = json.loads(recovered)
    summary = {"program_sha256": built["program_sha256"],
               "success_screen_sha256": success_sha,
               "system_resets_during_request": 1,
               "negative_controls": controls,
               "recovery": recovery,
               "scope": "disposable emulator; never transferred to hardware",
               "evidence_dir": str(output)}
    (output / "result.json").write_text(json.dumps(summary, indent=2) + "\n",
                                        encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
