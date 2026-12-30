"""Stress a measured resident icon and live Apps list across two guest compactions.

Each cycle archives and deletes an unrelated Python variable first, so both
GarbageCollect calls have a fresh retired record to reclaim. Disposable
emulator flash only; this tool never connects to physical hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from probe_evop_runner import boot, launch
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_app_installer import EVO_COLOR_SHA256
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_stage_gc import active_hashes


SELECTED = (0, 255, 255)
IDLE = (0, 105, 214)
ICON_BOX = (23, 167, 87, 231)
EXPECTED_INPUT_SHA256 = "8f1d1b57fda257f94d99776652248e54923816e4599eac7790365e83cdd49354"
V6_INPUT_SHA256 = "9434c5f838a3b3b6fbaa35809eb47444c95b20cb6bdb1bb796587f943aadc751"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_report(report: str, label: str) -> None:
    if "resets: 0 " not in report:
        raise RuntimeError(f"{label}: emulator reset or stopped early")


def retire_churn(output: Path, label: str, sender: Path, bundle: Path,
                 flash: Path, name: str) -> dict:
    source = output / f"{name}.py"
    source.write_text(f"VALUE = '{name}'\r\n", encoding="ascii", newline="")
    before = flash.read_bytes()
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(source), name, str(output / f"{label}-sent.state"), "--archive")
    sent = flash.read_bytes()
    found = [e for e in entries(sent) if e.name == name and e.status == 255]
    if (len(found) != 1 or
            sent[16 + 0x380000:16 + 0x680000] !=
            before[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError(f"{label}: guest Archive transfer failed")
    run(output / f"{label}-delete.txt", str(sender), str(bundle), str(flash),
        "UNUSED", name, str(output / f"{label}-deleted.state"),
        "--delete-python")
    deleted = flash.read_bytes()
    changes = [at for at in range(0x680000, 0x1000000)
               if sent[16 + at] != deleted[16 + at]]
    if changes != [found[0].header + 4] or deleted[16 + changes[0]] != 0:
        raise RuntimeError(f"{label}: deletion changed more than status")
    return {"name": name, "retired_header": found[0].header,
            "physical_records_before_gc": host_chain(deleted)[0]}


def check_icon(selected_path: Path, idle_path: Path,
               reselected_path: Path) -> int:
    selected = Image.open(selected_path).convert("RGB")
    idle = Image.open(idle_path).convert("RGB")
    reselected = Image.open(reselected_path).convert("RGB")
    if (selected.getpixel((55, 180)) != SELECTED or
            idle.getpixel((55, 180)) != IDLE or
            reselected.getpixel((55, 180)) != SELECTED):
        raise RuntimeError("EvoColor accent did not track focus")
    changed = 0
    left, top, right, bottom = ICON_BOX
    for y in range(top, bottom):
        for x in range(left, right):
            a, b, c = (image.getpixel((x, y))
                       for image in (selected, idle, reselected))
            if a != b:
                if (a, b) != (SELECTED, IDLE):
                    raise RuntimeError(f"unexpected icon pixel change at {x},{y}")
                changed += 1
            if c != a:
                raise RuntimeError(f"reselected icon differs at {x},{y}")
    if changed != 1080:
        raise RuntimeError(f"expected 1080 focus pixels, saw {changed}")
    return changed


def collect(output: Path, label: str, cli: Path, bundle: Path,
            flash: Path) -> dict:
    before = flash.read_bytes()
    active_before = active_hashes(before)
    physical_before = host_chain(before)[0]
    home = boot(output, f"{label}-home", cli, bundle, flash)
    menu_state = output / f"{label}-menu.state"
    menu_screen = output / f"{label}-menu.png"
    menu = run(output / f"{label}-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(home),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(menu_state),
               "--screenshot", str(menu_screen))
    require_report(menu, f"{label} GC menu")
    if sha256(menu_screen) != GC_MENU_SHA256:
        raise RuntimeError(f"{label}: GC confirmation screen changed")
    done_state = output / f"{label}-done.state"
    done_screen = output / f"{label}-done.png"
    done = run(output / f"{label}-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(menu_state),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--save-state", str(done_state), "--screenshot", str(done_screen))
    require_report(done, f"{label} GC")
    after = flash.read_bytes()
    physical_after = host_chain(after)[0]
    if (sha256(done_screen) != GC_DONE_SHA256 or
            active_hashes(after) != active_before or
            physical_after >= physical_before or
            after[16 + 0x380000:16 + 0x680000] !=
            before[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError(f"{label}: GC did not preserve active records")

    live_home = output / f"{label}-live-home.state"
    live_screen = output / f"{label}-live-home.png"
    live = run(output / f"{label}-live-home.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(done_state),
               "--keys", "on wait=300", "--max-cycles", "400000000",
               "--save-state", str(live_home), "--screenshot", str(live_screen))
    require_report(live, f"{label} live Home")
    if sha256(live_screen) != HOME_SHA256:
        raise RuntimeError(f"{label}: current RAM did not return to Home")

    apps_flash = output / f"{label}-apps.flash"
    shutil.copyfile(flash, apps_flash)
    apps_screen = output / f"{label}-apps.png"
    apps = run(output / f"{label}-apps.txt", str(cli), "run", str(bundle),
               "--flash-file", str(apps_flash), "--load-state", str(live_home),
               "--keys", APPS_KEYS, "--max-cycles", "2200000000",
               "--screenshot", str(apps_screen))
    require_report(apps, f"{label} live Apps list")
    if sha256(apps_screen) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError(f"{label}: live Apps list changed")

    hover_flash = output / f"{label}-hover.flash"
    shutil.copyfile(flash, hover_flash)
    launch(output, f"{label}-selected", cli, bundle, hover_flash,
           live_home, "down down down down wait=500")
    launch(output, f"{label}-idle", cli, bundle, hover_flash,
           output / f"{label}-selected.state", "up wait=500")
    launch(output, f"{label}-reselected", cli, bundle, hover_flash,
           output / f"{label}-idle.state", "down wait=500")
    changed = check_icon(output / f"{label}-selected.png",
                         output / f"{label}-idle.png",
                         output / f"{label}-reselected.png")
    launch(output, f"{label}-evocolor", cli, bundle, hover_flash,
           output / f"{label}-reselected.state", "enter wait=300")
    if sha256(output / f"{label}-evocolor.png") != EVO_COLOR_SHA256:
        raise RuntimeError(f"{label}: EvoColor failed after GC")
    for trial in (apps_flash, hover_flash):
        if (trial.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                after[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: UI check changed flash")
    return {"physical_before": physical_before,
            "physical_after": physical_after,
            "active_records": sum(active_before.values()),
            "live_apps_list": True, "focus_pixels": changed,
            "evocolor_opened": True, "guest_resets": 0,
            "flash_sha256": hashlib.sha256(after).hexdigest()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path,
                        help="disposable guest-installed GCFIXC flash")
    parser.add_argument("--v6", action="store_true",
                        help="use the measured grouped v6 guest fixture")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    source = args.installed_flash.resolve()
    original = source.read_bytes()
    version = "v6" if args.v6 else "v5"
    expected = V6_INPUT_SHA256 if args.v6 else EXPECTED_INPUT_SHA256
    if hashlib.sha256(original).hexdigest() != expected:
        raise RuntimeError(f"input is not the measured {version} GCFIXC guest fixture")
    output = Path(tempfile.mkdtemp(prefix=f"{version}-gc-hover-churn-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(source, flash)
    hooks = [entry for entry in entries(original)
             if entry.name == "GCFIXC" and entry.status == 255 and
             entry.length == 6144]
    if len(hooks) != 1:
        raise RuntimeError(f"source lacks one active {version} GCFIXC record")
    results = []
    for label, name in (("first", "CHURNONE"), ("second", "CHURNTWO")):
        retired = retire_churn(output, label, sender, bundle, flash, name)
        results.append({"retired": retired,
                        "gc": collect(output, label, cli, bundle, flash)})
    summary = {"input_sha256": hashlib.sha256(original).hexdigest(),
               "cycles": results, "signed_images_unchanged":
               flash.read_bytes()[16 + 0x380000:16 + 0x680000] ==
               original[16 + 0x380000:16 + 0x680000],
               "scope": f"two guest OS GarbageCollect cycles on disposable {version} emulator flash",
               "output": str(output)}
    if not summary["signed_images_unchanged"]:
        raise RuntimeError("signed images changed during stress trial")
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
