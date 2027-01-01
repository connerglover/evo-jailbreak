"""Reproduce the failed inline stage-plus-slot controller in the emulator.

The two exact native payloads fit in one RAM program, but this form crashes
before the first Archive write. Keep this as a no-write negative control while
the next architecture uses separate modules or one combined native payload.
It is not a hardware package.
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import re
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal
from build_combined_checkpoint_journal import SLOTS_AT, _token, action, binding
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import INNER_AT
from validate_combined_journal_slot_guest import build_writer
from validate_combined_journal_terminal_guest import setup
from validate_combined_journal_two_stage_resume_guest import (
    PERSISTENT, SIGNED, inner, model_header,
)
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256


PAYLOAD_PATTERN = re.compile(r"^    payload = bytearray\((b'(?:\\x[0-9a-fA-F]{2})+')\)$", re.M)


def native_payload(program: Path) -> bytes:
    source = program.read_text(encoding="utf-8")
    matches = PAYLOAD_PATTERN.findall(source)
    if len(matches) != 1:
        raise ValueError(f"one native payload is required: {program}")
    payload = ast.literal_eval(matches[0])
    if not 64 <= len(payload) <= 32768 or len(payload) % 4:
        raise ValueError("native payload geometry differs")
    return payload


def controller_source(payloads: list[bytes]) -> str:
    if len(payloads) != 2:
        raise ValueError("one stage and one slot payload are required")
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    marker = "    print('NATIVE', entry())"
    if loader.count(marker) != 1:
        raise ValueError("native loader layout differs")
    # The first payload uses the known-good single-stage trampoline layout.
    # Allocate the slot payload before releasing the stage object.
    body = """    result = entry()
    if result != 42 and result != 43:
        print('STOP', 0, result)
    else:
        next_payload = bytearray(""" + bytes_literal(payloads[1]) + """)
        write32(v, 12, id(next_payload))
        payload = next_payload
        gc.collect()
        result = entry()
        if result != 42 and result != 43:
            print('STOP', 1, result)
        else:
            print('DONE', 1)
"""
    return ("# Emulator-only, one-stage EVJOUR controller; never transfer to hardware.\n" +
            loader.replace("__PAYLOAD_BYTES__", bytes_literal(payloads[0]))
                  .replace(marker, body))


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source flash differs")
    data = (HOOK / "GCFIXC.data.bin").read_bytes()
    header = (HOOK / "GCFIXC.header.bin").read_bytes()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="journal-controller-guest-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    baseline, manifest, journal_data, _, digest, targets = setup(
        output, source, data, header, sender, cli, bundle)
    if len(targets) != 43 or binding(manifest, data, header)[0] != digest:
        raise RuntimeError("v2 stage binding differs")
    journal, = (item for item in entries(baseline)
                if item.name == "EVJOUR" and item.status == 255)
    journal_head = baseline[16 + journal.header:16 + journal.header + 44]
    model_head = model_header(journal_head)
    payloads = []
    expected = bytearray(baseline)
    for index in (0,):
        row = manifest["stages"][index]
        program = Path(row["program"])
        if sha(program.read_bytes()) != row["program_sha256"]:
            raise RuntimeError(f"stage {index} program differs")
        address, wanted = targets[index]
        current = bytes(expected)
        progress, state = action(inner(current, journal_data), model_head,
                                 manifest, data, header, current)
        if (progress.completed, state) != (index, "erased"):
            raise RuntimeError(f"stage {index} initial state differs")
        payloads.append(native_payload(program))
        expected[16 + address:16 + address + len(wanted)] = wanted
        token = _token(digest, index)
        record = bytes(expected[16 + journal.data:16 + journal.data + journal.length])
        writer = build_writer(output, f"SLOT{index}", journal.header, record,
                              journal_head, address, wanted, token, slot_index=index)
        payloads.append(native_payload(writer))
        at = journal.data + INNER_AT + SLOTS_AT + 8 * index
        expected[16 + at:16 + at + 8] = token
    program = output / "JCTRL.py"
    program.write_text(controller_source(payloads), encoding="ascii")
    flash = output / "working.flash"
    flash.write_bytes(baseline)
    state = output / "controller-sent.state"
    run(output / "controller-send.txt", str(sender), str(bundle), str(flash),
        str(program), "JCTRL", str(state))
    if flash.read_bytes()[PERSISTENT] != baseline[PERSISTENT]:
        raise RuntimeError("controller transfer changed persistent flash")
    screen = output / "controller.png"
    report = run(output / "controller-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "900000000",
                 "--screenshot", str(screen))
    actual = flash.read_bytes()
    progress, state = action(inner(actual, journal_data), model_head,
                             manifest, data, header, actual)
    if ("resets: 1 " not in report or
            "undefined instruction 0xe804e815 at 0x20140824" not in report or
            actual[PERSISTENT] != baseline[PERSISTENT] or
            actual[SIGNED] != source[SIGNED] or (progress.completed, state) != (0, "erased")):
        raise RuntimeError("inline controller negative control differs")
    result = {"scope": "inline stage plus slot failed safely; disposable emulator only",
              "output": str(output), "stages_committed": progress.completed,
              "archive_unchanged": True, "signed_unchanged": True,
              "guest_resets": 1, "program_bytes": program.stat().st_size,
              "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest()}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
