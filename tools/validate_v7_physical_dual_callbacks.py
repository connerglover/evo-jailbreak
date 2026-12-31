"""Exercise GD00 and GCFIXC callbacks from a guest-installed GCFIXE image."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_launcher_capacity import read_ram
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_gated_order import reset_ram
from validate_resident_stage_gc import active_hashes
from validate_v7_physical_dual_rebound import E_DATA, digest
from validate_v7_physical_order_dual_migration import (SOURCE, SIGNED, TARGET,
                                                       user_hashes)


def original_user_hashes(image: bytes, names: set[str]) -> set[tuple[str, str]]:
    return {(e.name, digest(image[16 + e.data:16 + e.header + 44]))
            for e in entries(image) if e.status == 255 and e.name in names}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_dir", type=Path)
    parser.add_argument("installed_flash", type=Path)
    parser.add_argument("--guest-installed", action="store_true",
                        help="input was produced by the guarded guest stage installer")
    args = parser.parse_args()
    build_dir = args.build_dir.resolve()
    installed = args.installed_flash.resolve().read_bytes()
    info = json.loads((build_dir / "build-info.json").read_text())
    hook = [e for e in entries(installed) if e.name == "GCFIXE" and e.status == 255]
    old = [e for e in entries(installed) if e.name == "GCFIXD" and e.status == 255]
    if (len(entries(installed)) != 16 or len(hook) != 1 or len(old) != 1 or
            hook[0].data != E_DATA or
            digest(installed[16 + hook[0].data:16 + hook[0].header]) !=
            info["GCFIXE_sha256"]):
        raise RuntimeError("source is not the guest-installed bound E fixture")
    source = SOURCE.read_bytes()
    user_names = {e.name for e in entries(source)
                  if e.status == 255 and e.name != "GCFIXB"}
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-physical-E-callbacks-", dir=ROOT / ".build"))
    gd_flash = output / "gd00.flash"
    gd_flash.write_bytes(installed)
    sent = output / "gd00-sent.state"
    run(output / "gd00-send.txt", str(sender), str(bundle), str(gd_flash),
        str(build_dir / "GD00.8py2"), "GD00", str(sent), "--native-file")
    before = gd_flash.read_bytes()
    target = int(info["GD00_target_vma"], 16)
    carrier = [e for e in entries(before) if e.name == "GD00" and e.status == 255]
    if (len(carrier) != 1 or carrier[0].length != info["GD00_record_length"] or
            before[16 + target:16 + target + 12332] != b"\xff" * 12332):
        raise RuntimeError("GD00 carrier or full target span changed")
    after, home = reset_ram(output, "gd00", gd_flash, sent, bundle, cli)
    marker = int.from_bytes(read_ram(cli, bundle, gd_flash, home,
                                     {"marker": (0x2014065c, 4)})["marker"], "little")
    if (marker != 0x55 or
            after[16 + target:16 + target + 256] !=
            (ROOT / ".build/resident-v7-source-a/candidate/GCFIXD.data.bin").read_bytes()[:256] or
            after[SIGNED] != before[SIGNED] or
            user_hashes(after) != user_hashes(before) or
            after[16 + TARGET:16 + TARGET + 15 * 256] !=
            source[16 + TARGET:16 + TARGET + 15 * 256]):
        raise RuntimeError(f"GCFIXE first-Home GD00 callback failed: {marker:#x}")
    # Follow-up is independent of GD00: start from the pristine installed E.
    stage_bundle = build_dir / "grouped"
    positive = subprocess.run(("python", str(ROOT / "tools/validate_guest_resident_bundle.py"),
                               str(args.installed_flash.resolve()), str(stage_bundle)),
                              cwd=ROOT, capture_output=True, text=True, timeout=900)
    (output / "followup-guest.txt").write_text(positive.stdout + positive.stderr)
    if positive.returncode:
        raise RuntimeError("E-bound GCFIXC follow-up failed; see followup-guest.txt")
    followup = json.loads(positive.stdout)
    final = (Path(followup["output"]) / "working.flash").read_bytes()
    final_old = [e for e in entries(final) if e.name == "GCFIXD" and e.status == 255]
    final_e = [e for e in entries(final) if e.name == "GCFIXE"]
    if (not followup["active_GCFIXC"] or len(final_old) != 1 or
            len(final_e) != 1 or final_e[0].status != 0 or
            final[SIGNED] != source[SIGNED] or
            original_user_hashes(final, user_names) !=
            original_user_hashes(source, user_names) or
            final[16 + TARGET:16 + TARGET + 15 * 256] !=
            source[16 + TARGET:16 + TARGET + 15 * 256]):
        raise RuntimeError("GCFIXC activation changed protected D or user bytes")
    manifest = json.loads((stage_bundle / "manifest.json").read_text())
    damaged_flash = output / "damaged-EVSB.flash"
    damaged_flash.write_bytes(installed)
    for module in manifest["modules"]:
        name = module["name"]
        program = Path(module["file"])
        if name == "EVSB":
            damaged = bytearray(program.read_bytes())
            at = damaged.index(b"PAYLOAD = b'\\x") + len(b"PAYLOAD = b'\\x")
            damaged[at] = ord("f") if damaged[at] != ord("f") else ord("e")
            program = output / "EVSB-damaged.py"
            program.write_bytes(damaged)
        run(output / f"send-{name}.txt", str(sender), str(bundle),
            str(damaged_flash), str(program), name,
            str(output / f"send-{name}.state"), "--archive")
    checkpoint = Path(followup["output"]) / "EVCKPA.py"
    run(output / "send-EVCKPA.txt", str(sender), str(bundle),
        str(damaged_flash), str(checkpoint), "EVCKPA",
        str(output / "send-EVCKPA.state"), "--archive")
    damage_before = damaged_flash.read_bytes()
    free = entries(damage_before)[-1].data - 44
    target_slice = slice(16 + free - 6144, 16 + free + 44)
    if damage_before[target_slice] != b"\xff" * 6188:
        raise RuntimeError("damaged follow-up target was occupied before callback")
    damage_state, damage_screen = output / "damaged.state", output / "damaged.png"
    report = run(output / "damaged.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(damaged_flash), "--keys", "wait=300",
                 "--max-cycles", "3000000000", "--save-state", str(damage_state),
                 "--screenshot", str(damage_screen))
    damage_after = damaged_flash.read_bytes()
    damage_marker = int.from_bytes(read_ram(
        cli, bundle, damaged_flash, damage_state,
        {"marker": (0x2014065c, 4)})["marker"], "little")
    if (damage_marker != 107 or "resets: 0 " not in report or
            digest(damage_screen.read_bytes()) != HOME_SHA256 or
            damage_after[target_slice] != b"\xff" * 6188 or
            damage_after[SIGNED] != damage_before[SIGNED] or
            user_hashes(damage_after) != user_hashes(damage_before) or
            any(e.name == "GCFIXC" and e.status == 255 for e in entries(damage_after))):
        raise RuntimeError("damaged EVSB did not stop before GCFIXC write")
    lifecycle_flash = output / "lifecycle.flash"
    lifecycle_flash.write_bytes(final)
    state, screen = output / "pre-gc.state", output / "pre-gc.png"
    report = run(output / "pre-gc.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(lifecycle_flash), "--keys", "wait=300",
                 "--max-cycles", "700000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    if "resets: 0 " not in report or digest(screen.read_bytes()) != HOME_SHA256:
        raise RuntimeError("E-bound GCFIXC did not cold boot before GC")
    apps = output / "apps-before.png"
    report = run(output / "apps-before.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(lifecycle_flash), "--load-state", str(state),
                 "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                 "--screenshot", str(apps))
    if "resets: 0 " not in report or digest(apps.read_bytes()) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError("E-bound GCFIXC Apps list failed before GC")
    active_before_gc = active_hashes(lifecycle_flash.read_bytes())
    gc_state, menu = output / "gc-menu.state", output / "gc-menu.png"
    report = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(lifecycle_flash), "--load-state", str(state),
                 "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                 "--max-cycles", "2400000000", "--save-state", str(gc_state),
                 "--screenshot", str(menu))
    if "resets: 0 " not in report or digest(menu.read_bytes()) != GC_MENU_SHA256:
        raise RuntimeError("E-bound GCFIXC GC menu failed")
    done = output / "gc-done.png"
    report = run(output / "gc-done.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(lifecycle_flash), "--load-state", str(gc_state),
                 "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                 "--screenshot", str(done))
    compacted = lifecycle_flash.read_bytes()
    retained_d = [e for e in entries(compacted)
                  if e.name == "GCFIXD" and e.status == 255]
    if ("resets: 0 " not in report or digest(done.read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != active_before_gc or
            compacted[SIGNED] != source[SIGNED] or len(retained_d) != 1 or
            compacted[16 + retained_d[0].data:16 + retained_d[0].data + 15 * 256] !=
            source[16 + TARGET:16 + TARGET + 15 * 256] or
            original_user_hashes(compacted, user_names) !=
            original_user_hashes(source, user_names)):
        raise RuntimeError("GC lost the E-bound follow-up, D backup, or original users")
    post_state, post_screen = output / "post-home.state", output / "post-home.png"
    report = run(output / "post-home.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(lifecycle_flash), "--keys", "wait=300",
                 "--max-cycles", "700000000", "--save-state", str(post_state),
                 "--screenshot", str(post_screen))
    if "resets: 0 " not in report or digest(post_screen.read_bytes()) != HOME_SHA256:
        raise RuntimeError("GCFIXC did not cold boot after GC")
    apps = output / "apps-after.png"
    report = run(output / "apps-after.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(lifecycle_flash), "--load-state", str(post_state),
                 "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                 "--screenshot", str(apps))
    if "resets: 0 " not in report or digest(apps.read_bytes()) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError("GCFIXC Apps list failed after GC")
    reset_image, _ = reset_ram(output, "post-gc", lifecycle_flash, post_state,
                               bundle, cli)
    if (active_hashes(reset_image) != active_before_gc or
            reset_image[SIGNED] != source[SIGNED] or
            original_user_hashes(reset_image, user_names) !=
            original_user_hashes(source, user_names)):
        raise RuntimeError("Reset RAM lost active or original user records")
    result = {"GCFIXE_guest_installed": args.guest_installed,
              "record_bytes_match_source_build": True,
              "GD00_first_Home_marker": f"0x{marker:02x}",
              "GCFIXC_followup_active": True,
              "GCFIXE_retired_after_followup": True,
              "GCFIXD_original_GD00_GD14_kept_active": True,
              "GCFIXC_Apps_GC_Reset_RAM": True,
              "damaged_EVSB_marker": f"0x{damage_marker:02x}",
              "damaged_EVSB_zero_GCFIXC_writes": True,
              "user_and_signed_bytes_preserved": True,
              "scope": ("disposable emulator guest install; no physical package"
                        if args.guest_installed else
                        "host-constructed disposable emulator preview; no physical package"),
              "evidence_dir": str(output),
              "followup_evidence_dir": followup["output"]}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
