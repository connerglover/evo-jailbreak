"""Replace DYSTG0 through guest delete and Archive transfer in the emulator."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries, python_source
from archive_stage_payload import decode_record
from audit_launcher_registry import ROOT, audit
from build_retire_stage_module import build as build_retire
from validate_archive_wrap import KEYS, run

SOURCE = ROOT / ".build/two-stage-gc-restart-ezbusdwh/compacted.flash"
WANTED = ROOT / ".build/all-stage-after_gc-tfflmqek/working.flash"


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="guest-stage-replacement-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    original = SOURCE.read_bytes()
    flash.write_bytes(original)
    wanted_flash = WANTED.read_bytes()
    wanted = next(e for e in entries(wanted_flash)
                  if e.name == "DYSTG0" and e.status == 255)
    wanted_code = decode_record(wanted_flash, wanted)
    raw_source = python_source(wanted_flash, wanted)
    if raw_source.count(b"\r\n") != 2 or raw_source.replace(b"\r\n", b"\n").count(b"\n") != 2:
        raise RuntimeError("unexpected staged module line endings")
    program = output / "DYSTG0.py"
    program.write_bytes(raw_source)
    old = next(e for e in entries(original) if e.name == "DYSTG0" and e.status == 255)

    retire_program = output / "RETSTG.py"
    retire_info = build_retire(original, retire_program)
    run(output / "retire-send.txt", str(sender), str(bundle), str(flash),
        str(retire_program), "RETSTG", str(output / "retire-sent.state"))
    retire_report = run(output / "retire-run.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(flash), "--load-state",
                        str(output / "retire-sent.state"), "--keys", KEYS,
                        "--max-cycles", "850000000",
                        "--screenshot", str(output / "retire.png"))
    if "resets: 0 " not in retire_report:
        raise RuntimeError("native module retirement reset the emulator")
    deleted = flash.read_bytes()
    old_after = next(e for e in entries(deleted) if e.name == "DYSTG0")
    if (old_after.status != 0 or
            deleted[16 + old.header + 4] != 0 or
            deleted[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest did not retire only the expected staged module")

    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "DYSTG0", str(output / "sent.state"), "--archive")
    after = flash.read_bytes()
    stage0 = [e for e in entries(after) if e.name == "DYSTG0"]
    active = [e for e in stage0 if e.status == 255]
    if (len(stage0) != 2 or len(active) != 1 or old.header == active[0].header or
            active[0].length != wanted.length or
            decode_record(after, active[0]) != wanted_code or
            python_source(after, active[0]) != raw_source or
            after[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest transfer did not reproduce the strict staged module")
    result = {"output": str(output), "retired_header": f"0x{old.header:08x}",
              "new_header": f"0x{active[0].header:08x}",
              "new_record_length": active[0].length,
              "new_payload_sha256": hashlib.sha256(wanted_code).hexdigest(),
              "retire_program_sha256": retire_info["program_sha256"],
              "guest_replacement_byte_exact": True,
              "signed_images_unchanged": True,
              "scope": "disposable emulator guest operations only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
