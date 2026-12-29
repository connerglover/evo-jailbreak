"""Install all 24 GCFIXC data blocks from archived modules in one emulator run.

This is only the data phase. The old hook remains active and no new header is
committed. The generated modules and launcher must never be used on hardware.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_dynamic_gc_stage import build as build_stage
from build_gc_boot_record import build as build_record
from probe_dynamic_gc_bootstrap import CONTROL, launcher_source
from validate_archive_chain import host_chain
from validate_archive_wrap import KEYS, run


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-full-data-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(ROOT / ".build/checkpoint-gcfixb-cbohux91/working.flash", flash)
    raw, _, _ = build_record(output / "record", runner=True, restore_15=True,
                             checkpoint_manifest=FIXTURE_MANIFEST)
    data = bytearray(raw)
    data[20:28] = b"GCFIXC\0\0"
    packages = []
    for block in range(24):
        name = f"DYSTG{block}"
        module = output / f"{name}.py"
        packages.append(build_stage(module, block, module_only=True,
                                    record_data=data))
        run(output / f"{name}-send.txt", str(sender), str(bundle), str(flash),
            str(module), name, str(output / f"{name}-sent.state"), "--archive")
    control = output / "DYCTRL.py"
    control.write_text(CONTROL, encoding="ascii")
    run(output / "control-send.txt", str(sender), str(bundle), str(flash),
        str(control), "DYCTRL", str(output / "control-sent.state"), "--archive")
    before = flash.read_bytes()
    chain = host_chain(before)
    if chain[0:2] != (42, 40):
        raise RuntimeError(f"25 modules did not extend Archive: {chain}")
    start = chain[2] - 6144
    if before[16 + start:16 + chain[2] + 44] != b"\xff" * (6144 + 44):
        raise RuntimeError("reserved data and header target is occupied")
    runner = output / "DYRUN.py"
    runner.write_text(launcher_source(), encoding="ascii")
    sent = output / "launcher-sent.state"
    run(output / "launcher-send.txt", str(sender), str(bundle), str(flash),
        str(runner), "DYRUN", str(sent))
    sent_flash = flash.read_bytes()
    if sent_flash[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("RAM launcher transfer changed signed images or Archive")
    screen = output / "screen.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "1100000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    if ("resets: 0 " not in report or
            after[16 + start:16 + chain[2]] != data or
            before[16 + 0x380000:16 + start] !=
            after[16 + 0x380000:16 + start] or
            before[16 + chain[2]:16 + 0x1000000] !=
            after[16 + chain[2]:16 + 0x1000000]):
        raise RuntimeError("one-run data phase changed outside GCFIXC data")
    result = {"archived_modules": len(packages) + 1,
              "ram_launcher_bytes": runner.stat().st_size,
              "free_header_after_module_transfers": chain[2],
              "all_6144_data_bytes_match_gcfixc": True,
              "old_hook_still_active": True,
              "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
              "scope": "disposable emulator data phase only; no hardware installer",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
