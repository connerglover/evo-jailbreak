"""Inspect FlowEVO's upstream session record in a guest RAM save state.

Run after EVO_MAIN_RAM_FILE_TRIAL=1 probe_phase3_guest.py --main-direct.
This validates serialization inside the emulator, not Archive persistence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import ROOT, dump_state


def symbols(elf: pathlib.Path) -> dict[str, int]:
    result = subprocess.run(["arm-none-eabi-nm", str(elf)], cwd=ROOT,
                            check=True, capture_output=True, text=True)
    found = {}
    for name in ("evo_session_bytes", "evo_session_length",
                 "evo_file_rejected_writes", "evo_diagnostic_file_writes"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {name}$", result.stdout, re.M)
        if not match:
            raise RuntimeError(f"missing {name}; build with EVO_MAIN_RAM_FILE_TRIAL=1")
        found[name] = int(match[1], 16)
    return found


def parse_record(data: bytes) -> dict:
    offset = 0

    def take(count: int) -> bytes:
        nonlocal offset
        if count < 0 or offset + count > len(data):
            raise ValueError(f"session record truncated at {offset} + {count}")
        chunk = data[offset:offset + count]
        offset += count
        return chunk

    state_length = int.from_bytes(take(4), "big")
    if state_length > 4096:
        raise ValueError(f"upstream loader would reject state length {state_length}")
    state = take(state_length)
    script_length = int.from_bytes(take(4), "big")
    script = take(script_length)
    rows = []
    while True:
        length = int.from_bytes(take(2), "big")
        if not length:
            break
        start_column = int.from_bytes(take(2), "big")
        line_type, readonly = take(2)
        line = take(length)
        rows.append({"text": line.decode("latin1"), "start_column": start_column,
                     "type": line_type, "readonly": readonly})
    # The pinned writer includes the current empty edit row, then a zero-length
    # sentinel. The pinned reader stops at the first zero length and ignores
    # that row's four metadata bytes and the final sentinel.
    trailing_empty_row = False
    if len(data) - offset == 6 and data[offset + 4:] == b"\0\0":
        trailing_empty_row = True
        offset += 6
    if offset != len(data):
        raise ValueError(f"unparsed session bytes: {len(data) - offset}")
    return {"state_length": state_length, "state_sha256": hashlib.sha256(state).hexdigest(),
            "script_length": script_length, "script_sha256": hashlib.sha256(script).hexdigest(),
            "rows": rows, "trailing_empty_row": trailing_empty_row}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.evidence_dir.resolve()
    elf = run / "attempt-1.elf"
    state = run / "main-direct-third.state"
    flashes = list(run.glob("attempt-1-pad-*.flash"))
    if len(flashes) != 1:
        raise RuntimeError(f"expected one selected attempt-1 flash, found {len(flashes)}")
    flash = flashes[0]
    names = symbols(elf)

    def word(name: str) -> int:
        address = names[name]
        raw = dump_state(state, flash, address, address + 4,
                         run / f"{name}.bin")
        return int.from_bytes(raw, "little")

    length = word("evo_session_length")
    if not 8 <= length <= 24576:
        raise RuntimeError(f"session length outside diagnostic capacity: {length}")
    if word("evo_file_rejected_writes"):
        raise RuntimeError("one or more diagnostic writes were rejected")
    writes = word("evo_diagnostic_file_writes")
    if writes < 3:
        raise RuntimeError(f"upstream save path ran only {writes} times")
    address = names["evo_session_bytes"]
    data = dump_state(state, flash, address, address + length,
                      run / "session-record.bin")
    decoded = parse_record(data)
    texts = [row["text"] for row in decoded["rows"]]
    if texts[:4] != ["1+1", "2", "2+3", "5"]:
        raise RuntimeError(f"upstream session history mismatch: {texts[:6]}")
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "source": "pinned FlowCE v2.4 save_console_state_smem",
              "session_bytes": length, "write_calls": writes,
              "state_length": decoded["state_length"],
              "script_length": decoded["script_length"],
              "history": texts, "trailing_empty_row": decoded["trailing_empty_row"],
              "checksum_sha256": hashlib.sha256(data).hexdigest(),
              "archive_persistence": False, "hardware_ready": False,
              "evidence_dir": str(run)}
    (run / "session-summary.json").write_text(json.dumps(report, indent=2) + "\n",
                                                   encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
