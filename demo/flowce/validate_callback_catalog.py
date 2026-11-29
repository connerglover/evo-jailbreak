"""Replay FlowCE Catalog search and native evaluation through SmartPad."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import dump_state
from demo.flowce.validate_xip_archive_session import guest
from demo.flowce.validate_xip_on_irq import symbol

REFERENCE_SEARCH = pathlib.Path(__file__).parent / "evidence/flowevo-catalog-search-sin.png"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and startup.get("xip_scan_trial")
            and startup.get("main1_traced")):
        raise RuntimeError("requires a running owned callback image")
    work = run / "callback-catalog"
    work.mkdir(exist_ok=True)
    flash = work / "catalog.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    delta = (int(startup["actual_data_base"], 16) -
             int(startup["linked_data_base"], 16))
    elf = run / "attempt-0.elf"

    def address(name: str) -> int:
        return symbol(elf, name) + delta

    def read(label: str, state: pathlib.Path, at: int, count: int) -> bytes:
        return dump_state(state, flash, at, at + count,
                          work / f"{label}-{at:08x}.bin")

    def word(label: str, state: pathlib.Path, at: int) -> int:
        return int.from_bytes(read(label, state, at, 4), "little")

    source = run / "startup-progress-0.state"
    opened = guest(work, "open", flash, source,
                   "5 wait=300 r1c5 r3c0 wait=300", 1_200_000_000)
    # The guest OS returns one completed 2nd+0 token. The adapter's queue
    # retains its last consumed value after the count falls back to zero.
    token = int.from_bytes(read("open", opened, address("queue"), 2), "little")
    if (token != 0xe03d or
            word("open", opened, address("evo_input_unmapped")) != 0):
        raise RuntimeError(f"2nd+0 did not map the OS Catalog token: {token:#x}")
    searched = guest(work, "search", flash, opened,
                     "r2c7 r2c2 r2c7 r2c4 r2c7 r2c3 wait=300", 700_000_000)

    def plot_hash(path: pathlib.Path) -> str:
        with Image.open(path) as screen:
            return hashlib.sha256(screen.convert("RGB").crop(
                (0, 28, 320, 218)).tobytes()).hexdigest()

    search_hash = plot_hash(work / "archive-xip-search.png")
    if search_hash != plot_hash(REFERENCE_SEARCH):
        raise RuntimeError("Catalog search screen differs from direct reference")
    inserted = guest(work, "insert", flash, searched,
                     "enter wait=300", 400_000_000)
    evaluated = guest(work, "evaluate", flash, inserted,
                      "0 enter wait=500", 800_000_000)
    count = word("evaluate", evaluated, address("Last_Line"))
    base = word("evaluate", evaluated, address("Line"))
    if count != 2:
        raise RuntimeError(f"Catalog evaluation produced {count} history rows")
    history = []
    for index in range(count):
        pointer = word("evaluate", evaluated, base + index * 16)
        history.append(read(f"row-{index}", evaluated, pointer, 64)
                       .split(b"\0", 1)[0].decode("latin1"))
    if history != ["sin(0)", "0"]:
        raise RuntimeError(f"Catalog did not evaluate native sin(0): {history}")
    if word("evaluate", evaluated, address("evo_input_unmapped")) != 0:
        raise RuntimeError("Catalog input generated an unmapped token")
    closed = guest(work, "quit", flash, evaluated,
                   "yequ wait=300", 300_000_000)
    if (word("quit", closed, 0x2009c798) != 0x71 or
            word("quit", closed, 0x200a75e0) != 0x00674390 or
            word("quit", closed, 0x2009b21c) != 0):
        raise RuntimeError("Catalog Quit did not restore SmartPad and release RAM")
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("Catalog replay changed the executable Archive image")
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "guest_catalog_token": "0xe03d", "catalog_query": "sin",
        "search_plot_sha256": search_hash, "history": history,
        "unmapped_tokens": 0, "normal_quit_released_allocation": True,
        "guest_resets_each_step": 0, "physical_hardware": "untested",
        "evidence_dir": str(work),
    }
    (run / "callback-catalog-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
