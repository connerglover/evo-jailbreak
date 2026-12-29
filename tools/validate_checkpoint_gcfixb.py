"""Check checkpoint append and selection beside an installed GCFIXB hook."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST, build as build_append
from build_checkpoint_select_probe import build as build_select
from install_checkpoint import record
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from probe_current_icon_gc import records
from probe_evop_runner import boot, launch
from validate_archive_chain import host_chain
from validate_archive_wrap import KEYS as PYTHON_KEYS, run
from validate_layout_app_installer import EVO_COLOR_SHA256
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256


SELECTED_SCREEN_SHA256 = "bd40dddfbf238758264c7d4789130275f5f9f5477db3129ac892dce126e51812"


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="checkpoint-gcfixb-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(ROOT / ".build/gc-fix14-tcng4mv1/working.flash", flash)
    before = flash.read_bytes()
    state = records(before)
    if (state["GCFIXA"]["status"] != 0 or
            state["GCFIXB"]["status"] != 255 or
            host_chain(before)[:2] != (16, 14)):
        raise RuntimeError("source is not the guest-installed GCFIXB fixture")
    free = host_chain(before)[2]
    expected_data, expected_header = record("EVCKPA", FIXTURE_MANIFEST, 7, 23)
    if before[16 + free - len(expected_data):16 + free + 44] != \
            b"\xff" * (len(expected_data) + 44):
        raise RuntimeError("checkpoint target is occupied")

    writer, selector = output / "CKAPP.py", output / "CKSCAN.py"
    build_append(writer)
    build_select(selector)
    sent = output / "append-sent.state"
    run(output / "append-send.txt", str(sender), str(bundle), str(flash),
        str(writer), "CKAPP", str(sent))
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("writer transfer changed Archive")
    append_screen = output / "append.png"
    append_report = run(output / "append.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(flash), "--load-state", str(sent),
                        "--keys", PYTHON_KEYS, "--max-cycles", "650000000",
                        "--screenshot", str(append_screen))
    after = flash.read_bytes()
    if ("resets: 0 " not in append_report or
            after[16 + free - len(expected_data):16 + free] != expected_data or
            after[16 + free:16 + free + 44] != expected_header or
            after[16 + 0x380000:16 + free - len(expected_data)] !=
            before[16 + 0x380000:16 + free - len(expected_data)] or
            after[16 + free + 44:16 + 0x1000000] !=
            before[16 + free + 44:16 + 0x1000000]):
        raise RuntimeError("checkpoint append changed unexpected flash bytes")

    cold = boot(output, "cold", cli, bundle, flash)
    launch(output, "evocolor", cli, bundle, flash, cold,
           "down down down down enter wait=300")
    launch(output, "smartpad", cli, bundle, flash, cold,
           "down down down right right enter wait=300")
    if (hashlib.sha256((output / "evocolor.png").read_bytes()).hexdigest() !=
            EVO_COLOR_SHA256 or
            hashlib.sha256((output / "smartpad.png").read_bytes()).hexdigest() !=
            SMARTPAD_OPEN_SHA256):
        raise RuntimeError("checkpoint changed the installed Apps")
    apps_flash = output / "apps.flash"
    shutil.copyfile(flash, apps_flash)
    apps_screen = output / "apps.png"
    apps_report = run(output / "apps.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(apps_flash), "--load-state", str(cold),
                      "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                      "--screenshot", str(apps_screen))
    if ("resets: 0 " not in apps_report or
            hashlib.sha256(apps_screen.read_bytes()).hexdigest() !=
            FIXED_APPS_LIST_SHA256):
        raise RuntimeError("Apps list failed with checkpoint installed")

    selected_flash = output / "select.flash"
    shutil.copyfile(flash, selected_flash)
    selected_sent = output / "select-sent.state"
    run(output / "select-send.txt", str(sender), str(bundle),
        str(selected_flash), str(selector), "CKSCAN", str(selected_sent))
    select_screen = output / "select.png"
    select_report = run(output / "select.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(selected_flash), "--load-state",
                        str(selected_sent), "--keys", PYTHON_KEYS,
                        "--max-cycles", "650000000", "--screenshot",
                        str(select_screen))
    selected_digest = hashlib.sha256(select_screen.read_bytes()).hexdigest()
    if ("resets: 0 " not in select_report or
            selected_digest != SELECTED_SCREEN_SHA256 or
            selected_flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            after[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("checkpoint selection reset or changed flash")
    result = {"free_header_before_append": free,
              "checkpoint_exact_record": True,
              "signed_images_and_other_archive_preserved": True,
              "cold_boot_and_both_apps_open": True,
              "apps_list_without_reset": True,
              "selector_screen_sha256": selected_digest,
              "selector_screen": str(select_screen),
              "scope": "disposable guest GCFIXB flash; no boot handoff or hardware claim",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
