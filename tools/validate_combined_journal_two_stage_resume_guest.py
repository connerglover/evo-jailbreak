"""Join two guest hook stages with real EVJOUR slot commits and cold resume.

The pre-stage flash is host-reconstructed from the pinned source and the
byte-identical EVJOUR record in a prior guest-install run. All execution and
flash writes in this trial occur on disposable emulator copies.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_checkpoint_journal_v1 import (SLOTS_AT, action, binding,
                                                read as read_journal)
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import run
from validate_combined_hook_install_guest import HOOK, expected_write, sha
from validate_combined_journal_archive_guest import INNER_AT, directory
from validate_combined_journal_first_guest import guest_stage
from validate_combined_journal_slot_guest import build_writer, guest_run
from probe_launcher_capacity import read_ram


PRIOR = ROOT / ".build/journal-first-install-wahdqwgc"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)


def result_art(path: Path) -> bytes:
    # Program names differ; only the Python-shell result row is compared.
    return Image.open(path).convert("RGB").crop((0, 96, 105, 115)).tobytes()


def inner(flash: bytes, address: int) -> bytes:
    return flash[16 + address + INNER_AT:16 + address + INNER_AT + 1024]


def model_header(header: bytes) -> bytes:
    result = bytearray(header)
    struct.pack_into("<I", result, 16, 1024)
    return bytes(result)


def assert_partial_home(cli: Path, bundle: Path, flash: Path, state: Path) -> None:
    """The original active hook has 17 tiles until the new header activates."""
    ram = read_ram(cli, bundle, flash, state,
                   {"source_count": (0x200a74f0, 2),
                    "grid": (0x200e6508, 8),
                    "tick": (0x2014003c, 4),
                    "runner": (0x20160000, 16)})
    if (ram["source_count"] != b"\x11\0" or
            ram["grid"] != b"\x11\0\x04\0\x01\0\x05\0" or
            ram["tick"] != b"\x01\x08\x14\x20" or
            ram["runner"][:4] != b"\x2d\xe9\xf7\x4f"):
        raise RuntimeError("partial install did not return to the original Home grid")


def expect_one_span(before: bytes, after: bytes, address: int, wanted: bytes,
                    label: str) -> None:
    lo, hi = 16 + address, 16 + address + len(wanted)
    if (after[lo:hi] != wanted or before[PERSISTENT.start:lo] != after[PERSISTENT.start:lo] or
            before[hi:PERSISTENT.stop] != after[hi:PERSISTENT.stop] or
            before[SIGNED] != after[SIGNED] or
            any((old & new) != new for old, new in zip(before[lo:hi], after[lo:hi]))):
        raise RuntimeError(f"{label}: exact monotonic flash boundary differs")


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned pre-journal source differs")
    manifest = json.loads((PRIOR / "stages/manifest.json").read_text("utf-8"))
    data = (HOOK / "GCFIXC.data.bin").read_bytes()
    header = (HOOK / "GCFIXC.header.bin").read_bytes()
    final = (PRIOR / "working.flash").read_bytes()
    journal, = (entry for entry in entries(final)
                if entry.name == "EVJOUR" and entry.status == 255)
    record = final[16 + journal.data:16 + journal.header + 44]
    if journal.length != 1064 or len(record) != journal.length + 44:
        raise RuntimeError("prior guest EVJOUR record differs")
    baseline = bytearray(source)
    baseline[16 + journal.data:16 + journal.header + 44] = record
    start = int(manifest["new_data_vma"], 16)
    expected = bytearray(baseline)
    for stage in manifest["stages"]:
        address = int(stage["target_vma"], 16)
        part = expected_write(stage, data, header, start)
        expected[16 + address:16 + address + len(part)] = part
    # Guest USB/Python runs also alter flash outside the persistent OS/Archive
    # region. That transient region is not reconstructible from the final file.
    if (expected[PERSISTENT] != final[PERSISTENT] or
            baseline[SIGNED] != source[SIGNED]):
        raise RuntimeError("host-reconstructed pre-stage flash differs from guest evidence")
    digest, targets = binding(manifest, data, header)
    if len(targets) != 43 or targets[0][1] == targets[1][1]:
        raise RuntimeError("first two combined stages differ")
    journal_header = baseline[16 + journal.header:16 + journal.header + 44]
    if read_journal(inner(baseline, journal.data), model_header(journal_header),
                    manifest, data, header).completed != 0:
        raise RuntimeError("baseline EVJOUR is not uncommitted")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="journal-two-stage-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    flash = output / "working.flash"
    flash.write_bytes(baseline)
    screens = {}
    for index in (0, 1):
        before = flash.read_bytes()
        progress, state = action(inner(before, journal.data), model_header(journal_header),
                                 manifest, data, header, before)
        if (progress.completed, state) != (index, "erased"):
            raise RuntimeError(f"stage {index}: journal start differs")
        stage = manifest["stages"][index]
        program = Path(stage["program"])
        if sha(program.read_bytes()) != stage["program_sha256"]:
            raise RuntimeError(f"stage {index}: executable SHA differs")
        address, wanted = targets[index]
        guest_stage(output, f"stage-{index}", before, flash, program, address,
                    wanted, cli, sender, bundle)
        after = flash.read_bytes()
        expect_one_span(before, after, address, wanted, f"stage {index}")
        progress, state = action(inner(after, journal.data), model_header(journal_header),
                                 manifest, data, header, after)
        if (progress.completed, state) != (index, "complete"):
            raise RuntimeError(f"stage {index}: complete uncommitted output was not found")
        if index == 0:
            token = hashlib.sha256(b"EVJRNL1\0" + digest + struct.pack("<I", 0)).digest()[:8]
            record_data = before[16 + journal.data:16 + journal.data + journal.length]
            writer = build_writer(output, "JZERO", journal.header, record_data,
                                  journal_header, address, wanted, token)
            committed, _, screen = guest_run(output, "slot-0", after, writer,
                                             sender, cli, bundle)
            slot = journal.data + INNER_AT + SLOTS_AT
            expect_one_span(after, committed, slot, token, "slot 0")
            screens["slot_0"] = sha(screen.read_bytes())
            if read_journal(inner(committed, journal.data), model_header(journal_header),
                            manifest, data, header).completed != 1:
                raise RuntimeError("slot 0 did not commit")
            flash.write_bytes(committed)
        else:
            # Cold boot while stage 1 is complete but slot 1 is still erased.
            before_cold = after
            cold_state = output / "interrupted-cold.state"
            report = run(output / "interrupted-cold.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(flash), "--max-cycles", "700000000",
                         "--save-state", str(cold_state))
            if "resets: 0 " not in report or flash.read_bytes()[PERSISTENT] != before_cold[PERSISTENT]:
                raise RuntimeError("interrupted cold boot changed persistent flash")
            assert_partial_home(cli, bundle, flash, cold_state)
            resumed = flash.read_bytes()
            progress, state = action(inner(resumed, journal.data), model_header(journal_header),
                                     manifest, data, header, resumed)
            if (progress.completed, state) != (1, "complete"):
                raise RuntimeError("restart did not recognize complete stage 1")
            token = hashlib.sha256(b"EVJRNL1\0" + digest + struct.pack("<I", 1)).digest()[:8]
            record_data = resumed[16 + journal.data:16 + journal.data + journal.length]
            writer = build_writer(output, "JONE", journal.header, record_data,
                                  journal_header, address, wanted, token, slot_index=1)
            committed, _, screen = guest_run(output, "slot-1", resumed, writer,
                                             sender, cli, bundle)
            slot = journal.data + INNER_AT + SLOTS_AT + 8
            expect_one_span(resumed, committed, slot, token, "slot 1")
            screens["slot_1"] = sha(screen.read_bytes())
            if read_journal(inner(committed, journal.data), model_header(journal_header),
                            manifest, data, header).completed != 2:
                raise RuntimeError("slot 1 did not commit")
            flash.write_bytes(committed)
    # Refusal controls use the real slot-1 writer on copies of the completed run.
    complete = flash.read_bytes()
    invalid = bytearray(complete)
    invalid[16 + journal.data + INNER_AT + 16] ^= 1
    wrong, _, wrong_screen = guest_run(output, "wrong-digest", bytes(invalid), writer,
                                       sender, cli, bundle)
    if wrong[PERSISTENT] != invalid[PERSISTENT]:
        raise RuntimeError("wrong journal digest wrote flash")
    stale = build_writer(output, "JSTALE", journal.header - journal.length - 44,
                         record_data, journal_header, address, wanted, token, slot_index=1)
    bad, _, stale_screen = guest_run(output, "stale-address", complete, stale,
                                    sender, cli, bundle)
    if bad[PERSISTENT] != complete[PERSISTENT]:
        raise RuntimeError("stale journal location wrote flash")
    expected_refusal = ROOT / ".build/journal-slot-guest-hnh0y740/wrong-digest.png"
    expected_success = ROOT / ".build/journal-slot-guest-hnh0y740/resume.png"
    if (result_art(wrong_screen) != result_art(expected_refusal) or
            result_art(stale_screen) != result_art(expected_refusal)):
        raise RuntimeError("refusal screen did not show JSTEP 46")
    if any(result_art(output / f"slot-{index}.png") != result_art(expected_success)
           for index in (0, 1)):
        raise RuntimeError("guest slot commit screen did not show JSTEP 42")
    final_cold_state = output / "committed-cold.state"
    final_cold = run(output / "committed-cold.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--max-cycles", "700000000",
                     "--save-state", str(final_cold_state))
    if ("resets: 0 " not in final_cold or
            flash.read_bytes()[PERSISTENT] != complete[PERSISTENT]):
        raise RuntimeError("committed cold boot changed persistent flash")
    assert_partial_home(cli, bundle, flash, final_cold_state)
    directory(output, "resumed", cli, bundle, flash, final_cold_state)
    result = {"scope": "two real guest stages and two guest EVJOUR commits; emulator only",
              "output": str(output), "pre_stage_source": "host-reconstructed from pinned source + guest EVJOUR",
              "manifest_digest": digest.hex(), "stage_programs_verified": True,
              "stage_1_executions": 1, "stage_1_complete_before_cold": True,
              "cold_preserved_stage_1_and_journal": True,
              "slot_commits_exact": True, "wrong_digest_and_stale_location_refused": True,
              "screens": screens, "signed_unchanged": True}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
