"""Guest-run combined retirement on a host-seeded 41-stage prerequisite.

This deliberately does not execute combined stage 42: writing C magic before
the terminal journal token would reverse the crash-safe activation order.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import tempfile

from archive_checkpoint_scan import entries
from audit_combined_journal_stage_builds import special_payload
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_combined_checkpoint_journal import SLOTS_AT, _token, action, binding
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import INNER_AT
from validate_combined_journal_terminal_guest import setup
from validate_combined_journal_single_entry_guest import slot_sequence_preflight_asm
from validate_combined_journal_two_stage_resume_guest import (
    PERSISTENT, SIGNED, inner, model_header,
)

EXPECTED_PAYLOAD_SHA256 = "beaefe93aaa47f217af5e7ac707e4414cd08fa3ae32d08eee6216c0593c9229b"
EXPECTED_PROGRAM_SHA256 = "ca205f7045a59e1aecc275ae66ac0efe7e0174a781bd2071d0febacf801081f2"
EXPECTED_SCREENS = {
    "retire": "ec40c6573abc8d82ca276fc100bf18f15a5d34c483d75a0a655d11b2190520cc",
    "retired_status_slot_erased": "ec40c6573abc8d82ca276fc100bf18f15a5d34c483d75a0a655d11b2190520cc",
    "active_status_slot_word0": "ec40c6573abc8d82ca276fc100bf18f15a5d34c483d75a0a655d11b2190520cc",
    "active_status_slot_complete": "6582cead37f3b4583ee53b65200081ae5e5e75f4f720dec063a2a160954f0648",
    "slot_word0": "ec40c6573abc8d82ca276fc100bf18f15a5d34c483d75a0a655d11b2190520cc",
    "duplicate": "6582cead37f3b4583ee53b65200081ae5e5e75f4f720dec063a2a160954f0648",
    "bad_slot_before_retire": "1731a205fff18efdd06c81481eee2a178a18a0af753d0cd96d0bbcc95c057a6f",
    "bad_prior_slot": "1731a205fff18efdd06c81481eee2a178a18a0af753d0cd96d0bbcc95c057a6f",
    "future_slot_not_erased": "1731a205fff18efdd06c81481eee2a178a18a0af753d0cd96d0bbcc95c057a6f",
}


def guest_call(output: Path, label: str, before: bytes, program: Path,
               sender: Path, cli: Path, bundle: Path) -> tuple[bytes, str, str]:
    flash = output / f"{label}.flash"
    flash.write_bytes(before)
    state = output / f"{label}-sent.state"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(program), program.stem, str(state))
    if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
        raise RuntimeError(f"{label}: transfer wrote persistent flash")
    screen = output / f"{label}.png"
    report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "900000000",
                 "--screenshot", str(screen))
    return flash.read_bytes(), report, hashlib.sha256(screen.read_bytes()).hexdigest()


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned OS source differs")
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="journal-combined-retire-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    baseline, manifest, journal_data, _, digest, targets = setup(
        output, source, hook_data, hook_header, sender, cli, bundle)
    if len(targets) != 43 or binding(manifest, hook_data, hook_header)[0] != digest:
        raise RuntimeError("43-stage journal binding differs")
    journal, = (item for item in entries(baseline)
                if item.name == "EVJOUR" and item.status == 255)
    journal_head = model_header(baseline[16 + journal.header:16 + journal.header + 44])
    staged = bytearray(baseline)
    for index, (address, wanted) in enumerate(targets[:41]):
        at = 16 + address
        have = staged[at:at + len(wanted)]
        if any((old & new) != new for old, new in zip(have, wanted)):
            raise RuntimeError(f"host prerequisite {index} would set flash bits")
        staged[at:at + len(wanted)] = wanted
        slot = 16 + journal_data + INNER_AT + SLOTS_AT + 8 * index
        if staged[slot:slot + 8] != b"\xff" * 8:
            raise RuntimeError(f"host prerequisite slot {index} is occupied")
        staged[slot:slot + 8] = _token(digest, index)
    before = bytes(staged)
    (output / "HOST_SEEDED_STAGES_0_TO_40.flash").write_bytes(before)
    progress, state = action(inner(before, journal_data), journal_head,
                             manifest, hook_data, hook_header, before)
    if (progress.completed, progress.pending, state) != (41, "erased", "erased"):
        raise RuntimeError("host-seeded retirement starting state differs")

    stage = manifest["stages"][41]
    if stage["index"] != 41 or stage["label"] != "retire-old-GCFIXC":
        raise RuntimeError("retirement stage identity differs")
    stage_source = Path(stage["source"])
    if sha(stage_source.read_bytes()) != stage["source_sha256"]:
        raise RuntimeError("retirement source differs")
    slot_at = journal_data + INNER_AT + SLOTS_AT + 8 * 41
    token = _token(digest, 41)
    build_dir = output / "combined-41"
    build_dir.mkdir()
    special_payload(build_dir, 41, stage_source,
                    Path(manifest["stages"][0]["source"]),
                    slot_at, token, journal.header, journal_data, digest)
    # The static sweep adapter checks the slot only after retiring the old
    # hook. Insert a narrow slot-state gate before its old-status branch.
    unguarded = (build_dir / "single-entry-stage.S").read_text("utf-8")
    matches = re.findall(r"    ldr r0,=(0x[0-9a-f]+)\n    ldr r1,\[r0\]\n"
                         r"    uxtb r2,r1\n", unguarded)
    old, = (item for item in entries(before)
            if item.name == "GCFIXC" and item.status == 255)
    if len(matches) != 1 or int(matches[0], 16) != old.header + 4:
        raise RuntimeError("retirement status read shape differs")
    status_anchor = (f"    ldr r0,={matches[0]}\n    ldr r1,[r0]\n"
                     "    uxtb r2,r1\n")
    slot0 = journal_data + INNER_AT + SLOTS_AT
    prior_tokens = b"".join(_token(digest, index) for index in range(41))
    if before[16 + slot0:16 + slot_at] != prior_tokens:
        raise RuntimeError("host-seeded prior progress differs")
    quarantine = build_dir / "UNSAFE_UNGUARDED_INTERMEDIATE"
    quarantine.mkdir()
    for path in (build_dir / "single-entry-stage.S",
                 build_dir / "single-entry-build/payload.bin",
                 build_dir / "single-entry-build/payload.o"):
        if not path.is_file():
            raise RuntimeError(f"unguarded intermediate is missing: {path}")
        path.rename(quarantine / path.name)
    (quarantine / "DO_NOT_TRANSFER.txt").write_text(
        "UNSAFE stage 41 intermediate: it checks the journal slot AFTER "
        "retirement. This directory is only a byproduct of extracting the "
        "slot writer assembly. Transfer only the hash-pinned top-level "
        "COMB41.py produced from guarded-retirement.S.\n", encoding="ascii")
    guarded = unguarded.replace(
        status_anchor,
        slot_sequence_preflight_asm(slot_at, token, digest, journal_data,
                                    journal.header, invalid_label="wrong_layout") +
        status_anchor, 1)
    guard_at = guarded.find("slot_preflight_first_valid:")
    if guard_at < 0 or guard_at > guarded.index(status_anchor):
        raise RuntimeError("slot guard does not precede retirement status branch")
    guarded_source = build_dir / "guarded-retirement.S"
    guarded_source.write_text(guarded, encoding="utf-8")
    payload, _ = compile_payload(guarded_source, build_dir / "guarded-build")
    if sha(payload) != EXPECTED_PAYLOAD_SHA256:
        raise RuntimeError("guarded retirement native payload differs")
    loader = (ROOT / "loader/template.py").read_text("utf-8")
    if loader.count("__PAYLOAD_BYTES__") != 1:
        raise RuntimeError("native loader layout differs")
    program = output / "COMB41.py"
    program.write_text("# Disposable emulator retirement entry.\n" +
                       loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                       encoding="ascii")
    if sha(program.read_bytes()) != EXPECTED_PROGRAM_SHA256:
        raise RuntimeError("guarded retirement Python package differs")
    address, wanted = targets[41]
    expected = bytearray(before)
    expected[16 + address:16 + address + len(wanted)] = wanted
    expected[16 + slot_at:16 + slot_at + 8] = token
    after, report, screen = guest_call(output, "retire", before, program, sender, cli, bundle)
    progress, state = action(inner(after, journal_data), journal_head,
                             manifest, hook_data, hook_header, after)
    if ("resets: 0 " not in report or after[PERSISTENT] != expected[PERSISTENT] or
            after[SIGNED] != source[SIGNED] or
            (progress.completed, progress.pending, state) !=
            (42, "terminal-erased", "erased") or
            screen != EXPECTED_SCREENS["retire"]):
        raise RuntimeError("guest retirement or journal slot differs")

    controls = {}
    for label, control_before, control_expected in (
        ("retired_status_slot_erased", after[:16 + slot_at] + b"\xff" * 8 +
         after[16 + slot_at + 8:], after),
        ("active_status_slot_word0", before[:16 + slot_at] + token[:4] +
         b"\xff" * 4 + before[16 + slot_at + 8:], after),
        ("active_status_slot_complete", before[:16 + slot_at] + token +
         before[16 + slot_at + 8:], after),
        ("slot_word0", after[:16 + slot_at + 4] + b"\xff" * 4 +
         after[16 + slot_at + 8:], after),
        ("duplicate", after, after),
        ("bad_slot_before_retire", before[:16 + slot_at] +
         bytes((token[0] ^ 1,)) + token[1:4] + b"\xff" * 4 +
         before[16 + slot_at + 8:], None),
        ("bad_prior_slot", before[:16 + slot0] +
         bytes((prior_tokens[0] ^ 1,)) + prior_tokens[1:] +
         before[16 + slot_at:], None),
        ("future_slot_not_erased", before[:16 + slot_at + 8] +
         b"\xfe\xff\xff\xff" + before[16 + slot_at + 12:], None),
    ):
        if label in ("bad_slot_before_retire", "bad_prior_slot",
                     "future_slot_not_erased"):
            control_expected = control_before
        assert control_expected is not None
        observed, control_report, control_screen = guest_call(
            output, label, control_before, program, sender, cli, bundle)
        if ("resets: 0 " not in control_report or
                observed[PERSISTENT] != control_expected[PERSISTENT] or
                observed[SIGNED] != source[SIGNED] or
                control_screen != EXPECTED_SCREENS[label]):
            raise RuntimeError(f"{label}: exact control delta differs")
        controls[label] = control_screen

    # The combined magic entry would write the four magic bytes before token
    # 42. The journal model rejects exactly this interrupted state.
    unsafe = bytearray(after)
    magic_at, magic = targets[42]
    unsafe[16 + magic_at:16 + magic_at + len(magic)] = magic
    try:
        action(inner(unsafe, journal_data), journal_head,
               manifest, hook_data, hook_header, unsafe)
    except ValueError as exc:
        if str(exc) != "terminal header magic precedes intent token":
            raise
    else:
        raise RuntimeError("magic-before-intent state was accepted")

    result = {"scope": "host-seeded prerequisite, guest retirement only; emulator",
              "output": str(output), "host_seeded_stages": 41,
              "guest_stage": 41, "journal_progress": 42,
              "guest_resets": 0, "exact_persistent_deltas": True,
              "signed_unchanged": True, "payload_bytes": len(payload),
              "program_bytes": program.stat().st_size,
              "retire_screen_sha256": screen,
              "control_screen_sha256": controls,
              "bad_slot_before_retire_keeps_old_hook": True,
              "prior_and_future_slot_guarded": True,
              "unguarded_intermediate_quarantined": True,
              "combined_magic_unsafe_order": True}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
