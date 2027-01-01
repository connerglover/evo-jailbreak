"""Run a replacement C through EVJRNL2 below a guest-installed fallback E.

The host builds and checks each guarded program. The guest writes the Archive
fallback and journal in a prior guest setup. This trial runs 42 hook stages,
42 ordinary slots, terminal intent, and final magic on its own disposable copy.
No physical calculator or sibling emulator source is changed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_checkpoint_journal import _token, action, binding, read as read_journal, SLOTS_AT
from build_combined_journal_terminal_guest import build as build_terminal
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from probe_launcher_capacity import read_ram
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import INNER_AT, directory
from validate_combined_journal_first_guest import guest_stage
from validate_combined_journal_slot_guest import build_writer, guest_run as run_slot
from validate_combined_journal_terminal_guest import cold, exact, run_terminal
from validate_combined_journal_two_stage_resume_guest import (
    PERSISTENT, SIGNED, expect_one_span, inner, model_header,
)
from validate_evop_home18_persistent_guest import guest_run as run_home


INTERRUPT_STAGE = 20
PLAN = ROOT / ".build/fallback-combined-v2-plan-2idhyswl"
SETUP = ROOT / ".build/fallback-combined-v2-setup-s7rss7vo"
FALLBACK_SELECTED_SHA = "84f137678f0df1e8a612244e8148645d433b2c2ddc334442567191e66f2d0505"


def main(resume_flash: Path | None = None, *, plan_dir: Path = PLAN,
         setup_dir: Path = SETUP) -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source flash differs")
    hook_dir = plan_dir if (plan_dir / "GCFIXC.data.bin").is_file() else HOOK
    data = (hook_dir / "GCFIXC.data.bin").read_bytes()
    header = (hook_dir / "GCFIXC.header.bin").read_bytes()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    plan = json.loads((plan_dir / "summary.json").read_text("utf-8"))
    setup_summary = json.loads((setup_dir / "summary.json").read_text("utf-8"))
    baseline = (setup_dir / "working.flash").read_bytes()
    planned = (plan_dir / "planned-source.flash").read_bytes()
    if (not setup_summary.get("persistent_matches_host_plan") or
            baseline[PERSISTENT] != planned[PERSISTENT] or
            baseline[SIGNED] != source[SIGNED] or
            plan["guest_execution"] != "none"):
        raise RuntimeError("fallback and journal guest setup differs from host plan")
    if (plan.get("hook_data_sha256", sha(data)) != sha(data) or
            plan.get("hook_header_sha256", sha(header)) != sha(header)):
        raise RuntimeError("plan hook artifact fingerprint differs")
    manifest = json.loads((plan_dir / "stages/manifest.json").read_text("utf-8"))
    digest, targets = binding(manifest, data, header)
    if digest.hex() != plan["journal"]["digest"] or len(targets) != 43:
        raise RuntimeError("replacement C stage binding differs")
    output = Path(tempfile.mkdtemp(prefix="fallback-combined-v2-full-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    journal_data, journal_header = plan["journal"]["data"], plan["journal"]["header"]
    journal, = (item for item in entries(baseline)
                if item.name == "EVJOUR" and item.status == 255)
    if (journal.data, journal.header, journal.length) != (journal_data, journal_header, 1064):
        raise RuntimeError("guest-created EVJOUR location differs")
    journal_head = baseline[16 + journal.header:16 + journal.header + 44]
    model_head = model_header(journal_head)
    flash = output / "working.flash"
    expected = bytearray(baseline)
    if resume_flash is not None:
        if not resume_flash.resolve().is_relative_to((ROOT / ".build").resolve()):
            raise RuntimeError("resume flash must be an emulator artifact under .build")
        stopped = resume_flash.read_bytes()
        for prior in range(INTERRUPT_STAGE):
            address, wanted = targets[prior]
            expected[16 + address:16 + address + len(wanted)] = wanted
            token = _token(digest, prior)
            slot_at = journal_data + INNER_AT + SLOTS_AT + 8 * prior
            expected[16 + slot_at:16 + slot_at + 8] = token
        address, wanted = targets[INTERRUPT_STAGE]
        expected[16 + address:16 + address + len(wanted)] = wanted
        progress, state = action(inner(stopped, journal_data), model_head,
                                 manifest, data, header, stopped)
        if (stopped[PERSISTENT] != expected[PERSISTENT] or
                stopped[SIGNED] != source[SIGNED] or
                (progress.completed, progress.pending, state) !=
                (INTERRUPT_STAGE, "erased", "complete")):
            raise RuntimeError("stopped stage-20 flash is not an exact resumable prefix")
        flash.write_bytes(stopped)
        first_index = INTERRUPT_STAGE
    else:
        flash.write_bytes(baseline)
        first_index = 0
    slot_screens = {}
    for index in range(first_index, 42):
        address, wanted = targets[index]
        before = flash.read_bytes()
        progress, state = action(inner(before, journal_data), model_head,
                                 manifest, data, header, before)
        already_complete = resume_flash is not None and index == INTERRUPT_STAGE
        if already_complete:
            if (progress.completed, progress.pending, state) != (index, "erased", "complete"):
                raise RuntimeError("resume would replay or skip stage 20")
            after = before
        else:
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
            state_path = output / "interrupted-cold.state"
            ram = read_ram(cli, bundle, flash, state_path,
                           {"count": (0x200a74f0, 2), "grid": (0x200e6508, 2)})
            _, selected_screen = run_home(output, "interrupted-selected", cli,
                bundle, flash, state_path,
                keys="down down down down wait=300", cycles=300000000)
            if (ram["count"] != b"\x11\0" or ram["grid"] != b"\x11\0" or
                    sha(selected_screen.read_bytes()) != FALLBACK_SELECTED_SHA or
                    flash.read_bytes()[PERSISTENT] != after[PERSISTENT]):
                raise RuntimeError("fallback E did not hold Home during partial C install")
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
        committed, _, screen = run_slot(output, f"slot-{index:02d}", after,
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
    result = {"scope": "fallback E plus 43 guest C stages and v2 journal intents; emulator only",
              "output": str(output), "pre_stage_source": "prior guest-installed E and EVJOUR setup",
              "host_plan": str(plan_dir), "guest_setup": str(setup_dir),
              "hook_data_sha256": sha(data),
              "resume_source": str(resume_flash) if resume_flash else None,
              "stages_0_to_41_guest_run_once_across_lineage": True,
              "slots_0_to_41_guest_committed_across_lineage": True,
              "stage20_not_replayed": bool(resume_flash),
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume-flash", type=Path)
    parser.add_argument("--plan", type=Path, default=PLAN)
    parser.add_argument("--setup", type=Path, default=SETUP)
    args = parser.parse_args()
    print(json.dumps(main(args.resume_flash, plan_dir=args.plan,
                          setup_dir=args.setup), indent=2))
