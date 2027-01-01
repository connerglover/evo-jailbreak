"""Run two guarded stage-plus-journal entries on one disposable guest flash.

The programs are separate RAM variables. This checks a bounded, resumable
two-stage install; it does not claim an on-calculator sequence controller.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal
from build_combined_checkpoint_journal import SLOTS_AT, _token, action, binding
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import INNER_AT
from validate_combined_journal_single_entry_guest import combined_payload
from validate_combined_journal_terminal_guest import setup
from validate_combined_journal_two_stage_resume_guest import (
    PERSISTENT, SIGNED, inner, model_header,
)

EXPECTED_SCREENS = {
    "stage-0-bad-slot-before": "bde886e944bc94774a7644755f80b633a4d549bec815ddfb570d9dbd8d069a89",  # NATIVE 45
    "stage-1-bad-slot-before": "0ace72d5eaf6ec62bec99c19bdf89fcbd17cb3ae61d967718857d7a25a490f7c",  # NATIVE 45
    "stage-0-future-slot": "bde886e944bc94774a7644755f80b633a4d549bec815ddfb570d9dbd8d069a89",  # NATIVE 45
    "stage-1-missing-prior": "0ace72d5eaf6ec62bec99c19bdf89fcbd17cb3ae61d967718857d7a25a490f7c",  # NATIVE 45
    "stage-1-corrupt-prior": "0ace72d5eaf6ec62bec99c19bdf89fcbd17cb3ae61d967718857d7a25a490f7c",  # NATIVE 45
    "stage-1-future-slot": "0ace72d5eaf6ec62bec99c19bdf89fcbd17cb3ae61d967718857d7a25a490f7c",  # NATIVE 45
    "stage-0": "c6049391dffa2c552d4f4912a3cd8b355dc52c8b162139bea3472aaeee8f7175",  # NATIVE 42
    "stage-1": "d533dfc8161c688402cb052cbf7609b4640e0ef70fe3d5724633c18cc13a8e4c",  # NATIVE 42
    "stage1_prefix": "d533dfc8161c688402cb052cbf7609b4640e0ef70fe3d5724633c18cc13a8e4c",  # NATIVE 42
    "stage1_slot_word0": "d533dfc8161c688402cb052cbf7609b4640e0ef70fe3d5724633c18cc13a8e4c",  # NATIVE 42
    "stage1_duplicate": "9e34b688d9d1b07fc2c1ac0d925d90c13fe697be6d19195a927d5195f42ad7a4",  # NATIVE 43
    "stage1_bad_token": "0ace72d5eaf6ec62bec99c19bdf89fcbd17cb3ae61d967718857d7a25a490f7c",  # NATIVE 45
}


def guest_call(output: Path, label: str, before: bytes, program: Path,
               sender: Path, cli: Path, bundle: Path,
               flash_path: Path | None = None) -> tuple[bytes, str, str]:
    flash = flash_path or output / f"{label}.flash"
    flash.write_bytes(before)
    state = output / f"{label}-sent.state"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(program), program.stem, str(state))
    if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
        raise RuntimeError(f"{label}: transfer changed persistent flash")
    screen = output / f"{label}.png"
    report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "900000000",
                 "--screenshot", str(screen))
    return flash.read_bytes(), report, hashlib.sha256(screen.read_bytes()).hexdigest()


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
    output = Path(tempfile.mkdtemp(prefix="journal-two-single-entries-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    baseline, manifest, journal_data, _, digest, targets = setup(
        output, source, data, header, sender, cli, bundle)
    if len(targets) != 43 or binding(manifest, data, header)[0] != digest:
        raise RuntimeError("journal binding differs")
    journal, = (item for item in entries(baseline)
                if item.name == "EVJOUR" and item.status == 255)
    journal_head = model_header(baseline[16 + journal.header:16 + journal.header + 44])
    loader = (ROOT / "loader/template.py").read_text("utf-8")
    if loader.count("__PAYLOAD_BYTES__") != 1:
        raise RuntimeError("loader layout differs")
    current = baseline
    summaries = []
    bad_before_screens = {}
    sequence_refusals = {}
    stage1_start = None
    for index in (0, 1):
        progress, state = action(inner(current, journal_data), journal_head,
                                 manifest, data, header, current)
        if (progress.completed, state) != (index, "erased"):
            raise RuntimeError(f"stage {index}: starting progress differs")
        row = manifest["stages"][index]
        stage_source = Path(row["source"])
        if sha(stage_source.read_bytes()) != row["source_sha256"]:
            raise RuntimeError(f"stage {index}: source fingerprint differs")
        address, wanted = targets[index]
        token = _token(digest, index)
        slot_at = journal_data + INNER_AT + SLOTS_AT + 8 * index
        if current[16 + slot_at:16 + slot_at + 8] != b"\xff" * 8:
            raise RuntimeError(f"stage {index}: slot is not erased")
        build_dir = output / f"combined-{index}"
        build_dir.mkdir()
        payload = combined_payload(build_dir, stage_source, slot_at, token,
                                   journal.header, journal_data, digest)
        program = output / f"COMB{index}.py"
        program.write_text("# Disposable emulator stage-plus-slot entry.\n" +
                           loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                           encoding="ascii")
        bad_before = bytearray(current)
        bad_before[16 + slot_at] = token[0] ^ 1
        refused, bad_report, bad_screen = guest_call(
            output, f"stage-{index}-bad-slot-before", bytes(bad_before),
            program, sender, cli, bundle)
        if ("resets: 0 " not in bad_report or
                refused[PERSISTENT] != bytes(bad_before)[PERSISTENT] or
                refused[SIGNED] != source[SIGNED] or
                bad_screen != EXPECTED_SCREENS[f"stage-{index}-bad-slot-before"]):
            raise RuntimeError(f"stage {index}: corrupt slot wrote before refusal")
        bad_before_screens[str(index)] = bad_screen
        ordered_cases = []
        if index == 0:
            future = bytearray(current)
            future[16 + slot_at + 8] = 0
            ordered_cases.append(("stage-0-future-slot", bytes(future)))
        else:
            previous_at = slot_at - 8
            missing = bytearray(current)
            missing[16 + previous_at:16 + previous_at + 8] = b"\xff" * 8
            ordered_cases.append(("stage-1-missing-prior", bytes(missing)))
            corrupt = bytearray(current)
            corrupt[16 + previous_at] ^= 1
            ordered_cases.append(("stage-1-corrupt-prior", bytes(corrupt)))
            future = bytearray(current)
            future[16 + slot_at + 8] = 0
            ordered_cases.append(("stage-1-future-slot", bytes(future)))
        for label, prior_or_future in ordered_cases:
            refused, refusal_report, refusal_screen = guest_call(
                output, label, prior_or_future, program, sender, cli, bundle)
            if ("resets: 0 " not in refusal_report or
                    refused[PERSISTENT] != prior_or_future[PERSISTENT] or
                    refused[SIGNED] != source[SIGNED] or
                    refusal_screen != EXPECTED_SCREENS[label]):
                raise RuntimeError(f"{label}: out-of-order slot wrote flash")
            sequence_refusals[label] = refusal_screen
        expected = bytearray(current)
        expected[16 + address:16 + address + len(wanted)] = wanted
        expected[16 + slot_at:16 + slot_at + 8] = token
        label = f"stage-{index}"
        after, report, screen_sha = guest_call(output, label,
                                               current, program, sender, cli,
                                               bundle, output / "working.flash")
        progress, state = action(inner(after, journal_data), journal_head,
                                 manifest, data, header, after)
        if ("resets: 0 " not in report or after[PERSISTENT] != expected[PERSISTENT] or
                after[SIGNED] != source[SIGNED] or
                (progress.completed, state) != (index + 1, "erased") or
                screen_sha != EXPECTED_SCREENS[label]):
            raise RuntimeError(f"stage {index}: combined guest checkpoint differs")
        summaries.append({"index": index, "program_bytes": program.stat().st_size,
                          "payload_bytes": len(payload), "screen_sha256": screen_sha})
        if index == 0:
            stage1_start = after
        current = after
    assert stage1_start is not None
    address, wanted = targets[1]
    token = _token(digest, 1)
    slot_at = journal_data + INNER_AT + SLOTS_AT + 8
    expected_final = current
    controls = {}
    for label, before, expected in (
        ("stage1_prefix", stage1_start[:16 + address] + wanted[:4] +
         stage1_start[16 + address + 4:], expected_final),
        ("stage1_slot_word0", expected_final[:16 + slot_at + 4] +
         b"\xff" * 4 + expected_final[16 + slot_at + 8:], expected_final),
        ("stage1_duplicate", expected_final, expected_final),
        ("stage1_bad_token", expected_final[:16 + slot_at] +
         bytes((token[0] ^ 1,)) + token[1:4] + b"\xff" * 4 +
         expected_final[16 + slot_at + 8:], None),
    ):
        if expected is None:
            expected = before
        after, report, screen_sha = guest_call(output, label, before,
                                               output / "COMB1.py", sender,
                                               cli, bundle)
        if ("resets: 0 " not in report or after[PERSISTENT] != expected[PERSISTENT] or
                after[SIGNED] != source[SIGNED] or
                screen_sha != EXPECTED_SCREENS[label]):
            raise RuntimeError(f"{label}: resume/refusal changed flash")
        if label != "stage1_bad_token":
            progress, state = action(inner(after, journal_data), journal_head,
                                     manifest, data, header, after)
            if (progress.completed, state) != (2, "erased"):
                raise RuntimeError(f"{label}: journal progress did not reach two")
        controls[label] = screen_sha
    result = {"scope": "two consecutive one-entry stage plus journal controls; emulator only",
              "output": str(output), "stages_committed": 2,
              "exact_persistent_deltas": True, "signed_unchanged": True,
              "guest_resets": 0, "stages": summaries,
              "bad_slot_before_stage_screens": bad_before_screens,
              "sequence_refusal_screens": sequence_refusals,
              "controls": controls}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
