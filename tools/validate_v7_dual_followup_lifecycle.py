"""Check the saved transferable GCFIXC guest result through GC and Reset RAM.

Starts at the already installed post-follow-up flash. Every emulator operation
uses a disposable copy; this does not replay the 45-stage bootstrap or use USB.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from validate_archive_wrap import HOME_SHA256, run
from validate_resident_gated_order import reset_ram
from validate_resident_stage_gc import active_hashes
from validate_v7_transferable_early_hook import SOURCE as ORIGINAL


REPORT = ROOT / ".build/v7-dual-transferable-zivrsxl8/summary.json"
SOURCE_SHA256 = "ffefefd565eb9bc2062a446e1fe3433f6adf3c9b5011c880061c8fffccfb0d1b"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def original_user_hashes(image: bytes) -> Counter[str]:
    return Counter(digest(image[16 + item.data:16 + item.header + 44])
                   for item in entries(image)
                   if item.status == 255 and item.name != "GCFIXB")


def check_archive(image: bytes, expected: Counter[str], users: Counter[str],
                  signed: bytes, label: str) -> None:
    active = active_hashes(image)
    if (active != expected or users - active or image[SIGNED] != signed or
            len([item for item in entries(image)
                 if item.name == "GCFIXC" and item.status == 255 and
                 item.length == 6144]) != 1):
        raise RuntimeError(f"{label}: active Archive, GCFIXC, or signed bytes changed")


def main() -> dict:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    source_path = Path(report["positive_guest_evidence_dir"]) / "working.flash"
    source = source_path.read_bytes()
    original = ORIGINAL.read_bytes()
    users = original_user_hashes(original)
    if (digest(source) != SOURCE_SHA256 or len(users) != 13 or
            not report.get("GCFIXC_active") or not report.get("GCFIXD_retired")):
        raise RuntimeError("saved positive GCFIXC guest fixture differs")
    expected = active_hashes(source)
    signed = source[SIGNED]
    check_archive(source, expected, users, signed, "source")

    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-dual-followup-lifecycle-", dir=ROOT / ".build"))
    gc_result = json.loads(run(output / "gc-validator.txt", "python",
                               str(ROOT / "tools/validate_resident_gc_final_gc.py"),
                               "--source", str(source_path),
                               "--expected-hook", "GCFIXC"))
    gc_dir = Path(gc_result["output"])
    flash = gc_dir / "working.flash"
    compacted = flash.read_bytes()
    if (not gc_result["gc_preserved_active_records"] or
            not gc_result["apps_list_before_and_after_gc"] or
            not gc_result["cold_home_before_and_after_gc"]):
        raise RuntimeError("GCFIXC GC, Apps list, or cold Home failed")
    check_archive(compacted, expected, users, signed, "post-GC")

    focus = json.loads(run(output / "focus-post-gc.txt", "python",
                           str(ROOT / "tools/validate_gc_hover_icon.py"), str(flash)))
    if (focus["selected_rgb"] != [0, 255, 255] or
            focus["idle_rgb"] != [0, 105, 214] or
            focus["changed_icon_pixels"] != 1080 or
            not focus["archive_unchanged"]):
        raise RuntimeError("post-GC selected and idle icon differed")
    check_archive(flash.read_bytes(), expected, users, signed, "post-GC focus")

    after_reset, _ = reset_ram(output, "post-gc", flash,
                               gc_dir / "post.state", bundle, cli)
    check_archive(after_reset, expected, users, signed, "post-GC Reset RAM")
    cold_state = output / "cold-after-reset.state"
    cold_screen = output / "cold-after-reset.png"
    cold_report = run(output / "cold-after-reset.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--keys", "wait=300",
                      "--max-cycles", "700000000", "--save-state", str(cold_state),
                      "--screenshot", str(cold_screen))
    if ("resets: 0 " not in cold_report or
            digest(cold_screen.read_bytes()) != HOME_SHA256):
        raise RuntimeError("cold boot after GCFIXC Reset RAM did not reach Home")
    apps_screen = output / "apps-after-reset.png"
    apps_report = run(output / "apps-after-reset.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(cold_state),
                      "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                      "--screenshot", str(apps_screen))
    if ("resets: 0 " not in apps_report or
            digest(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256):
        raise RuntimeError("Apps list after GCFIXC Reset RAM changed")
    check_archive(flash.read_bytes(), expected, users, signed, "post-reset Apps list")
    focus_reset = json.loads(run(output / "focus-post-reset.txt", "python",
                                 str(ROOT / "tools/validate_gc_hover_icon.py"),
                                 str(flash)))
    if (focus_reset["selected_rgb"] != focus["selected_rgb"] or
            focus_reset["idle_rgb"] != focus["idle_rgb"] or
            focus_reset["changed_icon_pixels"] != 1080):
        raise RuntimeError("selected and idle icon changed after Reset RAM")
    check_archive(flash.read_bytes(), expected, users, signed, "post-reset focus")
    result = {
        "scope": "saved GCFIXC emulator guest fixture; no hardware or 45-stage replay",
        "source_sha256": SOURCE_SHA256,
        "active_records": sum(expected.values()),
        "original_user_records_preserved": sum(users.values()),
        "gc_and_apps_list": "passed before and after compaction",
        "reset_ram_and_cold_boot": "passed",
        "apps_list_after_reset": "passed",
        "selected_idle_icon_pixels_changed": [focus["changed_icon_pixels"],
                                               focus_reset["changed_icon_pixels"]],
        "signed_and_active_archive_preserved": True,
        "gc_evidence_dir": str(gc_dir),
        "focus_evidence_dirs": [focus["evidence_dir"], focus_reset["evidence_dir"]],
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
