"""Validate foreground EVRST completion and later Reset RAM behavior in guest.

The EVOP carrier is experimental and never sent to a physical calculator.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from probe_evop_archive_record import GC_DONE_PIXELS, GC_MENU_PIXELS, screen_pixels
from probe_evop_runner import boot, launch
from validate_archive_wrap import HOME_SHA256, run
from validate_ram_reset_menu import SCREENS


SOURCE = ROOT / ".build/v7-prompt-hook-install-tocdwyr5/working.flash"
SOURCE_SHA = "8bff5634a5adfeda142650b845ebea41458ca981c6351fffc5d27e579745d8bd"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x680000, 16 + 0x1000000)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def active(image: bytes, omitted: set[str] = frozenset()) -> Counter[str]:
    return Counter(digest(image[16 + item.data:16 + item.header + 44])
                   for item in entries(image)
                   if item.status == 255 and item.name not in omitted)


def marker(image: bytes) -> tuple[object, int]:
    found = [item for item in entries(image)
             if item.name == "EVRST" and item.status == 255]
    if len(found) != 1 or found[0].length != 56:
        raise RuntimeError("unique active EVRST is absent")
    at = 16 + found[0].data + 49
    return found[0], at


def main() -> dict:
    original = SOURCE.read_bytes()
    if digest(original) != SOURCE_SHA or original[marker(original)[1]] != ord("0"):
        raise RuntimeError("pinned consumed-marker source differs")
    first_thirteen = list(entries(original))[:13]
    baseline = Counter(digest(original[16 + item.data:16 + item.header + 44])
                       for item in first_thirteen if item.status == 255)
    if len(first_thirteen) != 13 or sum(baseline.values()) != 13:
        raise RuntimeError("original thirteen active Archive records differ")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-prompt-completion-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    carrier = output / "EVCOMP.py"
    program = build(ROOT / "payload/reset_prompt_complete_evop_guest.c",
                    output / "EVCOMP.evop", carrier, linked=True)
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "EVCOMP", str(output / "sent.state"), "--archive")
    sent = flash.read_bytes()
    if (len([item for item in entries(sent)
             if item.name == "EVCOMP" and item.status == 255]) != 1 or
            active(sent, {"EVCOMP"}) != active(original) or
            sent[SIGNED] != original[SIGNED] or
            sent[marker(sent)[1]] != ord("0")):
        raise RuntimeError("guest carrier transfer changed existing Archive records")
    (output / "precompletion.flash").write_bytes(sent)

    home = boot(output, "precompletion-home", cli, bundle, flash)
    before_open = flash.read_bytes()
    first = launch(output, "first-open", cli, bundle, flash, home,
                   "down down down down enter wait=300")
    completed = flash.read_bytes()
    mark, at = marker(completed)
    changes = [index for index, (before, after) in enumerate(zip(before_open, completed))
               if before != after]
    if (first.getpixel((10, 10)) != (0, 255, 0) or
            changes != [at] or sent[at] != ord("0") or
            completed[at] != ord(" ") or
            active(completed, {"EVRST"}) != active(sent, {"EVRST"}) or
            completed[SIGNED] != original[SIGNED]):
        raise RuntimeError("foreground completion was not exactly one guarded bit clear")

    # A damaged marker refuses before any additional flash write.
    damaged = output / "damaged.flash"
    corrupt = bytearray(sent)
    corrupt[marker(sent)[1] - 9] ^= 1
    damaged.write_bytes(corrupt)
    damaged_home = boot(output, "damaged-home", cli, bundle, damaged)
    damaged_prelaunch = damaged.read_bytes()
    rejected = launch(output, "damaged-open", cli, bundle, damaged, damaged_home,
                      "down down down down enter wait=300")
    if (rejected.getpixel((10, 10)) != (255, 0, 0) or
            damaged.read_bytes() != damaged_prelaunch or
            damaged.read_bytes()[PERSISTENT] != bytes(corrupt)[PERSISTENT]):
        raise RuntimeError("damaged EVRST did not fail closed")

    cold = boot(output, "completed-cold", cli, bundle, flash)
    repeat_before = flash.read_bytes()
    repeat = launch(output, "repeat-open", cli, bundle, flash, cold,
                    "down down down down enter wait=300")
    if repeat.getpixel((10, 10)) != (0, 255, 0) or flash.read_bytes() != repeat_before:
        raise RuntimeError("completed carrier was not idempotent on cold launch")
    exit_state = output / "exit.state"
    exit_screen = output / "exit.png"
    exit_report = run(output / "exit.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state",
                      str(output / "repeat-open.state"), "--keys", "yequ wait=300",
                      "--max-cycles", "300000000", "--save-state", str(exit_state),
                      "--screenshot", str(exit_screen))
    if "resets: 0 " not in exit_report or digest(exit_screen.read_bytes()) != HOME_SHA256:
        raise RuntimeError("completed carrier did not return Home")

    gc_menu = output / "gc-menu.state"
    gc_menu_screen = output / "gc-menu.png"
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(exit_state),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(gc_menu),
               "--screenshot", str(gc_menu_screen))
    if "resets: 0 " not in menu or screen_pixels(gc_menu_screen) != GC_MENU_PIXELS:
        raise RuntimeError("GarbageCollect confirmation did not open")
    gc_done = output / "gc-done.state"
    gc_done_screen = output / "gc-done.png"
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(gc_menu),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--save-state", str(gc_done), "--screenshot", str(gc_done_screen))
    compacted = flash.read_bytes()
    moved, moved_at = marker(compacted)
    if ("resets: 0 " not in done or screen_pixels(gc_done_screen) != GC_DONE_PIXELS or
            moved.data == mark.data or compacted[moved_at] != ord(" ") or
            active(compacted) != active(completed) or
            compacted[SIGNED] != original[SIGNED]):
        raise RuntimeError("GarbageCollect did not preserve completed Archive state")
    post_gc_home = boot(output, "post-gc-cold", cli, bundle, flash)
    before_gc_reopen = flash.read_bytes()
    post_gc = launch(output, "post-gc-open", cli, bundle, flash, post_gc_home,
                     "down down down down enter wait=300")
    if post_gc.getpixel((10, 10)) != (0, 255, 0) or flash.read_bytes() != before_gc_reopen:
        raise RuntimeError("relocated EVRST lookup or idempotent callback failed")

    # Reset RAM is intentionally *not* acknowledged by the completed hook.
    reset_screen = output / "later-reset.png"
    reset_report = run(output / "later-reset.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(flash), "--load-state", str(post_gc_home),
                       "--keys", "2nd toggle wait=500 7 wait=500 1 wait=500 2 wait=3000",
                       "--max-cycles", "2000000000", "--save-state",
                       str(output / "later-reset.state"), "--screenshot", str(reset_screen))
    after_reset = flash.read_bytes()
    if ("resets: 1 " not in reset_report or
            digest(reset_screen.read_bytes()) != SCREENS["cleared"] or
            after_reset[marker(after_reset)[1]] != ord(" ") or
            active(after_reset) != active(compacted) or
            (baseline & active(after_reset)) != baseline or
            after_reset[SIGNED] != original[SIGNED]):
        raise RuntimeError("later user Reset RAM was auto-dismissed or changed Archive")
    entered_screen = output / "acknowledged.png"
    acknowledged = run(output / "acknowledged.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(flash), "--load-state",
                       str(output / "later-reset.state"), "--keys", "enter wait=300",
                       "--max-cycles", "300000000", "--screenshot", str(entered_screen))
    if "resets: 1 " not in acknowledged or digest(entered_screen.read_bytes()) != HOME_SHA256:
        raise RuntimeError("manual acknowledgement did not reach Home")
    result = {"scope": "guest USB and disposable emulator only; no physical package",
              "output": str(output), "carrier_sha256": program["sha256"],
              "source_sha256": SOURCE_SHA, "original_active_records": sum(active(original).values()),
              "original_first_thirteen_record_hashes_preserved": True,
              "completion_byte_before_vma": f"0x{at - 16:08x}",
              "completion_byte_after_gc_vma": f"0x{moved_at - 16:08x}",
              "first_write_changed_exactly_one_byte": True,
              "damaged_marker_zero_write": True, "cold_retry_idempotent": True,
              "gc_preserved_all_active_records": True,
              "post_gc_relocation_lookup_idempotent": True,
              "later_reset_stayed_at_ram_cleared_without_key": True,
              "signed_and_original_records_preserved": True,
              "limit": "carrier was opened with emulator keys; transferable no-key launch and controller resume remain separate"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
