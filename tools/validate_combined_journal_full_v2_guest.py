"""Run all combined stages and EVJOUR v2 writes in a disposable emulator guest.

The host builds and checks each guarded program. The guest writes the Archive
record, 42 hook stages, 42 ordinary slots, terminal intent, and final magic.
No physical calculator or sibling emulator source is changed.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_checkpoint_journal import _token, action, binding, read as read_journal, SLOTS_AT
from build_combined_journal_terminal_guest import build as build_terminal
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import INNER_AT, directory
from validate_combined_journal_first_guest import guest_stage
from validate_combined_journal_slot_guest import build_writer, guest_run
from validate_combined_journal_terminal_guest import cold, exact, run_terminal, setup
from validate_combined_journal_two_stage_resume_guest import (
    PERSISTENT, SIGNED, assert_partial_home, expect_one_span, inner, model_header,
)


INTERRUPT_STAGE = 20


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
    output = Path(tempfile.mkdtemp(prefix="journal-full-v2-guest-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    baseline, manifest, journal_data, journal_header, digest, targets = setup(
        output, source, data, header, sender, cli, bundle)
    if len(targets) != 43 or binding(manifest, data, header)[0] != digest:
        raise RuntimeError("v2 manifest or stage count differs")
    journal, = (item for item in entries(baseline)
                if item.name == "EVJOUR" and item.status == 255)
    if (journal.data, journal.header, journal.length) != (journal_data, journal_header, 1064):
        raise RuntimeError("guest-created EVJOUR location differs")
    journal_head = baseline[16 + journal.header:16 + journal.header + 44]
    model_head = model_header(journal_head)
    flash = output / "working.flash"
    flash.write_bytes(baseline)
    expected = bytearray(baseline)
    slot_screens = {}
    for index, (address, wanted) in enumerate(targets[:42]):
        before = flash.read_bytes()
        progress, state = action(inner(before, journal_data), model_head,
                                 manifest, data, header, before)
        if (progress.completed, progress.pending, state) != (index, "erased", "erased"):
            raise RuntimeError(f"stage {index}: journal or target preflight differs")
        stage = manifest["stages"][index]
        program = Path(stage["program"])
        if sha(program.read_bytes()) != stage["program_sha256"]:
            raise RuntimeError(f"stage {index}: generated program hash differs")
        guest_stage(output, f"stage-{index:02d}", before, flash, program,
                    address, wanted, cli, sender, bundle)
        after = flash.read_bytes()
        expect_one_span(before, after, address, wanted, f"stage {index}")
        expected[16 + address:16 + address + len(wanted)] = wanted
        progress, state = action(inner(after, journal_data), model_head,
                                 manifest, data, header, after)
        if (progress.completed, state) != (index, "complete"):
            raise RuntimeError(f"stage {index}: uncommitted completion not recognized")
        if index == INTERRUPT_STAGE:
            resumed, _ = cold(output, "interrupted-cold", after, cli, bundle, home=False)
            flash.write_bytes(resumed)
            assert_partial_home(cli, bundle, flash, output / "interrupted-cold.state")
            after = flash.read_bytes()
            progress, state = action(inner(after, journal_data), model_head,
                                     manifest, data, header, after)
            if (progress.completed, state) != (index, "complete"):
                raise RuntimeError("interrupted stage was not recovered without replay")
        token = _token(digest, index)
        record = after[16 + journal.data:16 + journal.data + journal.length]
        writer = build_writer(output, f"J{index:02d}", journal.header,
                              record, journal_head, address, wanted, token,
                              slot_index=index)
        committed, _, screen = guest_run(output, f"slot-{index:02d}", after,
                                         writer, sender, cli, bundle)
        slot_at = journal.data + INNER_AT + SLOTS_AT + 8 * index
        expect_one_span(after, committed, slot_at, token, f"slot {index}")
        expected[16 + slot_at:16 + slot_at + 8] = token
        if read_journal(inner(committed, journal_data), model_head,
                        manifest, data, header).completed != index + 1:
            raise RuntimeError(f"slot {index}: journal did not advance")
        slot_screens[str(index)] = sha(screen.read_bytes())
        flash.write_bytes(committed)
        print("COMMITTED", index + 1, "of 43", flush=True)
    preterminal = flash.read_bytes()
    progress, state = action(inner(preterminal, journal_data), model_head,
                             manifest, data, header, preterminal)
    if (progress.completed, progress.pending, state) != (42, "terminal-erased", "erased"):
        raise RuntimeError("preterminal journal or header differs")
    full = build_terminal(output, "TFULL", preterminal, manifest, data, header)
    first = build_terminal(output, "TSTOP0", preterminal, manifest, data, header, stop=1)
    second = build_terminal(output, "TSTOP1", preterminal, manifest, data, header, stop=2)
    token = _token(digest, 42)
    slot_at = journal.data + INNER_AT + SLOTS_AT + 8 * 42
    word0, report0, screen0 = run_terminal(output, "terminal-word0", preterminal,
                                           Path(first["program"]), sender, cli, bundle)
    if "resets: 0 " not in report0:
        raise RuntimeError("terminal word0 reset")
    exact(preterminal, word0, slot_at, token[:4], "terminal word0")
    expected[16 + slot_at:16 + slot_at + 4] = token[:4]
    word1, report1, screen1 = run_terminal(output, "terminal-word1", word0,
                                           Path(second["program"]), sender, cli, bundle)
    if "resets: 0 " not in report1:
        raise RuntimeError("terminal word1 reset")
    exact(word0, word1, slot_at + 4, token[4:], "terminal word1")
    expected[16 + slot_at + 4:16 + slot_at + 8] = token[4:]
    intent, _ = cold(output, "terminal-intent-cold", word1, cli, bundle, home=False)
    progress, state = action(inner(intent, journal_data), model_head,
                             manifest, data, header, intent)
    if (progress.completed, progress.pending, state) != (42, "terminal-intent", "erased"):
        raise RuntimeError("terminal intent was not recovered after cold boot")
    activated, report2, screen2 = run_terminal(output, "terminal-activate", intent,
                                               Path(full["program"]), sender, cli, bundle)
    if "resets: 0 " not in report2:
        raise RuntimeError("terminal activation reset")
    magic_at, magic = targets[42]
    exact(intent, activated, magic_at, magic, "terminal magic")
    expected[16 + magic_at:16 + magic_at + 4] = magic
    progress, state = action(inner(activated, journal_data), model_head,
                             manifest, data, header, activated)
    if (progress.completed, progress.pending, state) != (43, "done", "done"):
        raise RuntimeError("terminal activation did not complete journal")
    if activated[PERSISTENT] != expected[PERSISTENT] or activated[SIGNED] != source[SIGNED]:
        raise RuntimeError("full sequence differs from exact persistent writes")
    finished, final_screen = cold(output, "completed-cold", activated, cli, bundle, home=True)
    flash.write_bytes(finished)
    directory(output, "completed", cli, bundle, flash,
              output / "completed-cold.state")
    result = {"scope": "43 guest hook stages and v2 journal intents; emulator only",
              "output": str(output), "pre_stage_source": "guest-created and finalized EVJOUR",
              "stages_0_to_41_guest_run_once": True, "slots_0_to_41_guest_committed": True,
              "interrupted_stage": INTERRUPT_STAGE,
              "interrupted_stage_committed_without_rerun": True,
              "terminal_word0_word1_magic_guest_written": True,
              "exact_persistent_deltas": True, "signed_unchanged": True,
              "final_cold_home_and_evjour_directory": True,
              "screens": {"word0": sha(screen0.read_bytes()),
                          "word1": sha(screen1.read_bytes()),
                          "activation": sha(screen2.read_bytes()),
                          "cold_home": sha(final_screen.read_bytes())},
              "slot_screen_sha256": slot_screens}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
