"""Emulator-only one-run GC data, commit, and deferred Reset RAM trial.

The source already has the EVCKPA checkpoint and GCFIXB hook. This does not
establish a hardware-safe or self-provisioning installer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

import cbor2

from archive_checkpoint_scan import entries, python_source, select
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_checkpoint_append_probe import FIXTURE_MANIFEST, build as build_checkpoint
from build_dynamic_gc_finalize import build as build_finalizer
from build_dynamic_gc_reset import build as build_guarded_reset
from build_dynamic_gc_stage import build as build_data_stage
from build_gc_boot_record import build as build_record
from build_segmented_app_installer import fnv1a
from dynamic_gc_package_manifest import manifest_digest, verify_index, write_index
from probe_current_icon_gc import records
from probe_deferred_ram_reset import SOURCE as RESET_SOURCE
from probe_dynamic_gc_bootstrap import (CONTROL_RESUMABLE, resumable_launcher_source,
                                        self_provision_control)
from probe_launcher_capacity import read_ram
from install_checkpoint import record as checkpoint_record
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_layout_app_installer import RAM_CLEARED_SHA256


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pause-after", type=int, default=-1,
                        help="stop after this data stage, then relaunch from Archive")
    parser.add_argument("--self-provision", action="store_true",
                        help="append EVCKPA from an archived module in the same run")
    parser.add_argument("--modules-flash", type=Path,
                        help="resume from verified flash with 24 data modules, optionally reset and finalizer")
    args = parser.parse_args()
    if args.pause_after < -1 or args.pause_after >= 24:
        parser.error("--pause-after must be -1 or an index from 0 through 23")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="dynamic-gc-one-reset-", dir=ROOT / ".build"))
    source = args.modules_flash or (ROOT / ".build/gc-fix14-tcng4mv1/working.flash"
              if args.self_provision else
              ROOT / ".build/checkpoint-gcfixb-cbohux91/working.flash")
    flash = output / "working.flash"
    shutil.copyfile(source, flash)
    source_chain = host_chain(flash.read_bytes())[:2]
    data_chain = (40, 38) if args.self_provision else (41, 39)
    extras_pretransferred = bool(args.modules_flash and
                                 source_chain == (data_chain[0] + 2,
                                                  data_chain[1] + 2))
    valid_chains = ({data_chain, (data_chain[0] + 2, data_chain[1] + 2)}
                    if args.modules_flash else
                    {(16, 14) if args.self_provision else (17, 15)})
    source_bytes = flash.read_bytes()
    checkpoint_manifest = (manifest_digest(source_bytes) if args.self_provision
                           else FIXTURE_MANIFEST)
    if source_chain not in valid_chains or \
            (select(source_bytes, checkpoint_manifest) is not None) == args.self_provision:
        raise RuntimeError("source checkpoint state differs from requested trial")
    expected_data, _, _ = build_record(output / "record-build", runner=True,
                                       restore_15=True,
                                       checkpoint_manifest=checkpoint_manifest)
    expected_data = bytearray(expected_data)
    expected_data[20:28] = b"GCFIXC\0\0"
    modules = {}
    for block in range(24):
        name = f"DYSTG{block}"
        module = output / f"{name}.py"
        build_data_stage(module, block, module_only=True,
                         record_data=expected_data,
                         checkpoint_manifest=checkpoint_manifest)
        modules[name] = module

    finalizer = output / "DYFIN.py"
    final_info = build_finalizer(finalizer, module_only=True,
                                 distinguish_complete=args.self_provision,
                                 checkpoint_manifest=checkpoint_manifest)
    modules["DYFIN"] = finalizer
    reset_module = output / "DYRESET.py"
    if args.self_provision:
        build_guarded_reset(
            reset_module, checkpoint_manifest=checkpoint_manifest,
            old_retired_fnv=int(final_info["old_retired_fnv"], 16),
            new_record_fnv=int(final_info["record_fnv"], 16))
    else:
        reset_source = output / "reset.S"
        reset_source.write_text(RESET_SOURCE, encoding="ascii")
        reset_payload, _ = compile_payload(reset_source, output / "native-reset")
        reset_module.write_text(
            "# Emulator-only deferred RAM-clear request.\nPAYLOAD = " +
            bytes_literal(reset_payload) + "\n", encoding="ascii")
    modules["DYRESET"] = reset_module
    if args.self_provision:
        checkpoint_module = output / "DYCKP.py"
        build_checkpoint(checkpoint_module, module_only=True,
                         require_gcfixb=True,
                         manifest_sha256=checkpoint_manifest)
        modules["DYCKP"] = checkpoint_module
    controller = output / "DYCTRL.py"
    controller.write_text(self_provision_control() if args.self_provision else
                          CONTROL_RESUMABLE, encoding="ascii")
    modules["DYCTRL"] = controller
    index_file = output / "package-manifest.json"
    if args.self_provision:
        write_index(index_file, source_bytes, modules)
    for name in (*[f"DYSTG{block}" for block in range(24)],
                 "DYRESET", "DYFIN", "DYCKP", "DYCTRL"):
        if name == "DYCKP" and not args.self_provision:
            continue
        if args.self_provision:
            verify_index(index_file, source_bytes, modules)
        if args.modules_flash and (name.startswith("DYSTG") or
                                   extras_pretransferred and name in ("DYRESET", "DYFIN")):
            current = flash.read_bytes()
            matches = [e for e in entries(current)
                       if e.name == name and e.status == 255 and e.type_id == 17]
            if len(matches) != 1 or python_source(current, matches[0]) != modules[name].read_bytes():
                raise RuntimeError(f"resumed module {name} differs")
        else:
            run(output / f"{name}-send.txt", str(sender), str(bundle), str(flash),
                str(modules[name]), name, str(output / f"{name}-sent.state"),
                "--archive")
        if name == "DYSTG23":
            expected_data_chain = ((data_chain[0] + 2, data_chain[1] + 2)
                                   if extras_pretransferred else data_chain)
            if host_chain(flash.read_bytes())[:2] != expected_data_chain:
                raise RuntimeError("24 data module transfers did not extend Archive")
    before = flash.read_bytes()
    chain = host_chain(before)
    if chain[:2] != (44, 42):
        raise RuntimeError(f"archived module chain changed: {chain}")
    checkpoint_data, checkpoint_header = checkpoint_record(
        "EVCKPA", checkpoint_manifest, 7, 23)
    checkpoint_span = len(checkpoint_data) + len(checkpoint_header)
    header = chain[2] - (checkpoint_span if args.self_provision else 0)
    start = header - 6144
    if before[16 + start:16 + chain[2] + 44] != \
            b"\xff" * (chain[2] + 44 - start):
        raise RuntimeError("one-run target occupied")
    old_header = records(before)["GCFIXB"]["header"]
    launcher = output / "DYRUN.py"
    launcher.write_text(resumable_launcher_source(args.pause_after),
                        encoding="ascii")
    sent = output / "launcher-sent.state"
    run(output / "launcher-send.txt", str(sender), str(bundle), str(flash),
        str(launcher), "DYRUN", str(sent))
    sent_flash = flash.read_bytes()
    if sent_flash[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("RAM launcher transfer changed signed images or Archive")
    if args.pause_after >= 0:
        paused_state = output / "paused.state"
        paused_screen = output / "paused.png"
        paused_report = run(output / "paused.txt", str(cli), "run", str(bundle),
                            "--flash-file", str(flash), "--load-state", str(sent),
                            "--keys", KEYS, "--max-cycles", "1200000000",
                            "--save-state", str(paused_state),
                            "--screenshot", str(paused_screen))
        paused = flash.read_bytes()
        written = (args.pause_after + 1) * 256
        preserved_at = chain[2] + 44 if args.self_provision else header + 44
        if ("resets: 0 " not in paused_report or
                paused[16 + start:16 + start + written] != expected_data[:written] or
                paused[16 + start + written:16 + header + 44] !=
                b"\xff" * (6144 + 44 - written) or
                (args.self_provision and
                 paused[16 + chain[2] - len(checkpoint_data):
                        16 + chain[2] + 44] !=
                 checkpoint_data + checkpoint_header) or
                paused[16 + old_header + 4] != 255 or
                before[16 + 0x380000:16 + start] !=
                paused[16 + 0x380000:16 + start] or
                before[16 + preserved_at:16 + 0x1000000] !=
                paused[16 + preserved_at:16 + 0x1000000]):
            raise RuntimeError("deliberate interruption changed unexpected flash")
        (output / "paused.flash").write_bytes(paused)
        resume_launcher = output / "DYRESUME.py"
        resume_launcher.write_text(resumable_launcher_source(), encoding="ascii")
        blocked_flash = output / "blocked.flash"
        damaged = bytearray(paused)
        damaged[16 + start + written] = 0
        blocked_flash.write_bytes(damaged)
        blocked_sent = output / "blocked-sent.state"
        run(output / "blocked-send.txt", str(sender), str(bundle),
            str(blocked_flash), str(resume_launcher), "DYBLOCK",
            str(blocked_sent))
        blocked_before = blocked_flash.read_bytes()
        blocked_screen = output / "blocked.png"
        blocked_report = run(output / "blocked.txt", str(cli), "run",
                             str(bundle), "--flash-file", str(blocked_flash),
                             "--load-state", str(blocked_sent), "--keys", KEYS,
                             "--max-cycles", "1600000000",
                             "--screenshot", str(blocked_screen))
        if ("resets: 0 " not in blocked_report or
                blocked_before[16 + 0x380000:16 + 0x1000000] !=
                blocked_flash.read_bytes()[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError("damaged interrupted install wrote flash or reset")
        sent = output / "resume-sent.state"
        run(output / "resume-send.txt", str(sender), str(bundle), str(flash),
            str(resume_launcher), "DYRESUME", str(sent))
        if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
                paused[16 + 0x380000:16 + 0x1000000]:
            raise RuntimeError("resume launcher transfer changed flash")
    screen = output / "cleared.png"
    state = output / "cleared.state"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "1600000000",
                 "--save-state", str(state), "--screenshot", str(screen))
    after = flash.read_bytes()
    data, meta, _ = build_record(output / "record", runner=True, restore_15=True,
                                 checkpoint_manifest=checkpoint_manifest)
    data, meta = bytearray(data), bytearray(meta)
    data[20:28] = b"GCFIXC\0\0"
    struct.pack_into("<8H", meta, 28,
                     *(0xE800 + ord(ch) - ord("A") for ch in "GCFIXC"), 0, 0)
    chosen = select(after, checkpoint_manifest)
    preserved_at = chain[2] + 44 if args.self_provision else header + 44
    if ("resets: 1 " not in report or
            hashlib.sha256(screen.read_bytes()).hexdigest() != RAM_CLEARED_SHA256 or
            after[16 + start:16 + header] != data or
            after[16 + header:16 + header + 44] != meta or
            (args.self_provision and
             after[16 + chain[2] - len(checkpoint_data):
                   16 + chain[2] + 44] !=
             checkpoint_data + checkpoint_header) or
            after[16 + old_header + 4] != 0 or
            before[16 + 0x380000:16 + start] !=
            after[16 + 0x380000:16 + start] or
            before[16 + preserved_at:16 + old_header + 4] !=
            after[16 + preserved_at:16 + old_header + 4] or
            before[16 + old_header + 5:16 + 0x1000000] !=
            after[16 + old_header + 5:16 + 0x1000000] or
            host_chain(after) != (45 + int(args.self_provision),
                                  42 + int(args.self_provision), start - 44) or
            fnv1a(after[16 + start:16 + header + 44]) !=
            int(final_info["record_fnv"], 16) or
            chosen is None or (chosen.next_stage, chosen.sequence) != (7, 23)):
        raise RuntimeError("one-run install/reset changed unexpected flash or screen")
    ram = read_ram(cli, bundle, flash, state,
                   {"checkpoint": (0x20140658, 4)})
    tag = int.from_bytes(ram["checkpoint"], "little")
    if tag != 0x02002E0F:
        raise RuntimeError(f"checkpoint selector returned {tag:#x}")
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/inf/res?name=directory", "--usb-out", str(directory))
    directory_entries = cbor2.loads(directory.read_bytes())["data"]
    if any(item.get("dispName") in (b"DYRUN", b"DYRESUME")
           for item in directory_entries):
        raise RuntimeError("RAM launcher survived Reset RAM")
    home = output / "home.png"
    home_report = run(output / "home.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(state),
                      "--keys", "enter wait=300", "--max-cycles", "300000000",
                      "--screenshot", str(home))
    if ("resets: 1 " not in home_report or
            hashlib.sha256(home.read_bytes()).hexdigest() != HOME_SHA256):
        raise RuntimeError("one-run reset did not return to Home")
    summary = {"archived_modules": 28 if args.self_provision else 27,
               "checkpoint_provisioned_in_launcher": args.self_provision,
               "checkpoint_manifest_sha256": checkpoint_manifest.hex(),
               "package_manifest": str(index_file) if args.self_provision else None,
               "ram_launcher_bytes": launcher.stat().st_size,
               "interrupted_after_stage": args.pause_after,
               "damaged_resume_refused_without_flash_change":
                   args.pause_after >= 0,
               "one_run_installed_and_reset": True,
               "system_resets": 1,
               "checkpoint_tag_after_reset": f"0x{tag:08x}",
               "launcher_removed_from_ram": True,
               "record_fnv": final_info["record_fnv"],
               "scope": "disposable emulator fixture; no hardware installer or automatic boot relaunch",
               "installed_flash": str(flash), "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
