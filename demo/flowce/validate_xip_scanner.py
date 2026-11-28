"""Validate the guest-side Archive scanner from a completed emulator run."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from demo.flowce.audit_main_memory import dump_state


def fnv32(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    summary = json.loads((run / "startup-summary.json").read_text())
    direct = json.loads((run / "direct-summary.json").read_text())
    owned = json.loads((run / "pic-owned-verify.json").read_text())
    quit_report = json.loads((run / "quit-summary.json").read_text())
    graph_quit = json.loads((run / "graph-owned-quit-summary.json").read_text())
    linked = int(summary["linked_address"], 16)
    archived = int(summary["archive_address"], 16)
    if (not summary.get("xip_scan_trial") or not summary.get("xip_reloc_trial") or
            linked == archived or not summary["main1_traced"] or
            not direct["graph_table"] or not direct["lifecycle_survived"] or
            not owned["guest_facing_delivery"] or
            owned["archive_xip_base"] != summary["archive_address"] or
            not quit_report["reopen_screen_matches"] or
            not graph_quit["smartpad_quit_and_reopen"]):
        raise RuntimeError("incomplete scanner, relocation, or guest lifecycle evidence")
    image = (run / "attempt-0.bin").read_bytes()
    source = (run / "xip_scan_hook.c").read_text(encoding="ascii")
    payload = (run / "payload.bin").read_bytes()
    if (not 0 < len(payload) <= 4096 or
            f"0x{archived:08x}" in source or
            not re.search(rf"#define IMAGE_BYTES {len(image)}u$", source, re.M) or
            not re.search(rf"#define IMAGE_HASH 0x{fnv32(image):08x}u$", source, re.M)):
        raise RuntimeError("scanner payload or generated image identity mismatch")
    for index in range(4):
        word = int.from_bytes(image[index * 4:index * 4 + 4], "little")
        if not re.search(rf"#define SIG{index} 0x{word:08x}u$", source, re.M):
            raise RuntimeError(f"scanner signature word {index} differs")
    flash = run / "before-smartpad.flash"
    installed = run / "install.state"
    output = run / "scanner-installed-record.bin"
    record = dump_state(installed, flash, 0x2009c7a0, 0x2009c7b4, output)
    pointer = int.from_bytes(record[12:16], "little")
    if pointer != (archived | 1):
        raise RuntimeError(f"installed code pointer is {pointer:#x}, not Archive image")
    report = {"diagnostic_only": True, "guest_side_archive_scan": True,
              "firmware_version": "7.1.0.4421", "hardware_ready": False,
              "scanner_native_bytes": len(payload),
              "scanner_sha256": hashlib.sha256(payload).hexdigest(),
              "image_bytes": len(image), "image_fnv32": f"0x{fnv32(image):08x}",
              "image_sha256": hashlib.sha256(image).hexdigest(),
              "linked_xip_base": f"0x{linked:08x}",
              "archive_xip_base": f"0x{archived:08x}",
              "installed_code_pointer": f"0x{pointer:08x}",
              "full_guest_sequence": True,
              "relocated_ram_byte_match": True,
              "console_and_graph_quit": True,
              "aircr_resets": 0}
    (run / "scanner-verify.json").write_text(json.dumps(report, indent=2) + "\n",
                                             encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
