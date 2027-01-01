"""Host-seeded read-only EVJRNL2 lookup from a distinct Home callback.

This proves only that a resident callback can read the journal on a disposable
OS 7.1 emulator fixture. It does not authenticate the full journal or recover
the pending combined hook, and it does not install any record in the guest.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_combined_checkpoint_journal import _token
from probe_launcher_capacity import read_ram
from probe_terminal_distinct_fallback import (SOURCE, SOURCE_SHA256,
                                              append_fallback, cold, reset_ram)


WRAPPER_OFFSET = 4552
WRAPPER_BYTES = 92
MARKER = 0x2014065C


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_code(journal_data: int, token: bytes) -> str:
    slot = journal_data + 36 + 64 + 42 * 8
    return f"""/* Disposable, read-only first-Home callback marker. */
.syntax unified
.thumb
.section .text,\"ax\",%progbits
.global evo_entry
.type evo_entry,%function
.thumb_func
evo_entry:
    push {{r0-r3,lr}}
    movs r3,#0xe0
    ldr r0,=0x{journal_data + 36:08x}
    ldr r1,[r0]
    ldr r2,=0x{int.from_bytes(b'EVJR', 'little'):08x}
    cmp r1,r2
    bne record
    ldr r1,[r0,#4]
    ldr r2,=0x{int.from_bytes(bytes((78, 76, 50, 0)), 'little'):08x}
    cmp r1,r2
    bne record
    movs r3,#0xe1
    ldr r0,=0x{slot:08x}
    ldr r1,[r0]
    ldr r2,=0x{int.from_bytes(token[:4], 'little'):08x}
    cmp r1,r2
    bne record
    ldr r1,[r0,#4]
    ldr r2,=0x{int.from_bytes(token[4:], 'little'):08x}
    cmp r1,r2
    bne record
    movs r3,#0xe2
record:
    ldr r0,=0x{MARKER:08x}
    str r3,[r0]
    pop {{r0-r3,lr}}
    ldr r12,=0x004d630d
    bx r12
.ltorg
"""


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned journal fixture differs")
    records = entries(source)
    journal = [r for r in records if r.name == "EVJOUR" and r.status == 255]
    if len(journal) != 1 or journal[0].length != 1064:
        raise RuntimeError("source journal differs")
    journal = journal[0]
    body = source[16 + journal.data:16 + journal.header]
    if body[36:44] != b"EVJRNL2\0":
        raise RuntimeError("source journal version differs")
    token = _token(body[52:84], 42)
    slot = journal.data + 36 + 64 + 42 * 8
    if source[16 + slot:16 + slot + 8] != b"\xff" * 8:
        raise RuntimeError("source terminal slot is not erased")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="terminal-fallback-journal-read-", dir=ROOT / ".build"))
    stub, _ = compile_payload(ROOT / "payload/archive_gc_stack_relocator.S",
                              output / "strict-e-stub", ("EVO_GC_STUB_GCFIXE=1",))
    if len(stub) > 72:
        raise RuntimeError("strict E stub exceeds its slot")
    callback_source = output / "read-only-callback.S"
    callback_source.write_text(source_code(journal.data, token), encoding="ascii")
    callback, _ = compile_payload(callback_source, output / "callback")
    if len(callback) > WRAPPER_BYTES or len(callback) % 4:
        raise RuntimeError(f"read-only callback needs {len(callback)} bytes, slot is 92")
    cases = {}
    for label in ("erased", "intent", "bad-prefix"):
        image = bytearray(source)
        if label == "intent":
            image[16 + slot:16 + slot + 8] = token
        elif label == "bad-prefix":
            image[16 + journal.data + 36] = 0
        seeded, location = append_fallback(bytes(image), stub, retire_c=True)
        image = bytearray(seeded)
        at = 16 + location["new_e_data"] + WRAPPER_OFFSET
        image[at:at + WRAPPER_BYTES] = callback.ljust(WRAPPER_BYTES, b"\xff")
        cases[label] = cold(output, label, bytes(image), cli, bundle)
        ram = read_ram(cli, bundle, output / f"{label}.flash", output / f"{label}.state",
                       {"marker": (MARKER, 4)})
        cases[label]["marker"] = int.from_bytes(ram["marker"], "little")
        if label == "intent":
            cases[label]["reset_ram"] = reset_ram(output, label, bytes(image), cli, bundle)
            ram = read_ram(cli, bundle, output / f"{label}.flash",
                           output / f"{label}-home.state", {"marker": (MARKER, 4)})
            cases[label]["reset_ram"]["marker"] = int.from_bytes(
                ram["marker"], "little")
    if ([cases[label]["marker"] for label in ("erased", "intent", "bad-prefix")] !=
            [0xe1, 0xe2, 0xe0] or
            cases["intent"]["reset_ram"]["marker"] != 0xe2 or
            any(case["guest_resets"] != 0 for case in cases.values())):
        raise RuntimeError("read-only first-Home journal marker differs")
    result = {"scope": "host-seeded read-only callback, not guest installation or recovery",
              "callback_bytes": len(callback), "journal_data": journal.data,
              "slot": slot, "token": token.hex(), "cases": cases,
              "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
