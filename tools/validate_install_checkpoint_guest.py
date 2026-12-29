"""Transfer two append-only checkpoint records on disposable emulator flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

import cbor2

from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from install_checkpoint import decode_source, source as checkpoint_source
from probe_current_icon_gc import records
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="checkpoint-guest-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(flash))
    manifest = hashlib.sha256(b"evo-jailbreak checkpoint fixture").digest()
    checkpoints = (("EVCKPA", 7, 23), ("EVCKPB", 8, 24))
    for name, stage, sequence in checkpoints:
        script = output / f"{name}.py"
        src = checkpoint_source(manifest, stage, sequence)
        # Fix the transfer bytes to CRLF, matching the host record encoder.
        script.write_bytes(src.replace(b"\n", b"\r\n"))
        run(output / f"{name}-transfer.txt", str(sender), str(bundle),
            str(flash), str(script), name, str(output / f"{name}.state"),
            "--archive")
    after_transfer = flash.read_bytes()
    archive = records(after_transfer)
    if len(archive) != 2:
        raise RuntimeError("checkpoint transfers did not create two records")
    for name, stage, sequence in checkpoints:
        data, header = encode(name, checkpoint_source(manifest, stage, sequence))
        item = archive[name]
        actual_data = after_transfer[16 + item["data"]:16 + item["header"]]
        actual_header = after_transfer[16 + item["header"]:16 + item["header"] + 44]
        if (item["status"] != 255 or data != actual_data or
                header != actual_header):
            raise RuntimeError(f"{name}: checkpoint record changed on transfer")
        length = struct.unpack_from("<I", actual_data, 21 + len(name))[0] & 0xFFFFFF
        raw = actual_data[25 + len(name):25 + len(name) + length]
        if decode_source(raw) != (manifest, stage, sequence):
            raise RuntimeError(f"{name}: checkpoint source did not decode")
    cold_state = output / "cold.state"
    screen = output / "cold.png"
    report = run(output / "cold.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--max-cycles", "700000000",
                 "--save-state", str(cold_state), "--screenshot", str(screen))
    if ("resets: 0 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256 or
            flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            after_transfer[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("cold boot changed checkpoint Archive or Home")
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(cold_state),
        "--usb-get", "hh01/inf/res?name=directory", "--usb-out", str(directory))
    entries = cbor2.loads(directory.read_bytes())["data"]
    visible = {entry.get("dispName"): entry for entry in entries
               if entry.get("dispName") in (b"EVCKPA", b"EVCKPB")}
    if set(visible) != {b"EVCKPA", b"EVCKPB"}:
        raise RuntimeError("checkpoint records missing from cold-boot directory")
    gc_home = output / "gc-home.state"
    run(output / "gc-home.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--max-cycles", "700000000",
        "--save-state", str(gc_home))
    before_gc = flash.read_bytes()
    gc_menu = output / "gc-menu.state"
    gc_menu_screen = output / "gc-menu.png"
    menu_report = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(gc_home),
                      "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                      "--max-cycles", "2400000000", "--save-state", str(gc_menu),
                      "--screenshot", str(gc_menu_screen))
    if ("resets: 0 " not in menu_report or
            hashlib.sha256(gc_menu_screen.read_bytes()).hexdigest() != GC_MENU_SHA256):
        raise RuntimeError("checkpoint fixture did not open GarbageCollect")
    gc_done_screen = output / "gc-done.png"
    done_report = run(output / "gc-done.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(gc_menu),
                      "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                      "--screenshot", str(gc_done_screen))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in done_report or
            hashlib.sha256(gc_done_screen.read_bytes()).hexdigest() != GC_DONE_SHA256 or
            compacted[16 + 0x380000:16 + 0x680000] !=
            before_gc[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("checkpoint GC reset or changed signed images")
    after_gc_records = records(compacted)
    for name, stage, sequence in checkpoints:
        item = after_gc_records[name]
        data, header = encode(name, checkpoint_source(manifest, stage, sequence))
        if (item["status"] != 255 or
                compacted[16 + item["data"]:16 + item["header"]] != data or
                compacted[16 + item["header"]:16 + item["header"] + 44] != header):
            raise RuntimeError(f"{name}: GarbageCollect changed checkpoint record")
    post_gc_screen = output / "post-gc-cold.png"
    post_gc_report = run(output / "post-gc-cold.txt", str(cli), "run",
                         str(bundle), "--flash-file", str(flash),
                         "--max-cycles", "700000000",
                         "--screenshot", str(post_gc_screen))
    if ("resets: 0 " not in post_gc_report or
            hashlib.sha256(post_gc_screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("checkpoint fixture did not cold boot after GC")
    result = {"manifest_sha256": manifest.hex(),
              "records": {name: {"next_stage": stage, "sequence": sequence,
                                  "data_bytes": archive[name]["length"]}
                          for name, stage, sequence in checkpoints},
              "cold_boot_home": True, "cold_boot_directory_has_both": True,
              "archive_unchanged_on_cold_boot": True,
              "guest_gc_preserved_both_records": True,
              "post_gc_cold_boot_home": True,
              "scope": "guest USB transfer on disposable stock emulator flash",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
