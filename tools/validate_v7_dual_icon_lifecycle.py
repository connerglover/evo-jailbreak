"""Check selected and idle icons through GC and Reset RAM on final dual guest flash.

The input is the saved, guest-installed GD17 -> D -> E -> GCFIXC image. This
script copies it and runs no installer stage or physical USB command.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from validate_archive_wrap import run
from validate_resident_gated_order import reset_ram
from validate_resident_stage_gc import active_hashes
from validate_v7_physical_order_dual_migration import SIGNED, SOURCE, user_hashes


SOURCE_FINAL = ROOT / ".build/guest-resident-bundle-_vrw0dtl/working.flash"
SOURCE_SHA256 = "25e6c9816166c7e81458c37b33e54856e11ee82e048dcd2b09426b8ab463a616"
ICON_RECT = (23, 167, 87, 231)
EXPECTED_SELECTED = (0, 255, 255)
EXPECTED_IDLE = (0, 105, 214)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_python(output: Path, label: str, *args: str) -> dict:
    result = subprocess.run((sys.executable, *args), cwd=ROOT,
                            capture_output=True, text=True, timeout=600)
    (output / f"{label}.txt").write_text(result.stdout + result.stderr,
                                           encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{label} failed; inspect {output / (label + '.txt')}")
    return json.loads(result.stdout)


def crop(path: Path) -> bytes:
    return Image.open(path).convert("RGB").crop(ICON_RECT).tobytes()


def sample_icon(output: Path, label: str, flash: Path,
                bundle: Path, cli: Path) -> dict:
    result = run_python(output, label, str(ROOT / "tools/validate_gc_hover_icon.py"),
                        str(flash))
    if (result["selected_rgb"] != list(EXPECTED_SELECTED) or
            result["idle_rgb"] != list(EXPECTED_IDLE) or
            result["changed_icon_pixels"] != 1080 or
            not result["archive_unchanged"]):
        raise RuntimeError(f"{label}: focus colors or changed pixels differ")
    evidence = Path(result["evidence_dir"])
    selected = crop(evidence / "selected.png")
    idle = crop(evidence / "idle.png")
    if selected == idle or crop(evidence / "reselected.png") != selected:
        raise RuntimeError(f"{label}: focus crop did not restore")
    previous = evidence / "idle.state"
    for index, duration in enumerate((100, 300, 700), 1):
        state = output / f"{label}-idle-{index}.state"
        screen = output / f"{label}-idle-{index}.png"
        report = run(output / f"{label}-idle-{index}.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(evidence / "working.flash"),
                     "--load-state", str(previous), "--keys", f"wait={duration}",
                     "--max-cycles", "600000000", "--save-state", str(state),
                     "--screenshot", str(screen))
        if "resets: 0 " not in report or crop(screen) != idle:
            raise RuntimeError(f"{label}: idle icon changed after {duration} ms")
        previous = state
    if (evidence / "working.flash").read_bytes()[16 + 0x380000:16 + 0x1000000] != \
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError(f"{label}: icon sampling changed persistent flash")
    return {"selected_crop_sha256": digest(selected),
            "idle_crop_sha256": digest(idle),
            "changed_pixels": result["changed_icon_pixels"],
            "idle_samples_stable": 3, "evidence_dir": str(evidence)}


def apps_list(output: Path, label: str, flash: Path, home: Path,
              bundle: Path, cli: Path, expected_resets: int) -> None:
    screenshot = output / f"{label}-apps.png"
    report = run(output / f"{label}-apps.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(home),
                 "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                 "--screenshot", str(screenshot))
    if f"resets: {expected_resets} " not in report or digest(screenshot.read_bytes()) != \
            FIXED_APPS_LIST_SHA256:
        raise RuntimeError(f"{label}: Apps list changed")


def main() -> None:
    source = SOURCE_FINAL.read_bytes()
    original = SOURCE.read_bytes()
    names = {row.name for row in entries(original)
             if row.status == 255 and row.name != "GCFIXB"}
    users = {(row.name, digest(source[16 + row.data:16 + row.header + 44]))
             for row in entries(source) if row.status == 255 and row.name in names}
    expected_users = {(row.name, digest(original[16 + row.data:16 + row.header + 44]))
                      for row in entries(original) if row.status == 255 and row.name in names}
    hooks = {(row.name, row.status) for row in entries(source)
             if row.name in ("GCFIXD", "GCFIXE", "GCFIXC")}
    if (digest(source) != SOURCE_SHA256 or users != expected_users or
            len(users) != 13 or hooks != {("GCFIXD", 255), ("GCFIXE", 0),
                                         ("GCFIXC", 255)} or
            source[SIGNED] != original[SIGNED]):
        raise RuntimeError("saved final guest image or original users differ")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-dual-icon-lifecycle-", dir=ROOT / ".build"))
    before_flash = output / "before.flash"
    before_flash.write_bytes(source)
    before = sample_icon(output, "before", before_flash, bundle, cli)

    gc = run_python(output, "gc", str(ROOT / "tools/validate_resident_gc_final_gc.py"),
                    "--source", str(before_flash), "--expected-hook", "GCFIXC",
                    "--expected-length", "6144")
    if not all((gc["gc_preserved_active_records"], gc["signed_images_unchanged"],
                gc["cold_home_before_and_after_gc"],
                gc["apps_list_before_and_after_gc"])):
        raise RuntimeError("GC lifecycle validator did not pass")
    gc_evidence = Path(gc["output"])
    gc_flash = output / "after-gc.flash"
    shutil.copyfile(gc_evidence / "working.flash", gc_flash)
    compacted = gc_flash.read_bytes()
    if (active_hashes(compacted) != active_hashes(source) or
            compacted[SIGNED] != source[SIGNED] or
            user_hashes(compacted) != user_hashes(source)):
        raise RuntimeError("GC changed active, signed, or user content")
    after_gc = sample_icon(output, "after-gc", gc_flash, bundle, cli)

    reset_bytes, reset_home = reset_ram(output, "after-gc", gc_flash,
                                        gc_evidence / "post.state", bundle, cli)
    if (active_hashes(reset_bytes) != active_hashes(source) or
            reset_bytes[SIGNED] != source[SIGNED] or
            user_hashes(reset_bytes) != user_hashes(source)):
        raise RuntimeError("Reset RAM changed active, signed, or user content")
    apps_list(output, "after-reset", gc_flash, reset_home, bundle, cli, 1)
    after_reset = sample_icon(output, "after-reset", gc_flash, bundle, cli)
    crops = (before, after_gc, after_reset)
    if (len({row["selected_crop_sha256"] for row in crops}) != 1 or
            len({row["idle_crop_sha256"] for row in crops}) != 1):
        raise RuntimeError("focus icon pixels changed across GC or Reset RAM")
    result = {"source_sha256": SOURCE_SHA256,
              "before": before, "after_gc": after_gc,
              "after_reset": after_reset,
              "apps_list_before_after_gc_and_after_reset": True,
              "active_archive_signed_and_user_content_preserved": True,
              "scope": "saved disposable GD17-to-D-to-E-to-GCFIXC emulator fixture; no installer or COM4",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
