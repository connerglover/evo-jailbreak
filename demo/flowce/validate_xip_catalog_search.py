"""Exercise upstream FlowCE Catalog search, insertion and native evaluation."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import ROOT, dump_state
from demo.flowce.validate_xip_archive_session import guest

RAM_START, RAM_END = 0x200f0000, 0x20145000
REVIEWED_PIXELS = {
    "catalog-open": "86695cecbb74f0f42e7006c0d0bbf13f30f599b4ad8890e167348d50ff67866f",
    "catalog-search-sin": "b532944384e6edcbe8a3a31fe1f67ffca57d7c2265a0894fac958c7b29397646",
    "catalog-insert-sin": "bf980ceba3a8e9a6b2f7c77a419f1977d4f29f069d9ffe7233320954da5c7e95",
    "catalog-evaluate-sin": "4b6fd086f77083e23d8a623af7687c37f03688d265e3c0dbabd1ffe7f7a96757",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not all(startup.get(key) for key in ("xip_scan_trial", "owned_work_trial",
                                                "xip_reloc_trial", "direct_poll")):
        raise RuntimeError("requires the OS-owned XIP direct-keypad guest run")
    out = run / "catalog-search-validation"
    out.mkdir(parents=True, exist_ok=True)
    source_state = run / "main-direct-third.state"
    flash = out / "catalog-search.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    stages = [
        ("catalog-open", "r1c5 r3c0 wait=300"),
        # Alpha S, I, N on the Evo keypad; the original search narrows to sin.
        ("catalog-search-sin", "r2c7 r2c2 r2c7 r2c4 r2c7 r2c3 wait=300"),
        ("catalog-insert-sin", "enter wait=300"),
        ("catalog-evaluate-sin", "r3c0 enter wait=500"),
    ]
    state = source_state
    pixels = {}
    for label, keys in stages:
        state = guest(out, label, flash, state, keys, 550_000_000)
        with Image.open(out / f"archive-xip-{label}.png") as screen:
            stable = screen.convert("RGB")
            # The OS status icon at upper right changes between guest boots.
            stable.paste((0, 0, 0), (270, 0, 320, 18))
            pixels[label] = hashlib.sha256(stable.tobytes()).hexdigest()
        if pixels[label] != REVIEWED_PIXELS[label]:
            raise RuntimeError(f"{label} differs from reviewed UI: {pixels[label]}")
        if "resets: 0 (" not in (out / f"archive-xip-{label}.log").read_text():
            raise RuntimeError(f"guest reset during {label}")

    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    linked = int(startup["linked_data_base"], 16)
    actual = int(startup["actual_data_base"], 16)
    symbols = {}
    for name in ("Line", "Last_Line", "evo_input_returns"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing native symbol {name}")
        symbols[name] = actual + int(match[1], 16) - linked
    ram = dump_state(state, flash, RAM_START, RAM_END, out / "catalog-search-ram.bin")

    def u32(address: int) -> int:
        if address < RAM_START or address + 4 > RAM_END:
            raise RuntimeError(f"catalog RAM pointer outside audited range: {address:#x}")
        return struct.unpack_from("<I", ram, address - RAM_START)[0]

    line_count = u32(symbols["Last_Line"])
    line_base = u32(symbols["Line"])
    if line_count < 2:
        raise RuntimeError("catalog evaluation did not append console history")
    history = []
    for index in (line_count - 2, line_count - 1):
        pointer = u32(line_base + 16 * index)
        if not RAM_START <= pointer < RAM_END:
            raise RuntimeError("catalog console history pointer outside RAM")
        history.append(ram[pointer - RAM_START:pointer - RAM_START + 200]
                       .split(b"\0", 1)[0].decode("latin1"))
    if history != ["sin(0)", "0"]:
        raise RuntimeError(f"catalog-generated expression was not evaluated: {history}")
    input_returns = u32(symbols["evo_input_returns"])
    if input_returns < 6:
        raise RuntimeError("native input adapter did not consume catalog keys")
    image = (run / "attempt-0.bin").read_bytes()
    report = {
        "diagnostic_only": True,
        "os_version": "7.1.0.4421",
        "physical_hardware_tested": False,
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "input_path": "guest keypad to upstream Catalog to native Giac",
        "catalog_query": "sin",
        "catalog_matches": 19,
        "inserted_expression": "sin(0)",
        "history_tail": history,
        "native_input_returns": input_returns,
        "screen_pixels_sha256": pixels,
        "guest_reset_count": 0,
    }
    (out / "catalog-search-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
