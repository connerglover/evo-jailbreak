"""Commit GCFIXC with archived data and finish modules in one emulator run."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_dynamic_gc_finalize import build as build_finalizer
from build_gc_boot_record import build as build_record
from build_segmented_app_installer import fnv1a
from probe_current_icon_gc import records
from probe_dynamic_gc_bootstrap import CONTROL_FULL, launcher_source
from validate_archive_chain import host_chain
from validate_archive_wrap import KEYS, run


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-full-boot-", dir=ROOT / ".build"))
    source = ROOT / ".build/dynamic-gc-full-data-9jqdjse2/working.flash"
    flash = output / "working.flash"
    shutil.copyfile(source, flash)
    if host_chain(flash.read_bytes())[:2] != (41, 39):
        raise RuntimeError("source lacks the 24 archived data modules")
    finalizer = output / "DYFIN.py"
    info = build_finalizer(finalizer, module_only=True)
    run(output / "finalizer-send.txt", str(sender), str(bundle), str(flash),
        str(finalizer), "DYFIN", str(output / "finalizer-sent.state"), "--archive")
    controller = output / "DYCTRL.py"
    controller.write_text(CONTROL_FULL, encoding="ascii")
    run(output / "controller-send.txt", str(sender), str(bundle), str(flash),
        str(controller), "DYCTRL", str(output / "controller-sent.state"), "--archive")
    before = flash.read_bytes()
    chain = host_chain(before)
    if chain[:2] != (43, 41):
        raise RuntimeError(f"archived finalizer/controller chain changed: {chain}")
    header, start = chain[2], chain[2] - 6144
    if before[16 + start:16 + header + 44] != b"\xff" * (6144 + 44):
        raise RuntimeError("one-run install target is occupied")
    old_header = records(before)["GCFIXB"]["header"]
    launcher = output / "DYRUN.py"
    launcher.write_text(launcher_source(), encoding="ascii")
    sent = output / "launcher-sent.state"
    run(output / "launcher-send.txt", str(sender), str(bundle), str(flash),
        str(launcher), "DYRUN", str(sent))
    sent_flash = flash.read_bytes()
    if sent_flash[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("RAM launcher transfer changed signed images or Archive")
    screen = output / "screen.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "1200000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    data, meta, _ = build_record(output / "record", runner=True, restore_15=True,
                                 checkpoint_manifest=FIXTURE_MANIFEST)
    data, meta = bytearray(data), bytearray(meta)
    data[20:28] = b"GCFIXC\0\0"
    struct.pack_into("<8H", meta, 28,
                     *(0xE800 + ord(ch) - ord("A") for ch in "GCFIXC"), 0, 0)
    if ("resets: 0 " not in report or
            after[16 + start:16 + header] != data or
            after[16 + header:16 + header + 44] != meta or
            after[16 + old_header + 4] != 0 or
            before[16 + 0x380000:16 + start] !=
            after[16 + 0x380000:16 + start] or
            before[16 + header + 44:16 + old_header + 4] !=
            after[16 + header + 44:16 + old_header + 4] or
            before[16 + old_header + 5:16 + 0x1000000] !=
            after[16 + old_header + 5:16 + 0x1000000] or
            host_chain(after) != (44, 41, start - 44) or
            fnv1a(after[16 + start:16 + header + 44]) !=
            int(info["record_fnv"], 16)):
        raise RuntimeError("one-run archived install changed unexpected flash")
    summary = {"archived_data_modules": 24,
               "archived_finalizer_and_controller": 2,
               "ram_launcher_bytes": launcher.stat().st_size,
               "one_run_installed_gcfixc": True,
               "record_fnv": info["record_fnv"],
               "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
               "scope": "disposable emulator one-run install; no hardware package",
               "installed_flash": str(flash), "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
