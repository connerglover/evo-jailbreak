"""Map a post-GD14 physical-order guest image to a possible dual-hook successor.

The completion and append below are host-constructed emulator fixtures. No
physical writer, serial port, or migration installer is run by this probe.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile
from collections import Counter

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_gated_order import reset_ram
from validate_resident_stage_gc import active_hashes


SOURCE = ROOT / ".build/gd14-entry-guest-m0bhmmb3/success/evidence/working.flash"
SOURCE_SHA = "0f8a8db325b85755d69bd4e4a72a7d581b7035c176a06118eec64888f47f6ac6"
PACKAGE = ROOT / ".build/resident-distinct-postgc-candidate-v7"
DUAL = ROOT / ".build/v7-dual-runner-g10y99y5/candidate"
TARGET = 0x00FBD8E8
FREE = 0x00FC08E8
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def preserved_user_records(image: bytes) -> list[tuple[int, str]]:
    return [(item.header, digest(image[16 + item.data:16 + item.header + 44]))
            for item in entries(image)
            if item.name not in ("GCFIXB", "GCFIXD", "GCFIXE") and item.status == 255]


def user_hashes(image: bytes) -> Counter[str]:
    return Counter(value for _, value in preserved_user_records(image))


def main() -> None:
    source = SOURCE.read_bytes()
    old_data = (PACKAGE / "GCFIXD.data.bin").read_bytes()
    old_header = (PACKAGE / "GCFIXD.header.bin").read_bytes()
    dual_data = (DUAL / "GCFIXD.data.bin").read_bytes()
    dual_header = bytearray((DUAL / "GCFIXD.header.bin").read_bytes())
    if (digest(source) != SOURCE_SHA or len(entries(source)) != 14 or
            len(preserved_user_records(source)) != 13 or
            len(old_data) != 12288 or len(dual_data) != 12288 or len(old_header) != 44 or
            source[16 + TARGET:16 + TARGET + 15 * 256] != old_data[:15 * 256] or
            source[16 + TARGET + 15 * 256:16 + FREE + 44] !=
            b"\xff" * (12288 - 15 * 256 + 44)):
        raise RuntimeError("physical-order GD14 fixture or packaged prefix changed")
    old_b = next(e for e in entries(source) if e.name == "GCFIXB")
    if old_b.status != 255 or old_b.length != 4096 or old_b.data - 44 != FREE:
        raise RuntimeError("physical-order active 4 KiB hook differs")
    # In-place replacement is impossible on one-way Archive flash wherever
    # a desired one-bit was already programmed to zero.
    current = source[16 + TARGET:16 + FREE]
    conflicts = [(offset, prior, wanted)
                 for offset, (prior, wanted) in enumerate(zip(current, dual_data))
                 if (prior & wanted) != wanted]
    if len(conflicts) != 639:
        raise RuntimeError(f"expected 639 one-way bit conflicts, saw {len(conflicts)}")
    append_free = TARGET - 44
    append_start = append_free - 12288
    overlap = (append_start, append_free)
    if (source[16 + append_start:16 + append_free + 44] != b"\xff" * 12332 or
            overlap[1] > TARGET):
        raise RuntimeError("future append target is not fully erased")
    output = Path(tempfile.mkdtemp(prefix="v7-physical-dual-map-", dir=ROOT / ".build"))
    # Model finishing only the remaining original GCFIXD bytes. This does
    # not invoke or replay any of its on-device writer stages.
    completed = bytearray(source)
    completed[16 + TARGET + 15 * 256:16 + FREE] = old_data[15 * 256:]
    completed[16 + FREE:16 + FREE + 44] = old_header
    completed[16 + old_b.header + 4] = 0
    completed_chain = entries(completed)
    old_d = next(e for e in completed_chain if e.name == "GCFIXD" and e.status == 255)
    if (len(completed_chain) != 15 or old_d.data != TARGET or
            old_d.data - 44 != append_free or
            preserved_user_records(completed) != preserved_user_records(source) or
            completed[SIGNED] != source[SIGNED] or
            completed[16 + TARGET:16 + TARGET + 15 * 256] !=
            source[16 + TARGET:16 + TARGET + 15 * 256]):
        raise RuntimeError("synthetic original completion changed users or GD00-GD14")
    # A successor needs a distinct name: grouped module guards treat a
    # retired duplicate GCFIXD as a malformed active predecessor. Rebind
    # the stack-copied stub's exact-name scan before testing the new name.
    stub_source = (ROOT / "payload/archive_gc_stack_relocator.S").read_text(
        encoding="utf-8")
    old_token = "0xe803e817  /* X,D */"
    if stub_source.count(old_token) != 1:
        raise RuntimeError("GCFIXD stack-stub name check changed")
    rebound_source = output / "stack-stub-GCFIXE.S"
    rebound_source.write_text(stub_source.replace(old_token,
                                "0xe804e817  /* X,E */"), encoding="utf-8")
    stub, _ = compile_payload(rebound_source, output / "stack-stub-GCFIXE",
                              ("EVO_GC_STUB_GCFIXD=1",))
    if len(stub) > 72 or len(stub) % 4:
        raise RuntimeError("GCFIXE stack stub exceeds its slot")
    dual_data = bytearray(dual_data)
    dual_data[32:104] = stub + b"\xff" * (72 - len(stub))
    tokens = [0xe800 + ord(char) - ord("A") for char in "GCFIXE"] + [0, 0]
    struct.pack_into("<8H", dual_header, 28, *tokens)
    successor = bytearray(completed)
    successor[16 + append_start:16 + append_free] = dual_data
    successor[16 + append_free:16 + append_free + 44] = dual_header
    successor_chain = entries(successor)
    new_e = [e for e in successor_chain if e.name == "GCFIXE" and e.status == 255]
    if (len(successor_chain) != 16 or len(new_e) != 1 or
            not any(e.name == "GCFIXD" and e.status == 255 for e in successor_chain) or
            new_e[0].data != append_start or
            preserved_user_records(successor) != preserved_user_records(source) or
            successor[SIGNED] != source[SIGNED] or
            successor[16 + TARGET:16 + TARGET + 15 * 256] !=
            source[16 + TARGET:16 + TARGET + 15 * 256]):
        raise RuntimeError("synthetic successor changed users or original stage bytes")
    flash = output / "successor.flash"
    flash.write_bytes(successor)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    screen = output / "cold.png"
    cold_state = output / "cold.state"
    report = run(output / "cold.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "3000000000", "--save-state", str(cold_state),
                 "--screenshot", str(screen))
    cold = flash.read_bytes()
    if ("resets: 0 " not in report or
            digest(screen.read_bytes()) != HOME_SHA256 or
            preserved_user_records(cold) != preserved_user_records(source) or
            cold[SIGNED] != source[SIGNED]):
        raise RuntimeError("synthetic successor cold boot or user preservation failed")
    expected_active = active_hashes(cold)
    apps = output / "apps-before.png"
    apps_report = run(output / "apps-before.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(cold_state),
                      "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                      "--screenshot", str(apps))
    if ("resets: 0 " not in apps_report or
            digest(apps.read_bytes()) != FIXED_APPS_LIST_SHA256):
        raise RuntimeError("successor Apps list did not open before GC")
    menu_state, menu_screen = output / "gc-menu.state", output / "gc-menu.png"
    menu_report = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(cold_state),
                      "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                      "--max-cycles", "2400000000", "--save-state", str(menu_state),
                      "--screenshot", str(menu_screen))
    if ("resets: 0 " not in menu_report or
            digest(menu_screen.read_bytes()) != GC_MENU_SHA256):
        raise RuntimeError("successor GC menu did not open")
    done_screen = output / "gc-done.png"
    done_report = run(output / "gc-done.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(menu_state),
                      "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                      "--screenshot", str(done_screen))
    compacted = flash.read_bytes()
    retained_d = [e for e in entries(compacted) if e.name == "GCFIXD" and e.status == 255]
    if ("resets: 0 " not in done_report or
            digest(done_screen.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != expected_active or
            user_hashes(compacted) != user_hashes(source) or
            compacted[SIGNED] != source[SIGNED] or len(retained_d) != 1 or
            compacted[16 + retained_d[0].data:16 + retained_d[0].data + 15 * 256] !=
            source[16 + TARGET:16 + TARGET + 15 * 256]):
        raise RuntimeError("GC lost user records or original GD00-GD14 bytes")
    post_state, post_screen = output / "post-home.state", output / "post-home.png"
    post_report = run(output / "post-home.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--keys", "wait=300",
                      "--max-cycles", "700000000", "--save-state", str(post_state),
                      "--screenshot", str(post_screen))
    if ("resets: 0 " not in post_report or
            digest(post_screen.read_bytes()) != HOME_SHA256):
        raise RuntimeError("compacted successor did not cold boot")
    post_apps = output / "apps-after.png"
    post_apps_report = run(output / "apps-after.txt", str(cli), "run", str(bundle),
                           "--flash-file", str(flash), "--load-state", str(post_state),
                           "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                           "--screenshot", str(post_apps))
    if ("resets: 0 " not in post_apps_report or
            digest(post_apps.read_bytes()) != FIXED_APPS_LIST_SHA256):
        raise RuntimeError("successor Apps list did not open after GC")
    reset_image, _ = reset_ram(output, "successor-post-GC", flash, post_state,
                               bundle, cli)
    if (active_hashes(reset_image) != expected_active or
            user_hashes(reset_image) != user_hashes(source) or
            reset_image[SIGNED] != source[SIGNED]):
        raise RuntimeError("Reset RAM changed active or signed records")
    final_screen = output / "final-cold.png"
    final_report = run(output / "final-cold.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(flash), "--keys", "wait=300",
                       "--max-cycles", "700000000", "--screenshot", str(final_screen))
    if ("resets: 0 " not in final_report or
            digest(final_screen.read_bytes()) != HOME_SHA256):
        raise RuntimeError("post-reset successor did not cold boot")
    result = {"source_sha256": SOURCE_SHA, "source_record_count": 14,
              "user_records_preserved": 13, "GD00_GD14_prefix_preserved": True,
              "in_place_dual_conflicting_bytes": len(conflicts),
              "first_conflict_offset": conflicts[0][0],
              "first_conflict_address": f"0x{TARGET + conflicts[0][0]:08x}",
              "append_before_completion_overlaps_staged_target": True,
              "old_completion_record_count": 15,
              "successor_record_count": 16,
              "successor_name": "GCFIXE", "successor_data_vma": f"0x{append_start:08x}",
              "successor_header_vma": f"0x{append_free:08x}",
              "successor_cold_Home": True,
              "old_GCFIXD_kept_active_as_GD_backup": True,
              "Apps_list_before_and_after_GC": True,
              "GC_preserved_all_active_records": True,
              "GC_preserved_original_GD00_GD14_bytes": True,
              "Reset_RAM_and_final_cold_boot": True,
              "signed_images_preserved": True,
              "scope": "host-constructed disposable emulator layout proof; no guest migration writer or physical test",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
