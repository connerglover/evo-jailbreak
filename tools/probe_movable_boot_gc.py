"""Guest-compact a host-patched movable boot continuation in the emulator.

This tests only the boot entry and Archive iterator. It installs no App and
does not access hardware. Retiring an older record makes guest GarbageCollect
move the hook.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build import compile_payload
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256


BOOT_DATA = 0x00FC376C
BOOT_HEADER = BOOT_DATA + 512
RAM_ENTRY = 0x2009ABB9


def find_boot_header(flash: bytes) -> int:
    cursor = 0x00FFFFD4
    for _ in range(24):
        header = flash[16 + cursor:16 + cursor + 44]
        if header[:4] != b"2TE#":
            break
        if (header[4] == 255 and header[12] == 17 and
                header[28:44] == bytes.fromhex(
                    "01e80ee80ee813e80ce800e811e80ae8")):
            return cursor
        size = struct.unpack_from("<I", header, 16)[0]
        cursor -= ((size + 3) & ~3) + 44
    raise RuntimeError("active BOOTMARK header not found")


def cold_home(output: Path, label: str, cli: Path, bundle: Path,
              flash: Path) -> None:
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--max-cycles", "700000000",
                 "--save-state", str(output / f"{label}.state"),
                 "--screenshot", str(screen))
    if ("resets: 0 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError(f"{label}: movable boot did not reach stock Home")


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    source = ROOT / ".build/smartpad-reinstall-9lnbizzd/working.flash"
    audit(bundle)
    stub, _ = compile_payload(ROOT / "payload/archive_stack_relocator.S",
                              ROOT / ".build/archive-stack-relocator-build")
    hook, _ = compile_payload(ROOT / "payload/archive_movable_boot.S",
                              ROOT / ".build/archive-movable-boot-build")
    if len(stub) > 72 or len(hook) > 176:
        raise RuntimeError("movable hook exceeds the existing boot record")
    output = Path(tempfile.mkdtemp(prefix="movable-boot-gc-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(source, flash)
    patched = bytearray(flash.read_bytes())
    if find_boot_header(patched) != BOOT_HEADER:
        raise RuntimeError("source fixture does not have the expected boot record")
    data_offset = 16 + BOOT_DATA
    patched[data_offset + 32:data_offset + 104] = stub + b"\xff" * (72 - len(stub))
    struct.pack_into("<I", patched, data_offset + 104, RAM_ENTRY)
    patched[data_offset + 112:data_offset + 288] = hook + b"\xff" * (176 - len(hook))
    flash.write_bytes(patched)
    signed = bytes(patched[16 + 0x380000:16 + 0x680000])
    cold_home(output, "initial-home", cli, bundle, flash)
    before_delete = flash.read_bytes()
    retired = bytearray(before_delete)
    retired[16 + 0x00FFFFD8] = 0
    flash.write_bytes(retired)
    deleted = flash.read_bytes()
    changes = [address for address in range(0x680000, 0x1000000)
               if before_delete[16 + address] != deleted[16 + address]]
    if changes != [0x00FFFFD8] or deleted[16 + changes[0]] != 0:
        raise RuntimeError(f"unexpected guest deletion changes: {changes[:8]}")
    cold_home(output, "deleted-home", cli, bundle, flash)
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state",
               str(output / "deleted-home.state"),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state",
               str(output / "gc-menu.state"), "--screenshot",
               str(output / "gc-menu.png"))
    if ("resets: 0 " not in menu or
            hashlib.sha256((output / "gc-menu.png").read_bytes()).hexdigest() !=
            GC_MENU_SHA256):
        raise RuntimeError("guest GarbageCollect menu not reached")
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state",
               str(output / "gc-menu.state"),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--screenshot", str(output / "gc-done.png"))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in done or
            hashlib.sha256((output / "gc-done.png").read_bytes()).hexdigest() !=
            GC_DONE_SHA256 or
            compacted[16 + 0x380000:16 + 0x680000] != signed):
        raise RuntimeError("guest GarbageCollect did not finish cleanly")
    moved = find_boot_header(compacted)
    if moved == BOOT_HEADER or moved < BOOT_HEADER:
        raise RuntimeError("guest GarbageCollect did not move the boot hook")
    old_data = patched[16 + BOOT_DATA:16 + BOOT_DATA + 512]
    new_data = compacted[16 + moved - 512:16 + moved]
    if old_data != new_data or compacted[16 + BOOT_HEADER:16 + BOOT_HEADER + 4] == b"2TE#":
        raise RuntimeError("moved hook bytes changed or old header survived")
    cold_home(output, "compacted-home", cli, bundle, flash)
    result = {"original_boot_header": f"0x{BOOT_HEADER:08x}",
              "moved_boot_header": f"0x{moved:08x}",
              "guest_garbage_collect_completed": True,
              "cold_home_before_and_after_compaction": True,
              "moved_boot_payload_byte_identical": True,
              "signed_images_preserved": True,
              "scope": "host-patched synthetic boot hook and retired status, guest GarbageCollect; no App or hardware",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
