"""Exercise the GCFIXC callback from the saved guest-installed dual record."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a
from validate_guest_grouped_bundle import build_runner
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256, run


SOURCE = ROOT / ".build/guest-resident-upgrade-wotg2cuo/working.flash"
SOURCE_SHA = "6d5780ce07ea1574ef626f1a58f3a935995ea9fab55b81ffc1cf8b67c0c0b8b5"
DUAL = ROOT / ".build/v7-dual-runner-ogheyyrs"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    source = SOURCE.read_bytes()
    info = json.loads((DUAL / "capacity.json").read_text(encoding="utf-8"))
    hooks = [e for e in entries(source) if e.name == "GCFIXD" and e.status == 255]
    if (digest(source) != SOURCE_SHA or len(entries(source)) != 15 or
            len(hooks) != 1 or hooks[0].length != 12288 or
            digest(source[16 + hooks[0].data:16 + hooks[0].header]) !=
            info["hook_data_sha256"]):
        raise RuntimeError("saved dual guest fixture changed")
    output = Path(tempfile.mkdtemp(prefix="v7-dual-followup-", dir=ROOT / ".build"))
    package = output / "package"
    bundle = package / "bundle"
    runner = package / "native-grouped-runner"
    bundle.mkdir(parents=True)
    runner.mkdir()
    reference = ROOT / ".build/resident-v6-eager-candidate-retryall/candidate/bundle"
    manifest = json.loads((reference / "manifest.json").read_text(encoding="utf-8"))
    expected_prefix = fnv1a(source[16 + hooks[0].data:16 + hooks[0].data + 8192])
    if expected_prefix != int(info["prefix_fnv"], 16):
        raise RuntimeError("source hook prefix differs from rebuilt runner guard")
    manifest["old_prefix_fnv"] = f"0x{expected_prefix:08x}"
    manifest["old_name"] = "GCFIXD"
    old_prefix = "#define OLD_PREFIX_FNV 0xc02ccaebu"
    rebound_sizes = {}
    for module in manifest["modules"]:
        name = module["name"]
        source_file = reference / f"{name}.c"
        original_source = source_file.read_text(encoding="utf-8")
        if original_source.count(old_prefix) != 1:
            raise RuntimeError(f"{name} old prefix guard changed")
        rebound = original_source.replace(
            old_prefix, f"#define OLD_PREFIX_FNV 0x{expected_prefix:08x}u")
        native_source = output / f"{name}-dual-gated.c"
        native_source.write_text(rebound, encoding="utf-8")
        native, _ = compile_payload(native_source, output / f"{name}-native")
        if len(native) > 4000 or len(native) % 4:
            raise RuntimeError(f"rebound {name} exceeds decoder buffer")
        py_source = (b"# Emulator-only grouped stage.\r\nPAYLOAD = " +
                     bytes_literal(native).encode("ascii") + b"\r\n")
        program = output / f"{name}.py"
        program.write_bytes(py_source)
        module.update({"file": str(program), "program_sha256": digest(py_source),
                       "record_length": 25 + 4 + len(py_source) + 1,
                       "payload_bytes": len(native),
                       "payload_fnv": f"0x{fnv1a(native):08x}"})
        rebound_sizes[name] = len(native)
    (output / "rebuilt-runner").mkdir()
    new_runner = build_runner(output / "rebuilt-runner", manifest,
                              (reference / "GCFIXC.data.bin").read_bytes(),
                              (reference / "GCFIXC.header.bin").read_bytes(),
                              old_name="GCFIXD")
    if len(new_runner) > 3072 or len(new_runner) % 4:
        raise RuntimeError("rebound runner collides with dual decoder")
    patched = bytearray(source)
    start = 16 + hooks[0].data + 8192
    patched[start:start + 3072] = new_runner + b"\xff" * (3072 - len(new_runner))
    if (patched[SIGNED] != source[SIGNED] or
            patched[16 + hooks[0].data:16 + hooks[0].data + 8192] !=
            source[16 + hooks[0].data:16 + hooks[0].data + 8192]):
        raise RuntimeError("diagnostic runner patch changed signed images or hook prefix")
    patched_flash = output / "rebound-runner.flash"
    patched_flash.write_bytes(patched)
    (bundle / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for name in ("GCFIXC.data.bin", "GCFIXC.header.bin"):
        shutil.copyfile(reference / name, bundle / name)
    (runner / "payload.bin").write_bytes(new_runner)
    guest = subprocess.run(
        ("python", str(ROOT / "tools/validate_guest_resident_bundle.py"),
         str(patched_flash), str(bundle)), cwd=ROOT, capture_output=True, text=True,
        timeout=900)
    (output / "followup-guest.txt").write_text(guest.stdout + guest.stderr)
    if guest.returncode:
        raise RuntimeError("GCFIXC follow-up guest trial failed; see followup-guest.txt")
    result = json.loads(guest.stdout)
    final = (Path(result["output"]) / "working.flash").read_bytes()
    source_user = {(e.name, digest(source[16 + e.data:16 + e.header + 44]))
                   for e in entries(source) if e.status == 255 and e.name != "GCFIXD"}
    final_user = {(e.name, digest(final[16 + e.data:16 + e.header + 44]))
                  for e in entries(final) if e.status == 255 and
                  e.name not in ("GCFIXC", "EVSA", "EVSB", "EVSC", "EVSD", "EVCKPA")}
    if final[SIGNED] != source[SIGNED] or source_user != final_user:
        raise RuntimeError("GCFIXC activation changed signed bytes or prior user records")
    os_bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(os_bundle)
    refused = output / "damaged.flash"
    shutil.copyfile(patched_flash, refused)
    for module in manifest["modules"]:
        name = module["name"]
        program = Path(module["file"])
        if name == "EVSA":
            damaged = bytearray(program.read_bytes())
            at = damaged.index(b"PAYLOAD = b'\\x") + len(b"PAYLOAD = b'\\x")
            damaged[at] = ord("f") if damaged[at] != ord("f") else ord("e")
            program = output / "EVSA-damaged.py"
            program.write_bytes(damaged)
        run(output / f"damaged-send-{name}.txt", str(sender), str(os_bundle),
            str(refused), str(program), name,
            str(output / f"damaged-send-{name}.state"), "--archive")
    checkpoint = Path(result["output"]) / "EVCKPA.py"
    run(output / "damaged-send-EVCKPA.txt", str(sender), str(os_bundle),
        str(refused), str(checkpoint), "EVCKPA",
        str(output / "damaged-send-EVCKPA.state"), "--archive")
    damaged_before = refused.read_bytes()
    damaged_free = entries(damaged_before)[-1].data - 44
    damaged_active = {(e.name, digest(damaged_before[16 + e.data:16 + e.header + 44]))
                      for e in entries(damaged_before) if e.status == 255}
    damaged_state = output / "damaged-cold.state"
    damaged_screen = output / "damaged-cold.png"
    damaged_report = run(output / "damaged-cold.txt", str(cli), "run",
                         str(os_bundle), "--flash-file", str(refused),
                         "--keys", "wait=300", "--max-cycles", "3000000000",
                         "--save-state", str(damaged_state),
                         "--screenshot", str(damaged_screen))
    damaged_after = refused.read_bytes()
    damaged_marker = int.from_bytes(read_ram(cli, os_bundle, refused, damaged_state,
                                             {"marker": (0x2014065c, 4)})["marker"],
                                   "little")
    if (damaged_marker != 103 or "resets: 0 " not in damaged_report or
            digest(damaged_screen.read_bytes()) != HOME_SHA256 or
            any(e.name == "GCFIXC" and e.status == 255 for e in entries(damaged_after)) or
            damaged_after[SIGNED] != damaged_before[SIGNED] or
            {(e.name, digest(damaged_after[16 + e.data:16 + e.header + 44]))
             for e in entries(damaged_after) if e.status == 255} != damaged_active or
            damaged_before[16 + damaged_free - 6144:16 + damaged_free + 44] !=
            b"\xff" * 6188 or
            damaged_after[16 + damaged_free - 6144:16 + damaged_free + 44] !=
            b"\xff" * 6188):
        raise RuntimeError(f"damaged EVSA did not safely refuse: marker={damaged_marker:#x}")
    summary = {"source_sha256": SOURCE_SHA,
               "dual_source_prefix_fnv": f"0x{expected_prefix:08x}",
               "guest_transferred": result["guest_transferred"],
               "active_GCFIXC": result["active_GCFIXC"],
               "old_GCFIXD_retired": result["retired_old_records"] == 1,
               "home_and_checkpoint_passed": result["home_ok"],
               "damaged_EVSA_marker": f"0x{damaged_marker:02x}",
               "damaged_EVSA_no_staging_write": True,
               "signed_and_prior_user_archive_preserved": True,
               "GD00_control": str(DUAL / "summary.json"),
               "rebound_native_bytes": rebound_sizes,
               "rebound_runner_bytes": len(new_runner),
               "host_only_step": "runner patch in disposable installed hook fixture",
               "scope": "separate disposable guest follow-up control; no transferable update or physical package",
               "evidence_dir": str(output), "guest_evidence_dir": result["output"]}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
