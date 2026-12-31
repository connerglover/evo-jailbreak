"""Guest-append EVJOUR, finalize its binding, then install GCFIXC in RAM stages.

All flash files are disposable emulator copies. No physical USB port is opened.
The journal slots are not committed here; this checks two-pass layout binding.
"""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_checkpoint_journal_v1 import _build_record, binding, build_record, read as read_journal
from build_combined_hook_stages import build as build_stages
from build_segmented_app_installer import fnv1a, make_stage
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import HOOK, expected_write, measured, sha
from validate_combined_journal_archive_guest import build_writer, os_record
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches


SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
INNER_AT = 36


def immutable_layout(flash: bytes, journal_data: int):
    layout = measured(flash)
    item, = (entry for entry in entries(flash) if entry.data == journal_data)
    if item.name != "EVJOUR" or item.length != 1064 or item.status != 255:
        raise RuntimeError("journal Archive identity differs")
    body = flash[16 + journal_data:16 + journal_data + item.length]
    count = int.from_bytes(body[INNER_AT + 12:INNER_AT + 16], "little")
    immutable = ((journal_data, INNER_AT + 16),
                 (journal_data + INNER_AT + 52, 12),
                 (journal_data + INNER_AT + 64 + count * 8,
                  item.length - INNER_AT - 64 - count * 8))
    spans = tuple((address, size, fnv1a(flash[16 + address:16 + address + size]))
                  for address, size in immutable)
    full = tuple(row for row in layout.required_spans
                 if (row[0], row[1]) != (journal_data, item.length))
    return replace(layout, required_spans=full + spans,
                   mutable_journal_data=journal_data)


def guest_stage(output: Path, label: str, source: bytes, flash: Path,
                program: Path, target: int, wanted: bytes,
                cli: Path, sender: Path, bundle: Path) -> None:
    before = flash.read_bytes()
    if before != source:
        raise RuntimeError(f"{label}: current flash differs from expected input")
    state, screen = output / f"{label}.state", output / f"{label}.png"
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(program), "INSTALL", str(state))
    if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
        raise RuntimeError(f"{label}: transfer changed persistent flash")
    report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    lo, hi = 16 + target, 16 + target + len(wanted)
    if ("resets: 0 " not in report or
            not screenshot_matches(screen, INSTALL_SHA256) or
            after[lo:hi] != wanted or after[PERSISTENT.start:lo] != before[PERSISTENT.start:lo] or
            after[hi:PERSISTENT.stop] != before[hi:PERSISTENT.stop] or
            after[SIGNED] != before[SIGNED]):
        raise RuntimeError(f"{label}: result or exact flash boundary differs")


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source flash differs")
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    count = sum(hook_data[offset:offset + 256] != b"\xff" * len(hook_data[offset:offset + 256])
                for offset in range(0, len(hook_data), 256)) + 3
    if count != 43:
        raise RuntimeError("combined hook stage count differs")
    provisional_inner, inner_header = _build_record(b"\xff" * 32, count)
    provisional_inner = bytearray(provisional_inner)
    provisional_inner[48:52] = b"\xff" * 4
    provisional, provisional_header = os_record(bytes(provisional_inner), inner_header)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="journal-first-install-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    writer = build_writer(output, provisional, provisional_header)
    state = output / "journal-send.state"
    run(output / "journal-send.txt", str(sender), str(bundle), str(flash),
        str(writer), "JWRITE", str(state))
    if flash.read_bytes()[PERSISTENT] != source[PERSISTENT]:
        raise RuntimeError("journal writer transfer changed persistent flash")
    report = run(output / "journal-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(output / "journal.png"))
    provisional_flash = flash.read_bytes()
    free = entries(source)[-1].data - 44
    journal_data = free - len(provisional)
    expected = bytearray(source)
    expected[16 + journal_data:16 + free] = provisional
    expected[16 + free:16 + free + 44] = provisional_header
    if "resets: 0 " not in report or provisional_flash[PERSISTENT] != expected[PERSISTENT]:
        raise RuntimeError("guest did not append exact provisional journal")
    layout = immutable_layout(provisional_flash, journal_data)
    first_manifest = build_stages(output / "provisional-stages", provisional_flash,
                                  hook_data, hook_header, layout)
    digest, _ = binding(first_manifest, hook_data, hook_header)
    final_inner, final_inner_header = build_record(first_manifest, hook_data, hook_header)
    final_data, final_header = os_record(final_inner, final_inner_header)
    if (digest != final_inner[16:48] or final_header != provisional_header or
            provisional[:INNER_AT + 16] != final_data[:INNER_AT + 16] or
            provisional[INNER_AT + 52:] != final_data[INNER_AT + 52:] or
            provisional[INNER_AT + 16:INNER_AT + 52] != b"\xff" * 36):
        raise RuntimeError("journal two-pass mutable window differs")
    finalize_target = journal_data + INNER_AT + 16
    old_raw = provisional_flash[16 + layout.old_data:16 + layout.old_header + 44]
    finalizer_dir = output / "finalizer"
    finalizer_dir.mkdir()
    fin = make_stage(finalizer_dir, 0, "journal-finalize", finalize_target,
                     final_inner[16:52], required_headers=layout.required_headers,
                     required_spans=((layout.old_data, len(old_raw), fnv1a(old_raw)),
                                     *layout.required_spans))
    guest_stage(output, "journal-finalize", provisional_flash, flash,
                Path(fin["program"]), finalize_target, final_inner[16:52],
                cli, sender, bundle)
    finalized = flash.read_bytes()
    if finalized[16 + journal_data:16 + journal_data + len(final_data)] != final_data:
        raise RuntimeError("journal finalization bytes differ")
    progress = read_journal(final_inner, final_inner_header,
                            first_manifest, hook_data, hook_header)
    if (progress.completed, progress.pending) != (0, "erased"):
        raise RuntimeError("finalized journal failed binding")
    final_layout = replace(layout, source_sha256=sha(finalized))
    manifest = build_stages(output / "stages", finalized, hook_data,
                            hook_header, final_layout)
    second_digest, _ = binding(manifest, hook_data, hook_header)
    if (second_digest != digest or
            [(r["label"], r["target_vma"], r["program_sha256"])
             for r in manifest["stages"]] !=
            [(r["label"], r["target_vma"], r["program_sha256"])
             for r in first_manifest["stages"]]):
        raise RuntimeError("journal binding or stage programs changed after finalization")
    start = int(manifest["new_data_vma"], 16)
    journal_record = finalized[16 + journal_data:16 + free + 44]
    for row in manifest["stages"]:
        before = flash.read_bytes()
        program = Path(row["program"])
        if sha(program.read_bytes()) != row["program_sha256"]:
            raise RuntimeError(f"stage {row['index']} program SHA differs")
        # A wrong journal digest is refused by the controller before transfer.
        current_inner = before[16 + journal_data + INNER_AT:
                               16 + journal_data + INNER_AT + 1024]
        read_journal(current_inner, final_inner_header, manifest, hook_data, hook_header)
        guest_stage(output, f"stage-{row['index']:02d}", before, flash, program,
                    int(row["target_vma"], 16),
                    expected_write(row, hook_data, hook_header, start),
                    cli, sender, bundle)
        if flash.read_bytes()[16 + journal_data:16 + free + 44] != journal_record:
            raise RuntimeError(f"stage {row['index']} changed EVJOUR")
    final = flash.read_bytes()
    hooks = [item for item in entries(final) if item.name == "GCFIXC" and item.status == 255]
    if len(hooks) != 1 or hooks[0].length != len(hook_data) or final[SIGNED] != source[SIGNED]:
        raise RuntimeError("final combined hook or signed bytes differ")
    wrong = bytearray(final_inner)
    wrong[16] ^= 1
    try:
        read_journal(bytes(wrong), final_inner_header, manifest, hook_data, hook_header)
    except ValueError:
        pass
    else:
        raise RuntimeError("changed journal digest passed controller authentication")
    result = {"scope": "journal-first guest hook install; host drives RAM stages; emulator only",
              "output": str(output), "journal_data": f"0x{journal_data:08x}",
              "journal_header": f"0x{free:08x}", "stage_count": len(manifest["stages"]),
              "manifest_digest": digest.hex(), "stable_two_pass_binding": True,
              "journal_guest_finalized": True, "stage_programs_stable": True,
              "all_stages_exact": True, "journal_unchanged_by_stages": True,
              "wrong_digest_refused": True, "signed_unchanged": True}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
