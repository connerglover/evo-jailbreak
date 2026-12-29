"""Append distinct checkpoints, reboot, and inspect the guest file directory.

All writes use disposable emulator flash copies; never transfer these payloads
to physical hardware.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

import cbor2

from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST, build
from install_checkpoint import record
from validate_archive_chain import SOURCES, host_chain
from validate_archive_wrap import HOME_SHA256, run
from validate_checkpoint_append import guest_run
from validate_checkpoint_scan import validate as validate_recovery_selection


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="checkpoint-sequence-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCES[0][1], flash)
    checkpoints = (("EVCKPA", 7, 23), ("EVCKPB", 8, 24), ("EA", 9, 25))
    cases = {}
    for name, stage, sequence in checkpoints:
        program = output / f"{name}.py"
        build(program, name=name, manifest_sha256=FIXTURE_MANIFEST,
              next_stage=stage, sequence=sequence)
        before = flash.read_bytes()
        free = host_chain(before)[2]
        data, header = record(name, FIXTURE_MANIFEST, stage, sequence)
        if (before[16 + free - len(data):16 + free + 44] !=
                b"\xff" * (len(data) + 44)):
            raise RuntimeError(f"{name}: target was not erased")
        first = guest_run(output, f"{name}-first", bundle, cli, sender,
                          flash, program)
        after = flash.read_bytes()
        if (after[16 + free - len(data):16 + free] != data or
                after[16 + free:16 + free + 44] != header or
                after[16 + 0x380000:16 + free - len(data)] !=
                before[16 + 0x380000:16 + free - len(data)] or
                after[16 + free + 44:16 + 0x1000000] !=
                before[16 + free + 44:16 + 0x1000000]):
            raise RuntimeError(f"{name}: append changed wrong flash bytes")
        retry = guest_run(output, f"{name}-retry", bundle, cli, sender,
                          flash, program)
        if (flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                after[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{name}: retry changed signed images or Archive")
        cases[name] = {"data_bytes": len(data), "header_address": free,
                       "first": first, "retry": retry}
    before_cold = flash.read_bytes()
    cold_state = output / "cold.state"
    screen = output / "cold.png"
    report = run(output / "cold.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--max-cycles", "700000000",
                 "--save-state", str(cold_state), "--screenshot", str(screen))
    if ("resets: 0 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256 or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            before_cold[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("checkpoint sequence did not cold boot cleanly")
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(cold_state),
        "--usb-get", "hh01/inf/res?name=directory", "--usb-out", str(directory))
    entries = cbor2.loads(directory.read_bytes())["data"]
    visible = {entry.get("dispName") for entry in entries}
    expected = {name.encode("ascii") for name, _, _ in checkpoints}
    if not expected <= visible:
        raise RuntimeError("guest directory omitted an appended checkpoint")
    recovery = validate_recovery_selection(flash.read_bytes())
    result = {"cases": cases, "cold_boot_home": True,
              "guest_directory_has_all_three": True,
              "recovery_selection": recovery,
              "archive_and_signed_images_unchanged_on_cold_boot": True,
              "scope": "disposable emulator flash; no hardware",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
