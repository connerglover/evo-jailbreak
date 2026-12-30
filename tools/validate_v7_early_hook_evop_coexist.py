"""Exercise an EVOP carrier beside the guest-installed early GD00 decoder."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from probe_evop_runner import boot, launch
from validate_archive_wrap import HOME_SHA256, run
from validate_gc_hover_icon import rgb565
from validate_resident_stage_gc import active_hashes
from validate_v7_rebased_early_hook_reset import digest


SOURCE = ROOT / ".build/v7-transferable-early-hook-2lbdf853/valid.flash"
SOURCE_SHA = "fa12169ceed640eb2d8d58fcea8c14120a2ac815b503bd23239af7f8ed83ff8c"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
TARGET = 0x00FB9E50
SELECTED, IDLE = rgb565(0x07ff), rgb565(0x035a)


def check_focus(selected: Image.Image, idle: Image.Image,
                restored: Image.Image) -> int:
    if (selected.getpixel((55, 180)) != SELECTED or
            idle.getpixel((55, 180)) != IDLE or
            restored.getpixel((55, 180)) != SELECTED):
        raise RuntimeError("selected/idle icon colors differ")
    changed = 0
    for y in range(167, 231):
        for x in range(23, 87):
            a, b, c = (image.getpixel((x, y))
                       for image in (selected, idle, restored))
            if a != b:
                changed += 1
                if (a, b) != (SELECTED, IDLE):
                    raise RuntimeError("unexpected icon pixel change")
            if c != a:
                raise RuntimeError("icon did not restore on reselection")
    if changed != 1080:
        raise RuntimeError(f"focus changed {changed} icon pixels")
    return changed


def check_program(output: Path, label: str, cli: Path, bundle: Path,
                  flash: Path) -> tuple[Path, int]:
    home = boot(output, f"{label}-home", cli, bundle, flash)
    selected = launch(output, f"{label}-selected", cli, bundle, flash, home,
                      "down down down down wait=500")
    idle = launch(output, f"{label}-idle", cli, bundle, flash,
                  output / f"{label}-selected.state", "up wait=500")
    again = launch(output, f"{label}-reselected", cli, bundle, flash,
                   output / f"{label}-idle.state", "down wait=500")
    focus_count = check_focus(selected, idle, again)
    opened = launch(output, f"{label}-open", cli, bundle, flash,
                    output / f"{label}-reselected.state", "enter wait=300")
    if opened.getpixel((10, 10)) != (0, 0, 165) or \
            opened.getpixel((150, 80)) != (0, 255, 255):
        raise RuntimeError(f"{label}: archived EVOP carrier did not open")
    red = launch(output, f"{label}-up", cli, bundle, flash,
                 output / f"{label}-open.state", "up wait=300")
    if red.getpixel((10, 10)) != (255, 0, 0) or \
            red.getpixel((150, 80)) != (255, 255, 0):
        raise RuntimeError(f"{label}: EVOP key callback changed")
    launch(output, f"{label}-exit", cli, bundle, flash,
           output / f"{label}-up.state", "yequ wait=300")
    if digest((output / f"{label}-exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError(f"{label}: EVOP program did not exit Home")
    return output / f"{label}-exit.state", focus_count


def main() -> None:
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA:
        raise RuntimeError("pinned guest GD00 resume flash changed")
    before_names = {item.name for item in entries(source)
                    if item.status == 255}
    if (len(entries(source)) != 16 or "GCFIXD" not in before_names or
            "GD00" not in before_names or "COLTOG" in before_names or
            source[16 + TARGET:16 + TARGET + 256] == b"\xff" * 256):
        raise RuntimeError("source lacks completed early GD00 stage")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-early-evop-coexist-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(source)
    carrier = output / "COLTOG.py"
    build_program(ROOT / "sdk/examples/color_toggle.c",
                  output / "color_toggle.evop", carrier)
    run(output / "send-carrier.txt", str(sender), str(bundle), str(flash),
        str(carrier), "COLTOG", str(output / "carrier-sent.state"), "--archive")
    after_carrier = flash.read_bytes()
    (output / "after-carrier.flash").write_bytes(after_carrier)
    if (after_carrier[SIGNED] != source[SIGNED] or
            len(entries(after_carrier)) != 17 or
            len([item for item in entries(after_carrier)
                 if item.name == "COLTOG" and item.status == 255]) != 1 or
            sum((active_hashes(after_carrier) - active_hashes(source)).values()) != 1 or
            active_hashes(source) - active_hashes(after_carrier)):
        raise RuntimeError("EVOP carrier transfer changed signed bytes or Archive layout")
    active_before_gc = active_hashes(after_carrier)
    _, selected_delta = check_program(output, "before-gc", cli, bundle, flash)
    after_run = flash.read_bytes()
    if (after_run[SIGNED] != source[SIGNED] or
            active_hashes(after_run) != active_before_gc):
        raise RuntimeError("EVOP launch or exit changed signed images or active Archive")
    gc_report = json.loads(run(output / "gc-check.txt", "python",
                               str(ROOT / "tools/validate_resident_gc_final_gc.py"),
                               "--source", str(flash), "--expected-hook", "GCFIXD"))
    if not gc_report["gc_preserved_active_records"] or \
            not gc_report["apps_list_before_and_after_gc"]:
        raise RuntimeError("Apps list or active records failed across GC")
    compacted = Path(gc_report["output"]) / "working.flash"
    after_gc = compacted.read_bytes()
    if (after_gc[SIGNED] != source[SIGNED] or
            active_hashes(after_gc) != active_before_gc):
        raise RuntimeError("GC changed signed images or active Archive payloads")
    _, post_delta = check_program(output, "after-gc", cli, bundle, compacted)
    if active_hashes(compacted.read_bytes()) != active_before_gc:
        raise RuntimeError("post-GC EVOP run changed Archive")
    result = {"source_sha256": SOURCE_SHA,
              "completed_GD00_block": True,
              "early_hook_and_EVOP_carrier_coexisted": True,
              "carrier_screen_and_key_callback_passed": True,
              "Y_exit_to_Home_passed": True,
              "pre_and_post_GC_focus_changed_pixels": [selected_delta, post_delta],
              "gc_evidence_dir": gc_report["output"],
              "signed_and_active_archive_preserved": True,
              "final_GCFIXC_followup_runner_not_tested": True,
              "scope": "disposable guest early hook and EVOP carrier; no physical or complete v7 installer",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
