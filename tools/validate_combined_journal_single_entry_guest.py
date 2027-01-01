"""Run one guarded C stage and its EVJOUR slot through one native entry.

This is an emulator-only proof on a disposable flash copy. The stage assembly
is changed only at its two successful return sites to continue into the
already-guarded slot writer. Every refusal branch retains its original code.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_combined_checkpoint_journal import SLOTS_AT, _token, action, binding
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import INNER_AT
from validate_combined_journal_terminal_guest import setup
from validate_combined_journal_two_stage_resume_guest import (
    PERSISTENT, SIGNED, inner, model_header,
)

EXPECTED_SCREENS = {
    "initial": "3d6acf6c64c9d1ca332604fc438d488ae36f66a7b4ee7f4d9c7367dd234da79b",  # NATIVE 42
    "stage_prefix": "3d6acf6c64c9d1ca332604fc438d488ae36f66a7b4ee7f4d9c7367dd234da79b",  # NATIVE 42
    "torn_slot": "3d6acf6c64c9d1ca332604fc438d488ae36f66a7b4ee7f4d9c7367dd234da79b",  # NATIVE 42
    "duplicate": "dda3b114c4fc236c35cd87ec1ec2db62674dee765e3f570df61ec20c97a37cc9",  # NATIVE 43
    "wrong_token": "bcc4d14326b8b2a1dc704bbc9e338edb1d97324ebbef2a2943ab08d6aeb1d6aa",  # NATIVE 45
}


def slot_preflight_asm(slot_at: int, token: bytes,
                       *, invalid_label: str = "slot_invalid") -> str:
    """Allow only erased, first-word, or complete journal token states."""
    if (slot_at % 4 or len(token) != 8 or
            invalid_label not in ("slot_invalid", "wrong_layout")):
        raise ValueError("pre-stage slot guard geometry differs")
    word0 = int.from_bytes(token[:4], "little")
    word1 = int.from_bytes(token[4:], "little")
    return f"""
    /* Refuse a corrupt progress slot before any stage or retirement write. */
    ldr r3,=0x{slot_at:08x}
    ldr r0,[r3]
    ldr r1,=0x{word0:08x}
    cmp r0,r1
    beq slot_preflight_first_valid
    ldr r2,=0xffffffff
    cmp r0,r2
    bne {invalid_label}
slot_preflight_first_valid:
    ldr r12,[r3,#4]
    ldr r2,=0x{word1:08x}
    cmp r12,r2
    beq slot_preflight_second_valid
    ldr r2,=0xffffffff
    cmp r12,r2
    bne {invalid_label}
slot_preflight_second_valid:
    ldr r2,=0xffffffff
    cmp r0,r2
    bne slot_preflight_done
    cmp r12,r2
    bne {invalid_label}
slot_preflight_done:
"""


def slot_sequence_preflight_asm(slot_at: int, token: bytes,
                                journal_digest: bytes, journal_data: int,
                                journal_header: int, stage_count: int = 43,
                                *, invalid_label: str = "slot_invalid") -> str:
    """Check every progress slot before a stage can mutate Archive.

    Earlier slots must contain exact committed tokens, the current slot may
    be erased/torn/complete, and all later slots must still be erased.
    """
    first = journal_data + INNER_AT + SLOTS_AT
    if (len(journal_digest) != 32 or stage_count != 43 or slot_at < first or
            (slot_at - first) % 8 or first + stage_count * 8 > journal_header):
        raise ValueError("journal sequence geometry differs")
    index = (slot_at - first) // 8
    if index >= stage_count or token != _token(journal_digest, index):
        raise ValueError("journal sequence token differs")
    pieces = []
    if index:
        words = [int.from_bytes(_token(journal_digest, prior)[part:part + 4], "little")
                 for prior in range(index) for part in (0, 4)]
        data_words = "".join(f"    .word 0x{word:08x}\n" for word in words)
        pieces.append(f"""
    /* A missing or changed earlier token forbids this stage's write. */
    ldr r0,=0x{first:08x}
    adr r1,slot_prior_expected
    movs r2,#{index}
slot_prior_loop:
    ldr r3,[r0],#4
    ldr r12,[r1],#4
    cmp r3,r12
    bne {invalid_label}
    ldr r3,[r0],#4
    ldr r12,[r1],#4
    cmp r3,r12
    bne {invalid_label}
    subs r2,#1
    bne slot_prior_loop
    b slot_prior_done
.align 2
slot_prior_expected:
{data_words}slot_prior_done:
""")
    pieces.append(slot_preflight_asm(slot_at, token,
                                      invalid_label=invalid_label))
    future = stage_count - index - 1
    if future:
        pieces.append(f"""
    /* Future tokens cannot be committed out of order. */
    ldr r0,=0x{slot_at + 8:08x}
    ldr r1,=0xffffffff
    movs r2,#{future}
slot_future_loop:
    ldr r3,[r0],#4
    cmp r3,r1
    bne {invalid_label}
    ldr r3,[r0],#4
    cmp r3,r1
    bne {invalid_label}
    subs r2,#1
    bne slot_future_loop
""")
    return "".join(pieces)


def combined_payload(output: Path, stage_source: Path, slot_at: int,
                     token: bytes, journal_header: int,
                     journal_data: int, journal_digest: bytes,
                     stage_count: int = 43) -> bytes:
    stage = stage_source.read_text("utf-8")
    success = "    movs r0,#85\n    pop {r4,pc}"
    if stage.count(success) != 2:
        raise RuntimeError("guarded stage success exits differ")
    if len(token) != 8 or slot_at % 4 or slot_at < journal_data or slot_at + 8 > journal_header:
        raise RuntimeError("journal slot geometry differs")
    for address in (journal_header, journal_data, journal_data + INNER_AT + 52):
        direct = f"=0x{address:08x}" in stage
        compact_header = (address == journal_header and
                          stage.count("header_fingerprint_next:") == 1 and
                          stage.count("header_fingerprint_bytes:") == 1 and
                          f".word 0x{address:08x}," in stage)
        if not (direct or compact_header):
            raise RuntimeError("stage does not pin journal header and immutable data")
    guard_anchor = "    /* A completed stage is a no-op."
    if (stage.count(guard_anchor) != 1 or stage.count("    blx r4") != 1 or
            stage.index("    blx r4") < stage.index(guard_anchor)):
        raise RuntimeError("stage write does not follow the slot guard anchor")
    stage = stage.replace(guard_anchor,
                          slot_sequence_preflight_asm(slot_at, token,
                              journal_digest, journal_data, journal_header,
                              stage_count) + guard_anchor)
    stage = stage.replace(success, "    b slot_entry")
    word0 = int.from_bytes(token[:4], "little")
    word1 = int.from_bytes(token[4:], "little")
    # The stage has already checked the OS, all required Archive headers and
    # immutable spans, and the exact 256-byte stage readback. This continuation
    # validates the two mutable journal words before writing either one.
    stage += f"""
.align 2
slot_entry:
    ldr r3,=0x{slot_at:08x}
    ldr r0,[r3]
    ldr r1,=0x{word0:08x}
    cmp r0,r1
    beq slot_first_valid
    ldr r2,=0xffffffff
    cmp r0,r2
    bne slot_invalid
slot_first_valid:
    ldr r12,[r3,#4]
    ldr r2,=0x{word1:08x}
    cmp r12,r2
    beq slot_second_valid
    ldr r2,=0xffffffff
    cmp r12,r2
    bne slot_invalid
slot_second_valid:
    ldr r2,=0xffffffff
    cmp r0,r2
    bne slot_maybe_second
    cmp r12,r2
    bne slot_invalid
    sub sp,#8
    str r1,[sp]
    mov r0,r3
    mov r1,sp
    movs r2,#4
    ldr r4,=0x001038a9
    blx r4
    add sp,#8
    cbz r0,slot_write_failed
    ldr r3,=0x{slot_at:08x}
    ldr r0,[r3]
    ldr r1,=0x{word0:08x}
    cmp r0,r1
    bne slot_write_failed
slot_maybe_second:
    ldr r3,=0x{slot_at:08x}
    ldr r0,[r3,#4]
    ldr r1,=0x{word1:08x}
    cmp r0,r1
    beq slot_done
    ldr r2,=0xffffffff
    cmp r0,r2
    bne slot_invalid
    sub sp,#8
    str r1,[sp]
    add r0,r3,#4
    mov r1,sp
    movs r2,#4
    ldr r4,=0x001038a9
    blx r4
    add sp,#8
    cbz r0,slot_write_failed
    ldr r3,=0x{slot_at:08x}
    ldr r0,[r3,#4]
    ldr r1,=0x{word1:08x}
    cmp r0,r1
    bne slot_write_failed
    movs r0,#85
    pop {{r4,pc}}
slot_done:
    movs r0,#87
    pop {{r4,pc}}
slot_invalid:
    movs r0,#91
    pop {{r4,pc}}
slot_write_failed:
    movs r0,#95
    pop {{r4,pc}}
.ltorg
"""
    asm = output / "single-entry-stage.S"
    asm.write_text(stage, encoding="utf-8")
    payload, _ = compile_payload(asm, output / "single-entry-build")
    return payload


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source flash differs")
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="journal-single-entry-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    baseline, manifest, journal_data, _, digest, targets = setup(
        output, source, hook_data, hook_header, sender, cli, bundle)
    if len(targets) != 43 or binding(manifest, hook_data, hook_header)[0] != digest:
        raise RuntimeError("journal binding differs")
    journal, = (item for item in entries(baseline)
                if item.name == "EVJOUR" and item.status == 255)
    model_head = model_header(baseline[16 + journal.header:16 + journal.header + 44])
    progress, state = action(inner(baseline, journal_data), model_head,
                             manifest, hook_data, hook_header, baseline)
    if (progress.completed, state) != (0, "erased"):
        raise RuntimeError("stage zero initial state differs")
    row = manifest["stages"][0]
    stage_source = Path(row["source"])
    if sha(stage_source.read_bytes()) != row["source_sha256"]:
        raise RuntimeError("stage source fingerprint differs")
    address, wanted = targets[0]
    expected = bytearray(baseline)
    expected[16 + address:16 + address + len(wanted)] = wanted
    token = _token(digest, 0)
    journal_header = baseline[16 + journal.header:16 + journal.header + 44]
    record = bytes(expected[16 + journal.data:16 + journal.data + journal.length])
    at = journal.data + INNER_AT + SLOTS_AT
    if record[INNER_AT + SLOTS_AT:INNER_AT + SLOTS_AT + 8] != b"\xff" * 8:
        raise RuntimeError("slot zero target differs")
    payload = combined_payload(output, stage_source, at, token,
                               journal.header, journal.data, digest)
    expected[16 + at:16 + at + 8] = token
    loader = (ROOT / "loader/template.py").read_text("utf-8")
    program = output / "COMBO.py"
    program.write_text("# Disposable emulator single-entry stage and slot control.\n" +
                       loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                       encoding="ascii")
    flash = output / "working.flash"
    flash.write_bytes(baseline)
    state_file = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "COMBO", str(state_file))
    if flash.read_bytes()[PERSISTENT] != baseline[PERSISTENT]:
        raise RuntimeError("transfer changed persistent flash")
    screen = output / "run.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state_file),
                 "--keys", KEYS, "--max-cycles", "900000000",
                 "--screenshot", str(screen))
    actual = flash.read_bytes()
    progress, state = action(inner(actual, journal_data), model_head,
                             manifest, hook_data, hook_header, actual)
    initial_screen_sha = hashlib.sha256(screen.read_bytes()).hexdigest()
    if ("resets: 0 " not in report or actual[PERSISTENT] != expected[PERSISTENT] or
            actual[SIGNED] != source[SIGNED] or
            initial_screen_sha != EXPECTED_SCREENS["initial"] or
            (progress.completed, state) != (1, "erased")):
        raise RuntimeError("single-entry guest stage or slot differs")
    controls = {}
    for label, before, after in (
        ("stage_prefix", bytes(baseline[:16 + address]) + wanted[:4] +
         bytes(baseline[16 + address + 4:]), bytes(expected)),
        ("torn_slot", bytes(expected[:16 + at + 4]) + b"\xff" * 4 +
         bytes(expected[16 + at + 8:]), bytes(expected)),
        ("duplicate", bytes(expected), bytes(expected)),
        ("wrong_token", bytes(expected[:16 + at]) +
         bytes((expected[16 + at] ^ 1,)) + bytes(expected[16 + at + 1:16 + at + 4]) +
         b"\xff" * 4 + bytes(expected[16 + at + 8:]), None),
    ):
        if after is None:
            after = before
        case_flash = output / f"{label}.flash"
        case_flash.write_bytes(before)
        case_state = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(case_flash), str(program), "COMBO", str(case_state))
        if case_flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError(f"{label}: transfer changed persistent flash")
        case_screen = output / f"{label}.png"
        case_report = run(output / f"{label}-run.txt", str(cli), "run",
                          str(bundle), "--flash-file", str(case_flash),
                          "--load-state", str(case_state), "--keys", KEYS,
                          "--max-cycles", "900000000",
                          "--screenshot", str(case_screen))
        case_actual = case_flash.read_bytes()
        case_screen_sha = hashlib.sha256(case_screen.read_bytes()).hexdigest()
        if ("resets: 0 " not in case_report or
                case_actual[PERSISTENT] != after[PERSISTENT] or
                case_actual[SIGNED] != source[SIGNED] or
                case_screen_sha != EXPECTED_SCREENS[label]):
            raise RuntimeError(f"{label}: resume/refusal changed unexpected flash")
        controls[label] = case_screen_sha
    result = {"scope": "single native entry stage plus EVJOUR slot; emulator only",
              "output": str(output), "stage_count": 1, "guest_resets": 0,
              "exact_persistent_deltas": True, "signed_unchanged": True,
              "payload_bytes": len(payload), "program_bytes": program.stat().st_size,
              "screen_sha256": initial_screen_sha,
              "control_screen_sha256": controls}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
