"""One disposable GC boundary for an unheaded 64-byte GD00 prefix.

The source is the checked pre-stage guest flash from the single-stage
validator. This probe never opens calculator USB or edits emulator sources.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_v7_stage_resume_evop_guest import STAGE_FIRST_SHA256
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_v7_single_stage_resume_guest import (
    ARCHIVE, SIGNED, active, boot_and_open, free_header, marker,
)


SOURCE = ROOT / ".build/v7-single-stage-resume-r0r8nis7/base.flash"
SOURCE_SHA256 = "611f9e97998dbb9c5f81e461da8a337bc0e1a007a6982c38e87edc191780cb4b"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def active_payloads(image: bytes) -> Counter[str]:
    return Counter(sha(image[16 + item.data:16 + item.header + 44])
                   for item in entries(image) if item.status == 255)


def main() -> dict:
    original = SOURCE.read_bytes()
    if sha(original) != SOURCE_SHA256:
        raise RuntimeError("pinned pre-stage flash differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-stage-prefix-gc-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    image = bytearray(original)
    stage = active(image, "GCFIXD")
    data = image[16 + stage.data:16 + stage.header]
    if len(data) != 12288 or sha(data[:256]) != STAGE_FIRST_SHA256:
        raise RuntimeError("GD00 reference bytes differ")
    old_target = free_header(image) - len(data)
    if image[16 + old_target:16 + old_target + len(data) + 44] != \
            b"\xff" * (len(data) + 44):
        raise RuntimeError("pre-stage target not erased")
    image[16 + old_target:16 + old_target + 64] = data[:64]
    flash.write_bytes(image)
    before = flash.read_bytes()
    if marker(before)[1] != ord("0"):
        raise RuntimeError("consumed marker required before GC")
    active_before = active_payloads(before)
    home = output / "home.state"
    home_png = output / "home.png"
    boot = run(output / "home.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--max-cycles", "700000000",
               "--save-state", str(home), "--screenshot", str(home_png))
    if "resets: 0 " not in boot or sha(home_png.read_bytes()) != HOME_SHA256:
        raise RuntimeError("partial-stage fixture did not reach Home")
    gc_menu = output / "gc-menu.state"
    menu_png = output / "gc-menu.png"
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(home),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(gc_menu),
               "--screenshot", str(menu_png))
    if "resets: 0 " not in menu or sha(menu_png.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("partial-stage GC menu differs")
    done_png = output / "gc-done.png"
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(gc_menu),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--screenshot", str(done_png))
    if "resets: 0 " not in done or sha(done_png.read_bytes()) != GC_DONE_SHA256:
        raise RuntimeError("partial-stage GarbageCollect did not finish normally")
    compacted = flash.read_bytes()
    if (compacted[SIGNED] != before[SIGNED] or
            active_payloads(compacted) != active_before or
            marker(compacted)[1] != ord("0")):
        raise RuntimeError("GC changed signed bytes, active payloads, or marker")
    new_target = free_header(compacted) - len(data)
    old_prefix_after_gc = compacted[16 + old_target:16 + old_target + 64]
    new_prefix_after_gc = compacted[16 + new_target:16 + new_target + 64]
    before_resume = compacted
    reopened = boot_and_open(output, "after-gc", cli, bundle, flash,
                             expected_color=(0, 255, 0))
    resumed = flash.read_bytes()
    if (resumed[16 + new_target:16 + new_target + 256] != data[:256] or
            marker(resumed)[1] != ord(" ") or
            resumed[SIGNED] != before_resume[SIGNED]):
        raise RuntimeError("post-GC stage did not revalidate and complete")
    allowed = set(range(16 + new_target, 16 + new_target + 256))
    allowed.add(16 + marker(resumed)[0])
    changed = {at for at in range(ARCHIVE.start, ARCHIVE.stop)
               if before_resume[at] != resumed[at]}
    if not changed.issubset(allowed):
        raise RuntimeError("post-GC retry changed unrelated Archive bytes")
    report = {
        "scope": "one disposable GC after host-staged 64-byte prefix",
        "output": str(output),
        "old_target": f"0x{old_target:08x}",
        "new_target": f"0x{new_target:08x}",
        "old_prefix_survived_at_old_address": old_prefix_after_gc == data[:64],
        "prefix_moved_to_new_target": new_prefix_after_gc == data[:64],
        "new_target_erased_before_resume": new_prefix_after_gc == b"\xff" * 64,
        "gc_menu_sha256": sha(menu_png.read_bytes()),
        "gc_done_sha256": sha(done_png.read_bytes()),
        "after_gc_app": reopened,
        "resumed_stage_sha256": sha(resumed[16 + new_target:16 + new_target + 256]),
        "marker_after_resume": marker(resumed)[1],
        "active_archive_payloads_preserved_through_gc": True,
        "signed_unchanged": True,
    }
    (output / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
