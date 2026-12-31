"""Validate a one-bit, one-use Reset RAM marker on disposable GCFIXC guest flash."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from build_resident_reset_once import NAME, SOURCE as MARKER_SOURCE, TRANSFER_SOURCE, build
from validate_archive_wrap import HOME_SHA256, run
from validate_gd11_recovery_writer import native_result
from validate_v7_physical_e_reset_handoff import (
    SOURCE, SOURCE_SHA256, PACKAGE, PROTECTED, digest, run_python,
)
from validate_v7_physical_order_dual_migration import SOURCE as USER_SOURCE


def marker(image: bytes):
    found = [item for item in entries(image) if item.name == NAME and item.status == 255]
    if len(found) != 1:
        raise RuntimeError("one active EVRST record required")
    return found[0]


def user_hashes(image: bytes) -> Counter[str]:
    excluded = {"GCFIXB", "GCFIXD", "GCFIXE", "GCFIXC", "EVSA", "EVSB",
                "EVSC", "EVSD", "EVCKPA", NAME}
    return Counter(digest(image[16 + item.data:16 + item.header + 44])
                   for item in entries(image)
                   if item.status == 255 and item.name not in excluded)


def main() -> dict:
    source = SOURCE.read_bytes()
    users = user_hashes(USER_SOURCE.read_bytes())
    if digest(source) != SOURCE_SHA256 or sum(users.values()) != 13:
        raise RuntimeError("pinned E-bound GCFIXC guest source differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-E-reset-once-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    carrier = output / f"{NAME}.py"
    carrier.write_bytes(TRANSFER_SOURCE)
    run(output / "send-marker.txt", str(sender), str(bundle), str(flash),
        str(carrier), NAME, str(output / "marker-sent.state"), "--archive")
    archived = flash.read_bytes()
    item = marker(archived)
    encoded, header = encode(NAME, MARKER_SOURCE)
    if (archived[16 + item.data:16 + item.header] != encoded or
            archived[16 + item.header:16 + item.header + 44] != header or
            archived[PROTECTED.start:16 + item.data] !=
            source[PROTECTED.start:16 + item.data] or
            user_hashes(archived) != users or
            archived[16 + 0x380000:16 + 0x680000] !=
            source[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest EVRST transfer changed protected source or record")
    built = build(output / "RSTONCE.py", flash, PACKAGE)
    before = flash.read_bytes()
    missing = output / "missing-marker.flash"
    shutil.copyfile(SOURCE, missing)
    missing_report, _ = run_python(output, "missing-marker", missing,
                                   output / "RSTONCE.py", sender, cli, bundle)
    if ("resets: 0 " not in missing_report or
            native_result(output / "missing-marker-run.png") != 48 or
            missing.read_bytes()[PROTECTED] != source[PROTECTED]):
        raise RuntimeError("request before durable marker transfer did not refuse")
    checkpoint = next(record for record in entries(before)
                      if record.name == "EVCKPA" and record.status == 255)
    bad_checkpoint = bytearray(before)
    bad_checkpoint[16 + checkpoint.data + checkpoint.length - 1] ^= 1
    bad_checkpoint_flash = output / "bad-checkpoint.flash"
    bad_checkpoint_flash.write_bytes(bad_checkpoint)
    bad_checkpoint_report, _ = run_python(
        output, "bad-checkpoint", bad_checkpoint_flash,
        output / "RSTONCE.py", sender, cli, bundle)
    if ("resets: 0 " not in bad_checkpoint_report or
            native_result(output / "bad-checkpoint-run.png") != 47 or
            bad_checkpoint_flash.read_bytes()[PROTECTED] !=
            bytes(bad_checkpoint)[PROTECTED]):
        raise RuntimeError("bad checkpoint consumed marker or requested reset")
    report, state = run_python(output, "positive", flash, output / "RSTONCE.py",
                               sender, cli, bundle)
    after = flash.read_bytes()
    marker_at = 16 + item.data + built["marker_offset"]
    expected = bytearray(before)
    expected[marker_at] = ord("0")
    if ("resets: 1 " not in report or after[PROTECTED] != bytes(expected)[PROTECTED] or
            user_hashes(after) != users or marker(after).data != item.data):
        raise RuntimeError("one-use marker did not clear exactly one bit before reset")
    # The OS acknowledgement is separate; Enter here proves a working Home.
    home_screen = output / "home.png"
    home_report = run(output / "home.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(state),
                      "--keys", "enter wait=300", "--max-cycles", "300000000",
                      "--screenshot", str(home_screen))
    if "resets: 1 " not in home_report or digest(home_screen.read_bytes()) != HOME_SHA256:
        raise RuntimeError("one-use reset did not return Home after acknowledgement")
    replay = output / "replay.flash"
    shutil.copyfile(flash, replay)
    replay_before = replay.read_bytes()
    replay_report, _ = run_python(output, "replay", replay,
                                  output / "RSTONCE.py", sender, cli, bundle)
    if ("resets: 0 " not in replay_report or
            native_result(output / "replay-run.png") != 49 or
            replay.read_bytes()[PROTECTED] != replay_before[PROTECTED]):
        raise RuntimeError("consumed durable marker permitted a second reset")

    # Model power loss after the marker flash write but before the reset call.
    interrupted = output / "interrupted.flash"
    interrupted.write_bytes(expected)
    interrupted_before = interrupted.read_bytes()
    interrupted_report, _ = run_python(output, "interrupted", interrupted,
                                       output / "RSTONCE.py", sender, cli, bundle)
    if ("resets: 0 " not in interrupted_report or
            native_result(output / "interrupted-run.png") != 49 or
            interrupted.read_bytes()[PROTECTED] != interrupted_before[PROTECTED]):
        raise RuntimeError("interrupted consumed-marker boundary did not refuse")
    damaged = bytearray(before)
    damaged[marker_at - 2] ^= 1
    damaged_flash = output / "damaged.flash"
    damaged_flash.write_bytes(damaged)
    damaged_report, _ = run_python(output, "damaged", damaged_flash,
                                   output / "RSTONCE.py", sender, cli, bundle)
    if ("resets: 0 " not in damaged_report or
            native_result(output / "damaged-run.png") != 50 or
            damaged_flash.read_bytes()[PROTECTED] != bytes(damaged)[PROTECTED]):
        raise RuntimeError("damaged EVRST record was accepted")

    gc_result = json.loads(run(output / "gc-validator.txt", "python",
                               str(ROOT / "tools/validate_resident_gc_final_gc.py"),
                               "--source", str(flash),
                               "--expected-hook", "GCFIXC"))
    gc_flash = Path(gc_result["output"]) / "working.flash"
    compacted = gc_flash.read_bytes()
    gc_marker = marker(compacted)
    if (not gc_result["gc_preserved_active_records"] or
            not gc_result["apps_list_before_and_after_gc"] or
            compacted[16 + gc_marker.data + built["marker_offset"]] != ord("0") or
            user_hashes(compacted) != users or
            compacted[16 + 0x380000:16 + 0x680000] !=
            source[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("GarbageCollect lost consumed EVRST marker or users")
    gc_replay_before = gc_flash.read_bytes()
    gc_replay_report, _ = run_python(output, "gc-replay", gc_flash,
                                     output / "RSTONCE.py", sender, cli, bundle)
    if ("resets: 0 " not in gc_replay_report or
            native_result(output / "gc-replay-run.png") != 49 or
            gc_flash.read_bytes()[PROTECTED] != gc_replay_before[PROTECTED]):
        raise RuntimeError("compacted consumed marker permitted a reset")
    result = {
        "scope": "disposable GCFIXC guest with archived EVRST; no physical USB",
        "source_sha256": SOURCE_SHA256,
        "marker_program_sha256": built["program_sha256"],
        "marker_address": f"0x{item.data + built['marker_offset']:08x}",
        "positive_system_resets": 1,
        "marker_transition": "ASCII 1 to 0; one 1-to-0 flash bit",
        "positive_protected_delta": "one EVRST data bit only",
        "missing_marker_native": 48,
        "bad_checkpoint_native": 47,
        "replay_native": 49,
        "replay_resets": 0,
        "interrupted_after_marker_native": 49,
        "interrupted_after_marker_resets": 0,
        "damaged_marker_native": 50,
        "damaged_marker_resets": 0,
        "garbage_collect_preserved_consumed_marker": True,
        "post_gc_replay_native": 49,
        "post_gc_replay_resets": 0,
        "home_after_acknowledgement": True,
        "original_user_records_preserved": 13,
        "signed_region_unchanged": True,
        "actual_power_loss_tested": False,
        "gc_evidence_dir": gc_result["output"],
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
