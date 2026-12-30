"""Continue the bounded list-creation lifecycle through guest GC and Reset RAM."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT
from package_resident_bundle_transfer import load_client
from probe_gc_boot_app import active_payloads
from validate_archive_wrap import HOME_SHA256, run
from validate_evop_ram_create_exit import main as validate_live_exit
from validate_evop_save_blob import reset_ram
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
import probe_evop_ram_temp_create as base


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def list_export(output: Path, label: str, cli: Path, bundle: Path,
                flash: Path, state: Path, expected: bytes) -> dict:
    client = load_client()
    directory = output / f"{label}-directory.cbor"
    run(output / f"{label}-directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(directory))
    rows = client.cbor_loads(directory.read_bytes())["data"]
    found = [row for row in rows if row.get("type") == 1 and
             client.directory_display_name(row) == "EVSAV"]
    export_matches = False
    if len(found) == 1:
        native = output / f"{label}-EVSAV.cbor"
        run(output / f"{label}-export.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(state),
            "--usb-get", "hh01/xfr/" + client.variable_resource_name(found[0]),
            "--usb-out", str(native))
        export_matches = client.cbor_loads(native.read_bytes())["data"] == expected
    return {"count": len(found), "stock_export_match": export_matches}


def step(output: Path, label: str, cli: Path, bundle: Path, flash: Path,
         state: Path, keys: str, cycles: int, resets: int) -> tuple[Path, str]:
    new_state, png = output / f"{label}.state", output / f"{label}.png"
    report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", keys, "--max-cycles", str(cycles),
                 "--save-state", str(new_state), "--screenshot", str(png))
    if f"resets: {resets} " not in report:
        raise RuntimeError(f"{label}: guest reset count changed")
    return new_state, sha(png)


def main() -> None:
    with contextlib.redirect_stdout(io.StringIO()):
        live = validate_live_exit()
    source = Path(live["evidence_dir"])
    output = Path(tempfile.mkdtemp(prefix="evop-ram-create-gc-reset-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(source / "working.flash", flash)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    expected = load_client().cbor_loads(base.EXPECTED_FILE.read_bytes()[:-2])["data"]

    menu, menu_hash = step(output, "gc-menu", cli, bundle, flash,
                           source / "second-home.state",
                           "2nd 0 " + "down " * 94 + "enter enter wait=300",
                           2400000000, 0)
    if menu_hash != GC_MENU_SHA256:
        raise RuntimeError("GC confirmation screen changed")
    before_gc = flash.read_bytes()
    done, done_hash = step(output, "gc-done", cli, bundle, flash, menu,
                           "down enter wait=1000", 1000000000, 0)
    compacted = flash.read_bytes()
    if (done_hash != GC_DONE_SHA256 or
            active_payloads(compacted) != active_payloads(before_gc) or
            compacted[16 + 0x380000:16 + 0x680000] !=
            before_gc[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("GC changed App/user payloads or signed images")
    gc_home, gc_home_hash = step(output, "gc-home", cli, bundle, flash, done,
                                 "on wait=300", 400000000, 0)
    gc_active, gc_active_hash = step(output, "gc-active", cli, bundle, flash, gc_home,
                                     "down down down down enter wait=300 up wait=300",
                                     600000000, 0)
    gc_exit, gc_exit_hash = step(output, "gc-exit", cli, bundle, flash, gc_active,
                                 "yequ wait=300", 400000000, 0)
    gc_list = list_export(output, "post-gc", cli, bundle, flash, gc_exit, expected)
    if (gc_home_hash != HOME_SHA256 or gc_exit_hash != HOME_SHA256 or
            Image.open(output / "gc-active.png").convert("RGB").getpixel((100, 100)) !=
            (0, 0, 255) or gc_list != {"count": 1, "stock_export_match": True}):
        raise RuntimeError("post-GC App or RAM list lifecycle failed")

    reset_home = reset_ram(output, cli, bundle, flash)
    reset_list = list_export(output, "post-reset-before-create", cli, bundle,
                             flash, reset_home, expected)
    reset_create, reset_create_hash = step(
        output, "reset-create", cli, bundle, flash, reset_home,
        "down down down down enter wait=300 up wait=300", 700000000, 1)
    reset_relaunch, reset_relaunch_hash = step(
        output, "reset-relaunch", cli, bundle, flash, reset_create,
        "down down down down enter wait=300 up wait=300", 700000000, 1)
    reset_exit, reset_exit_hash = step(output, "reset-exit", cli, bundle, flash,
                                       reset_relaunch, "yequ wait=300", 400000000, 1)
    recreated = list_export(output, "post-reset-recreated", cli, bundle,
                             flash, reset_exit, expected)
    if (reset_list["count"] != 0 or reset_create_hash != HOME_SHA256 or
            Image.open(output / "reset-relaunch.png").convert("RGB").getpixel((100, 100)) !=
            (0, 0, 255) or reset_exit_hash != HOME_SHA256 or
            recreated != {"count": 1, "stock_export_match": True} or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            compacted[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("post-Reset RAM recreation or relaunch failed")
    result = {"live_exit": live, "gc_done_sha256": done_hash,
              "gc_active_sha256": gc_active_hash,
              "post_gc_list": gc_list,
              "post_reset_list_initially_absent": reset_list["count"] == 0,
              "post_reset_recreated_list": recreated,
              "post_reset_second_launch_sha256": reset_relaunch_hash,
              "post_gc_and_reset_ram_home_exit": True,
              "active_archive_payloads_preserved_by_gc": True,
              "signed_images_preserved_by_gc": True,
              "reset_ram_preserved_compacted_archive_and_signed_images": True,
              "scope": "disposable emulator only; no calculator access",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
