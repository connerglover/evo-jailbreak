"""Exercise terminal EVJOUR intent before combined-hook activation in emulator.

The guest creates and finalizes a v2 journal. The first 42 hook outputs and
slots are then reconstructed on a fresh disposable copy; only the terminal
intent and magic are written by this trial's native guest programs.
"""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_checkpoint_journal import (_build_record, _token, action,
                                               binding, build_record, read as read_journal,
                                               SLOTS_AT)
from build_combined_hook_stages import build as build_stages
from build_segmented_app_installer import fnv1a, make_stage
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import (INNER_AT, build_writer,
                                                      os_record)
from validate_combined_journal_first_guest import guest_stage, immutable_layout
from validate_combined_journal_two_stage_resume_guest import (PERSISTENT, SIGNED,
                                                               inner, model_header)
from validate_evop_home18_persistent_guest import assert_home
from build_combined_journal_terminal_guest import build as build_terminal


def run_terminal(output: Path, label: str, source: bytes, program: Path,
                 sender: Path, cli: Path, bundle: Path) -> tuple[bytes, str, Path]:
    flash = output / f"{label}.flash"
    flash.write_bytes(source)
    state = output / f"{label}-sent.state"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(program), program.stem, str(state))
    if flash.read_bytes()[PERSISTENT] != source[PERSISTENT]:
        raise RuntimeError(f"{label}: transfer changed persistent flash")
    screen = output / f"{label}.png"
    report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    if after[SIGNED] != source[SIGNED]:
        raise RuntimeError(f"{label}: signed image changed")
    return after, report, screen


def exact(before: bytes, after: bytes, address: int, wanted: bytes,
          label: str) -> None:
    lo, hi = 16 + address, 16 + address + len(wanted)
    if (after[lo:hi] != wanted or
            before[PERSISTENT.start:lo] != after[PERSISTENT.start:lo] or
            before[hi:PERSISTENT.stop] != after[hi:PERSISTENT.stop] or
            any((old & new) != new for old, new in zip(before[lo:hi], after[lo:hi]))):
        raise RuntimeError(f"{label}: exact monotonic flash boundary differs")


def cold(output: Path, label: str, source: bytes, cli: Path,
         bundle: Path, *, home: bool) -> tuple[bytes, Path]:
    flash = output / f"{label}.flash"
    flash.write_bytes(source)
    state = output / f"{label}.state"
    screen = output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--max-cycles", "700000000",
                 "--save-state", str(state), "--screenshot", str(screen))
    after = flash.read_bytes()
    if "resets: 0 " not in report or after[PERSISTENT] != source[PERSISTENT]:
        raise RuntimeError(f"{label}: cold boot reset or persistent flash changed")
    if home:
        assert_home(cli, bundle, flash, state)
    return after, screen


def setup(output: Path, source: bytes, hook_data: bytes,
          hook_header: bytes, sender: Path, cli: Path, bundle: Path):
    count = sum(hook_data[offset:offset + 256] != b"\xff" * len(hook_data[offset:offset + 256])
                for offset in range(0, len(hook_data), 256)) + 3
    if count != 43:
        raise RuntimeError("terminal fixture stage count differs")
    blank_inner, inner_header = _build_record(b"\xff" * 32, count)
    blank_inner = bytearray(blank_inner)
    blank_inner[48:52] = b"\xff" * 4
    provisional, provisional_header = os_record(bytes(blank_inner), inner_header)
    flash = output / "journal-setup.flash"
    shutil.copyfile(SOURCE, flash)
    writer = build_writer(output, provisional, provisional_header)
    state = output / "journal-send.state"
    run(output / "journal-send.txt", str(sender), str(bundle), str(flash),
        str(writer), "JWRITE", str(state))
    if flash.read_bytes()[PERSISTENT] != source[PERSISTENT]:
        raise RuntimeError("journal transfer changed persistent flash")
    report = run(output / "journal-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(output / "journal.png"))
    appended = flash.read_bytes()
    free = entries(source)[-1].data - 44
    journal_data = free - len(provisional)
    expected = bytearray(source)
    expected[16 + journal_data:16 + free] = provisional
    expected[16 + free:16 + free + 44] = provisional_header
    if "resets: 0 " not in report or appended[PERSISTENT] != expected[PERSISTENT]:
        raise RuntimeError("guest did not append exact v2 journal")
    layout = immutable_layout(appended, journal_data)
    preliminary = build_stages(output / "provisional-stages", appended,
                               hook_data, hook_header, layout)
    digest, _ = binding(preliminary, hook_data, hook_header)
    final_inner, final_model_header = build_record(preliminary, hook_data, hook_header)
    final_data, final_header = os_record(final_inner, final_model_header)
    if (digest != final_inner[16:48] or final_header != provisional_header or
            provisional[INNER_AT + 16:INNER_AT + 52] != b"\xff" * 36):
        raise RuntimeError("two-pass journal window differs")
    finalizer_dir = output / "finalizer"
    finalizer_dir.mkdir()
    old_raw = appended[16 + layout.old_data:16 + layout.old_header + 44]
    fin = make_stage(finalizer_dir, 0, "journal-finalize",
                     journal_data + INNER_AT + 16, final_inner[16:52],
                     required_headers=layout.required_headers,
                     required_spans=((layout.old_data, len(old_raw), fnv1a(old_raw)),
                                     *layout.required_spans))
    guest_stage(output, "journal-finalize", appended, flash,
                Path(fin["program"]), journal_data + INNER_AT + 16,
                final_inner[16:52], cli, sender, bundle)
    finalized = flash.read_bytes()
    if finalized[16 + journal_data:16 + journal_data + len(final_data)] != final_data:
        raise RuntimeError("journal finalization differs")
    final_layout = replace(layout, source_sha256=sha(finalized))
    manifest = build_stages(output / "stages", finalized,
                            hook_data, hook_header, final_layout)
    new_digest, targets = binding(manifest, hook_data, hook_header)
    if (new_digest != digest or
            [(row["target_vma"], row["program_sha256"])
             for row in manifest["stages"]] !=
            [(row["target_vma"], row["program_sha256"])
             for row in preliminary["stages"]]):
        raise RuntimeError("two-pass stage binding or executable changed")
    return finalized, manifest, journal_data, free, digest, targets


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
    output = Path(tempfile.mkdtemp(prefix="journal-terminal-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    finalized, manifest, journal_data, journal_header, digest, targets = setup(
        output, source, hook_data, hook_header, sender, cli, bundle)
    staged = bytearray(finalized)
    for index, (address, wanted) in enumerate(targets[:42]):
        at = 16 + address
        if any((old & new) != new for old, new in zip(staged[at:at + len(wanted)], wanted)):
            raise RuntimeError(f"stage {index} would set flash bits")
        staged[at:at + len(wanted)] = wanted
        token = _token(digest, index)
        slot = 16 + journal_data + INNER_AT + SLOTS_AT + 8 * index
        if staged[slot:slot + 8] != b"\xff" * 8:
            raise RuntimeError(f"slot {index} is not erased")
        staged[slot:slot + 8] = token
    preterminal = bytes(staged)
    (output / "host-reconstructed-preterminal.flash").write_bytes(preterminal)
    journal, = (item for item in entries(preterminal)
                if item.name == "EVJOUR" and item.status == 255)
    model_head = model_header(preterminal[16 + journal_header:16 + journal_header + 44])
    progress, state = action(inner(preterminal, journal_data), model_head,
                             manifest, hook_data, hook_header, preterminal)
    if (progress.completed, progress.pending, state) != (42, "terminal-erased", "erased"):
        raise RuntimeError("host-reconstructed preterminal state differs")
    programs = {label: build_terminal(output, label, preterminal, manifest,
                                      hook_data, hook_header, stop=stop)
                for label, stop in (("TSTOP0", 1), ("TSTOP1", 2), ("TFULL", 0))}
    token = _token(digest, 42)
    slot_at = journal_data + INNER_AT + SLOTS_AT + 8 * 42
    after0, report0, screen0 = run_terminal(output, "stop-word0", preterminal,
                                             Path(programs["TSTOP0"]["program"]),
                                             sender, cli, bundle)
    if "resets: 0 " not in report0:
        raise RuntimeError("first terminal word caused a reset")
    exact(preterminal, after0, slot_at, token[:4], "first terminal word")
    cold0, _ = cold(output, "after-word0-cold", after0, cli, bundle, home=False)
    after1, report1, screen1 = run_terminal(output, "stop-word1", cold0,
                                             Path(programs["TSTOP1"]["program"]),
                                             sender, cli, bundle)
    if "resets: 0 " not in report1:
        raise RuntimeError("second terminal word caused a reset")
    exact(cold0, after1, slot_at + 4, token[4:], "second terminal word")
    cold1, _ = cold(output, "after-word1-cold", after1, cli, bundle, home=False)
    progress, state = action(inner(cold1, journal_data), model_head,
                             manifest, hook_data, hook_header, cold1)
    if (progress.completed, progress.pending, state) != (42, "terminal-intent", "erased"):
        raise RuntimeError("terminal intent was not recovered after cold boot")
    # Re-running the second stop with complete intent must be byte-identical.
    repeat, repeat_report, repeat_screen = run_terminal(output, "intent-repeat", cold1,
                                   Path(programs["TSTOP1"]["program"]),
                                   sender, cli, bundle)
    if "resets: 0 " not in repeat_report or repeat[PERSISTENT] != cold1[PERSISTENT]:
        raise RuntimeError("duplicate terminal intent changed persistent flash")
    after_magic, report_magic, magic_screen = run_terminal(output, "activate", repeat,
                                   Path(programs["TFULL"]["program"]),
                                   sender, cli, bundle)
    hook_head = int(manifest["new_header_vma"], 16)
    exact(repeat, after_magic, hook_head, hook_header[:4], "terminal activation")
    progress, state = action(inner(after_magic, journal_data), model_head,
                             manifest, hook_data, hook_header, after_magic)
    if (progress.completed, progress.pending, state) != (43, "done", "done"):
        raise RuntimeError("terminal activation did not complete journal")
    final, final_screen = cold(output, "activated-cold-home", after_magic,
                              cli, bundle, home=True)
    if final[SIGNED] != source[SIGNED]:
        raise RuntimeError("terminal flow changed signed image")
    duplicate, duplicate_report, duplicate_screen = run_terminal(
        output, "activated-duplicate", final,
        Path(programs["TFULL"]["program"]), sender, cli, bundle)
    if ("resets: 0 " not in duplicate_report or
            duplicate[PERSISTENT] != final[PERSISTENT]):
        raise RuntimeError("activated duplicate changed persistent flash")
    # Refusals run from preterminal flash, before any active replacement hook.
    wrong_token = bytearray(preterminal)
    wrong_token[16 + slot_at:16 + slot_at + 4] = b"\0" * 4
    rejected, rejected_report, rejected_screen = run_terminal(
        output, "wrong-token", bytes(wrong_token),
        Path(programs["TFULL"]["program"]), sender, cli, bundle)
    if ("resets: 0 " not in rejected_report or
            rejected[PERSISTENT] != bytes(wrong_token)[PERSISTENT]):
        raise RuntimeError("wrong token wrote persistent flash")
    changed = bytearray(preterminal)
    changed[16 + journal_data + INNER_AT + 16] ^= 1
    wrong, wrong_report, wrong_screen = run_terminal(output, "wrong-journal",
                           bytes(changed), Path(programs["TFULL"]["program"]),
                           sender, cli, bundle)
    if "resets: 0 " not in wrong_report or wrong[PERSISTENT] != changed[PERSISTENT]:
        raise RuntimeError("wrong journal wrote persistent flash")
    stale_program = build_terminal(output, "TSTALE", preterminal, manifest,
                                   hook_data, hook_header,
                                   journal_header_override=journal_header - 1108)
    stale, stale_report, stale_screen = run_terminal(output, "stale-location",
                           preterminal, Path(stale_program["program"]),
                           sender, cli, bundle)
    if "resets: 0 " not in stale_report or stale[PERSISTENT] != preterminal[PERSISTENT]:
        raise RuntimeError("stale journal location wrote persistent flash")
    result = {"scope": "v2 terminal guest intent before hook activation; emulator only",
              "output": str(output), "journal_guest_created_and_finalized": True,
              "preterminal_first_42_stages_and_slots": "host-reconstructed",
              "two_pass_digest": digest.hex(),
              "first_word_only": True, "second_word_only": True,
              "intent_survives_cold_boot": True, "intent_duplicate_no_write": True,
              "activated_duplicate_no_write": True,
              "header_magic_last": True, "final_cold_home": True,
              "wrong_token_journal_and_stale_location_no_write": True,
              "signed_unchanged": True,
              "screens": {"word0": sha(screen0.read_bytes()),
                          "word1": sha(screen1.read_bytes()),
                          "repeat": sha(repeat_screen.read_bytes()),
                          "activate": sha(magic_screen.read_bytes()),
                          "cold_home": sha(final_screen.read_bytes()),
                          "activated_duplicate": sha(duplicate_screen.read_bytes()),
                          "wrong_token": sha(rejected_screen.read_bytes()),
                          "wrong_journal": sha(wrong_screen.read_bytes()),
                          "stale_location": sha(stale_screen.read_bytes())},
              "activation_report": report_magic.strip().splitlines()[-2:]}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
