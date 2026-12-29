"""Run two archived layout-relative GC data modules from one RAM launcher."""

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
from validate_archive_chain import host_chain
from validate_archive_wrap import KEYS, run


def launcher_source() -> str:
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    if (loader.count("    spacer = bytearray(0)") != 1 or
            loader.count("    print('NATIVE', entry())") != 1):
        raise RuntimeError("native loader layout changed")
    return (
        "# Emulator-only two-stage archived-module runner.\n" +
        loader.replace("    spacer = bytearray(0)",
                       "    import DYSTG0\n    spacer = bytearray(0)")
              .replace("__PAYLOAD_BYTES__", "DYSTG0.PAYLOAD")
              .replace("    print('NATIVE', entry())", """    print('NATIVE', entry())
    import DYSTG1
    payload2 = bytearray(DYSTG1.PAYLOAD)
    write32(v, 12, id(payload2))
    import sys
    del payload
    del DYSTG0
    del sys.modules['DYSTG0']
    gc.collect()
    print('NEXT', entry())
"""))


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-sequence-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(ROOT / ".build/checkpoint-gcfixb-cbohux91/working.flash", flash)
    packages = []
    for block in (0, 1):
        name = f"DYSTG{block}"
        stage = output / f"{name}.py"
        packages.append(build_stage(stage, block, module_only=True))
        run(output / f"{name}-send.txt", str(sender), str(bundle),
            str(flash), str(stage), name, str(output / f"{name}-sent.state"),
            "--archive")
    before = flash.read_bytes()
    chain = host_chain(before)
    if chain[0:2] != (19, 17):
        raise RuntimeError(f"two modules did not extend Archive: {chain}")
    start = chain[2] - 6144
    if before[16 + start:16 + chain[2] + 44] != b"\xff" * (6144 + 44):
        raise RuntimeError("reserved target is occupied")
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
                 "--keys", KEYS, "--max-cycles", "850000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    record, _, _ = build_record(output / "record", runner=True,
                                restore_15=True,
                                checkpoint_manifest=FIXTURE_MANIFEST)
    data = bytearray(record)
    data[20:28] = b"GCFIXC\0\0"
    if ("resets: 0 " not in report or
            after[16 + start:16 + start + 512] != data[:512] or
            before[16 + 0x380000:16 + start] !=
            after[16 + 0x380000:16 + start] or
            before[16 + start + 512:16 + 0x1000000] !=
            after[16 + start + 512:16 + 0x1000000]):
        raise RuntimeError("two-stage launcher failed or wrote outside its blocks")
    result = {"archived_modules": 2, "stage_script_bytes": [
                  item["program_bytes"] for item in packages],
              "free_header_after_archive_transfers": chain[2],
              "first_512_bytes_match_gcfixc": True,
              "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
              "scope": "disposable emulator flash only; no hardware installer",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
