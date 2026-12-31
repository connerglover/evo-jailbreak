"""Attempt all 43 combined-hook stages with guest EVJOUR slot commits.

The starting flash is reconstructed from pinned source and a guest-created,
byte-identical journal record. Every stage and slot write runs in a disposable
emulator guest. No physical USB port or sibling emulator source is touched.
The first pinned run stopped at final slot 42 after the new hook activated;
see docs/COMBINED_JOURNAL_FULL_GUEST_BOUNDARY.md before rerunning this control.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_checkpoint_journal_v1 import SLOTS_AT, action, binding, read as read_journal
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import run
from validate_combined_hook_install_guest import HOOK, expected_write, sha
from validate_combined_journal_archive_guest import INNER_AT, directory
from validate_combined_journal_first_guest import guest_stage
from validate_combined_journal_slot_guest import build_writer, guest_run
from validate_combined_journal_two_stage_resume_guest import (
    PRIOR, PERSISTENT, SIGNED, assert_partial_home, expect_one_span,
    inner, model_header, result_art,
)
from validate_evop_home18_persistent_guest import assert_home


INTERRUPT_STAGE = 20
SUCCESS_SCREEN = ROOT / ".build/journal-slot-guest-hnh0y740/resume.png"


def reconstruct(source: bytes, manifest: dict, data: bytes, header: bytes,
                prior_final: bytes) -> tuple[bytes, object, bytes]:
    journal, = (item for item in entries(prior_final)
                if item.name == "EVJOUR" and item.status == 255)
    record = prior_final[16 + journal.data:16 + journal.header + 44]
    if journal.length != 1064 or len(record) != journal.length + 44:
        raise RuntimeError("prior guest-created EVJOUR differs")
    baseline = bytearray(source)
    baseline[16 + journal.data:16 + journal.header + 44] = record
    expected = bytearray(baseline)
    start = int(manifest["new_data_vma"], 16)
    for stage in manifest["stages"]:
        address = int(stage["target_vma"], 16)
        wanted = expected_write(stage, data, header, start)
        expected[16 + address:16 + address + len(wanted)] = wanted
    if (expected[PERSISTENT] != prior_final[PERSISTENT] or
            baseline[SIGNED] != source[SIGNED]):
        raise RuntimeError("reconstructed source does not match guest persistent evidence")
    return bytes(baseline), journal, record


def cold(output: Path, label: str, flash: Path, cli: Path, bundle: Path,
         *, partial: bool) -> None:
    before = flash.read_bytes()
    state = output / f"{label}.state"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--max-cycles", "700000000",
                 "--save-state", str(state))
    if "resets: 0 " not in report or flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
        raise RuntimeError(f"{label}: cold boot changed persistent flash")
    if partial:
        assert_partial_home(cli, bundle, flash, state)
    else:
        assert_home(cli, bundle, flash, state)


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source flash differs")
    manifest = json.loads((PRIOR / "stages/manifest.json").read_text("utf-8"))
    data = (HOOK / "GCFIXC.data.bin").read_bytes()
    header = (HOOK / "GCFIXC.header.bin").read_bytes()
    prior_final = (PRIOR / "working.flash").read_bytes()
    baseline, journal, journal_record = reconstruct(source, manifest, data,
                                                     header, prior_final)
    digest, targets = binding(manifest, data, header)
    if len(targets) != 43:
        raise RuntimeError("combined stage count differs")
    journal_header = baseline[16 + journal.header:16 + journal.header + 44]
    if read_journal(inner(baseline, journal.data), model_header(journal_header),
                    manifest, data, header).completed != 0:
        raise RuntimeError("starting journal is not erased")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="journal-full-guest-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    flash = output / "working.flash"
    flash.write_bytes(baseline)
    execution_count = [0] * len(targets)
    expected_success = result_art(SUCCESS_SCREEN)
    for index, (address, wanted) in enumerate(targets):
        before = flash.read_bytes()
        progress, state = action(inner(before, journal.data), model_header(journal_header),
                                 manifest, data, header, before)
        if (progress.completed, progress.pending, state) != (index, "erased", "erased"):
            raise RuntimeError(f"stage {index}: starting journal or target differs")
        stage = manifest["stages"][index]
        program = Path(stage["program"])
        if sha(program.read_bytes()) != stage["program_sha256"]:
            raise RuntimeError(f"stage {index}: executable SHA-256 differs")
        guest_stage(output, f"stage-{index:02d}", before, flash, program, address,
                    wanted, cli, sender, bundle)
        execution_count[index] += 1
        after = flash.read_bytes()
        expect_one_span(before, after, address, wanted, f"stage {index}")
        progress, state = action(inner(after, journal.data), model_header(journal_header),
                                 manifest, data, header, after)
        if (progress.completed, state) != (index, "complete"):
            raise RuntimeError(f"stage {index}: completed target not recognized")
        if index == INTERRUPT_STAGE:
            cold(output, "interrupted-cold", flash, cli, bundle, partial=True)
            after = flash.read_bytes()
            progress, state = action(inner(after, journal.data), model_header(journal_header),
                                     manifest, data, header, after)
            if (progress.completed, state) != (index, "complete"):
                raise RuntimeError("restart did not recognize complete uncommitted stage")
        token = hashlib.sha256(b"EVJRNL1\0" + digest + struct.pack("<I", index)).digest()[:8]
        record_data = after[16 + journal.data:16 + journal.data + journal.length]
        writer = build_writer(output, f"J{index:02d}", journal.header,
                              record_data, journal_header, address, wanted, token,
                              slot_index=index)
        committed, _, screen = guest_run(output, f"slot-{index:02d}", after,
                                         writer, sender, cli, bundle)
        slot = journal.data + INNER_AT + SLOTS_AT + 8 * index
        expect_one_span(after, committed, slot, token, f"slot {index}")
        if result_art(screen) != expected_success:
            raise RuntimeError(f"slot {index}: guest did not report JSTEP 42")
        flash.write_bytes(committed)
        progress = read_journal(inner(committed, journal.data),
                                model_header(journal_header), manifest, data, header)
        if ((progress.completed, progress.pending) !=
                (index + 1, "done" if index + 1 == len(targets) else "erased")):
            raise RuntimeError(f"slot {index}: journal progress differs")
        print("COMMITTED", index + 1, "of", len(targets), flush=True)
    final = flash.read_bytes()
    progress, state = action(inner(final, journal.data), model_header(journal_header),
                             manifest, data, header, final)
    hooks = [item for item in entries(final)
             if item.name == "GCFIXC" and item.status == 255]
    if (progress.completed != 43 or progress.pending != "done" or state != "done" or
            len(hooks) != 1 or hooks[0].length != len(data) or
            execution_count != [1] * 43 or final[SIGNED] != source[SIGNED]):
        raise RuntimeError("final hook, journal, execution count or signed bytes differ")
    expected_final = bytearray(prior_final)
    for index in range(43):
        token = hashlib.sha256(b"EVJRNL1\0" + digest + struct.pack("<I", index)).digest()[:8]
        at = 16 + journal.data + INNER_AT + SLOTS_AT + 8 * index
        expected_final[at:at + 8] = token
    if final[PERSISTENT] != expected_final[PERSISTENT]:
        raise RuntimeError("full sequence changed persistent bytes outside hook and slots")
    cold(output, "completed-cold", flash, cli, bundle, partial=False)
    directory(output, "completed", cli, bundle, flash,
              output / "completed-cold.state")
    result = {"scope": "43 guest hook stages with 43 guest EVJOUR commits; emulator only",
              "output": str(output), "pre_stage_source": "host-reconstructed from pinned source + guest journal",
              "manifest_digest": digest.hex(), "stages_run_once": True,
              "interrupted_stage": INTERRUPT_STAGE,
              "interrupted_stage_completed_before_cold": True,
              "interrupted_stage_committed_without_rerun": True,
              "slots_committed": progress.completed,
              "stage_and_slot_exact_persistent_deltas": True,
              "final_persistent_matches_prior_hook_plus_slots": True,
              "cold_home_and_evjour_directory": True,
              "signed_unchanged": True}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
