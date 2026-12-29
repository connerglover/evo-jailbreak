"""Measure guest GarbageCollect damage on a disposable installed-icon flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256


SOURCE = ROOT / ".build/stacked-original-app-ptty5jpt/working.flash"
NAMES = ("APPIMG", "BOOTMARK", "EVCAPP", "BOOTEVCA", "ICOAPP", "BOOTICON")


def records(data: bytes) -> dict[str, dict]:
    cursor = 0x00FFFFD4
    result = {}
    for _ in range(32):
        header = data[16 + cursor:16 + cursor + 44]
        if header[:4] != b"2TE#":
            break
        length = struct.unpack_from("<I", header, 16)[0]
        tokens = struct.unpack_from("<8H", header, 28)
        name = "".join(chr(value - 0xE800 + ord("A")) if 0xE800 <= value <= 0xE819
                       else "?" for value in tokens).rstrip("?")
        result[name] = {"header": cursor, "data": cursor - ((length + 3) & ~3),
                        "length": length, "status": header[4]}
        cursor -= ((length + 3) & ~3) + 44
    return result


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="current-icon-gc-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    # The synthetic first variable is USER0001, while the emulator sender's
    # delete command accepts letters only. Rename that disposable record.
    renamed = bytearray(flash.read_bytes())
    first_length = struct.unpack_from("<I", renamed, 16 + 0x00FFFFD4 + 16)[0]
    first_data = 0x00FFFFD4 - ((first_length + 3) & ~3)
    renamed[16 + first_data + 20:16 + first_data + 28] = b"USERAAAA"
    struct.pack_into("<8H", renamed, 16 + 0x00FFFFD4 + 28,
                     *(0xE800 + ord(char) - ord("A") for char in "USERAAAA"))
    flash.write_bytes(renamed)
    original = flash.read_bytes()
    prior = records(original)
    if any(name not in prior or prior[name]["status"] != 255 for name in NAMES):
        raise RuntimeError("source fixture lacks the six installed App records")
    run(output / "delete.txt", str(sender), str(bundle), str(flash),
        "UNUSED", "USERAAAA", str(output / "deleted.state"), "--delete-python")
    deleted = flash.read_bytes()
    changed = [i for i in range(0x680000, 0x1000000)
               if original[16 + i] != deleted[16 + i]]
    if changed != [0x00FFFFD8] or deleted[16 + changed[0]] != 0:
        raise RuntimeError(f"delete changed unexpected Archive bytes: {changed[:8]}")
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(output / "deleted.state"),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(output / "gc-menu.state"),
               "--screenshot", str(output / "gc-menu.png"))
    if ("resets: 0 " not in menu or
            hashlib.sha256((output / "gc-menu.png").read_bytes()).hexdigest() != GC_MENU_SHA256):
        raise RuntimeError("guest GC menu did not reach the expected prompt")
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(output / "gc-menu.state"),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--screenshot", str(output / "gc-done.png"))
    compacted = flash.read_bytes()
    signed_preserved = (compacted[16 + 0x380000:16 + 0x680000] ==
                        original[16 + 0x380000:16 + 0x680000])
    if not signed_preserved:
        raise RuntimeError("guest GC changed signed images")
    gc_finished = ("resets: 0 " in done and
                   hashlib.sha256((output / "gc-done.png").read_bytes()).hexdigest() ==
                   GC_DONE_SHA256)
    moved = records(compacted)
    changes = {name: {"before": prior[name], "after": moved[name],
                      "header_delta": moved[name]["header"] - prior[name]["header"]}
               for name in NAMES}
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--max-cycles", "700000000",
               "--save-state", str(output / "cold.state"),
               "--screenshot", str(output / "cold.png"))
    summary = {"deleted_status_vma": "0x00ffffd8", "record_moves": changes,
               "gc_completed_without_reset": gc_finished,
               "gc_report": done.strip(), "cold_report": cold.strip(),
               "cold_screenshot_sha256": hashlib.sha256((output / "cold.png").read_bytes()).hexdigest(),
               "signed_images_preserved": signed_preserved,
               "scope": "host-renamed disposable synthetic 16-record emulator flash only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
