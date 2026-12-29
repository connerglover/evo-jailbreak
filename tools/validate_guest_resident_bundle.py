"""Guest-transfer a checkpoint and grouped modules after the resident upgrade."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries, python_source
from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from install_checkpoint import record as checkpoint_record, source as checkpoint_source
from probe_launcher_capacity import read_ram
from probe_two_stage_restart import RUNNER_RAM
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path)
    parser.add_argument("stage_bundle", type=Path)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="guest-resident-bundle-",
                                   dir=ROOT / ".build"))
    original = args.installed_flash.read_bytes()
    manifest = json.loads((args.stage_bundle / "manifest.json").read_text(encoding="utf-8"))
    old_name = manifest.get("old_name", "GCFIXB")
    installed = [e for e in entries(original)
                 if e.name == old_name and e.status == 255 and e.length == 12288]
    if len(installed) != 1 or any(e.name == "EVCKPA" and e.status == 255
                                  for e in entries(original)):
        raise RuntimeError(f"source is not the checkpoint-free resident {old_name}")
    runner = (args.stage_bundle.parent / "native-grouped-runner/payload.bin").read_bytes()
    if original[16 + installed[0].data + 8192:
                16 + installed[0].data + 8192 + len(runner)] != runner:
        raise RuntimeError("installed runner differs from grouped bundle")
    data = (args.stage_bundle / "GCFIXC.data.bin").read_bytes()
    header = (args.stage_bundle / "GCFIXC.header.bin").read_bytes()
    flash = output / "working.flash"
    flash.write_bytes(original)
    transferred = []
    for module in manifest["modules"]:
        name, program = module["name"], Path(module["file"])
        if hashlib.sha256(program.read_bytes()).hexdigest() != module["program_sha256"]:
            raise RuntimeError(f"{name} program hash differs")
        before = flash.read_bytes()
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            str(program), name, str(output / f"send-{name}.state"), "--archive")
        after = flash.read_bytes()
        found = [e for e in entries(after) if e.name == name and e.status == 255]
        if (len(found) != 1 or found[0].length != module["record_length"] or
                python_source(after, found[0]) != program.read_bytes() or
                after[16 + 0x380000:16 + 0x680000] !=
                before[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"{name} guest transfer differs")
        transferred.append(name)
    checkpoint = checkpoint_source(FIXTURE_MANIFEST, 7, 23)
    checkpoint_data, checkpoint_header = checkpoint_record(
        "EVCKPA", FIXTURE_MANIFEST, 7, 23)
    checkpoint_file = output / "EVCKPA.py"
    checkpoint_file.write_bytes(checkpoint.replace(b"\n", b"\r\n"))
    free_before = host_chain(flash.read_bytes())[2]
    target = free_before - len(checkpoint_data) - 44 - len(data)
    if flash.read_bytes()[16 + target:16 + free_before] != \
            b"\xff" * (free_before - target):
        raise RuntimeError("checkpoint and GCFIXC target span is occupied")
    run(output / "send-EVCKPA.txt", str(sender), str(bundle), str(flash),
        str(checkpoint_file), "EVCKPA", str(output / "send-EVCKPA.state"),
        "--archive")
    after_checkpoint = flash.read_bytes()
    found = [e for e in entries(after_checkpoint)
             if e.name == "EVCKPA" and e.status == 255]
    if (len(found) != 1 or found[0].length != len(checkpoint_data) or
            python_source(after_checkpoint, found[0]) !=
            checkpoint.replace(b"\n", b"\r\n") or
            after_checkpoint[16 + found[0].data:16 + found[0].header] !=
            checkpoint_data or
            after_checkpoint[16 + found[0].header:16 + found[0].header + 44] !=
            checkpoint_header):
        raise RuntimeError("guest checkpoint differs from encoded record")
    state = output / "cold.state"
    screen = output / "cold.png"
    report = run(output / "cold.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "3000000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    final = flash.read_bytes()
    new = [e for e in entries(final) if e.name == "GCFIXC" and e.status == 255]
    old = [e for e in entries(final) if e.name == old_name]
    original_b = [e for e in entries(final)
                  if e.name == "GCFIXB" and e.length == 4096]
    source_b = [e for e in entries(original)
                if e.name == "GCFIXB" and e.length == 4096]
    ram = read_ram(cli, bundle, flash, state,
                   {"marker": (0x2014065c, 4), "checkpoint": (0x20140658, 4),
                    "runner_start": (RUNNER_RAM, 256),
                    "runner_end": (RUNNER_RAM + len(runner) - 256, 256)})
    if ("resets: 0 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256 or
            final[16 + target:16 + target + len(data)] != data or
            final[16 + target + len(data):16 + target + len(data) + 44] != header or
            len(new) != 1 or len(old) != (2 if old_name == "GCFIXB" else 1) or
            [e.status for e in old].count(255) != 0 or
            (old_name == "GCFIXD" and
             (len(original_b) != len(source_b) or
              any(e.status != 0 for e in original_b))) or
            int.from_bytes(ram["marker"], "little") != 0x55 or
            int.from_bytes(ram["checkpoint"], "little") != 0x02002e0f or
            ram["runner_start"] != runner[:256] or
            ram["runner_end"] != runner[-256:] or
            final[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest-installed resident bundle failed to commit")
    result = {"output": str(output), "guest_transferred": transferred + ["EVCKPA"],
              "active_GCFIXC": True, "retired_old_records": len(old),
              "old_name": old_name,
              "home_ok": True, "resets": 0, "signed_images_unchanged": True,
              "scope": "disposable emulator only; no host runner patch"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
