"""Guest-install the short GCFIXB continuation on disposable emulator flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_gc_boot_record import build as build_record
from package_gc_home_fix15_small import package
from probe_evop_runner import boot, launch
from validate_archive_wrap import KEYS as PYTHON_KEYS, run
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches


START = 0x00FBE8BC


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    baseline = ROOT / ".build/gc-fix14-q4ma8xm4/working.flash"
    expected_final = ROOT / ".build/gc-fix14-tcng4mv1/working.flash"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-home-fix15-small-test-",
                                    dir=ROOT / ".build"))
    manifest = package(ROOT / "deliver/GcHomeFix15Small")
    data, _, _ = build_record(output / "record", runner=True, restore_15=True)
    data = bytearray(data)
    data[20:28] = b"GCFIXB\0\0"
    if hashlib.sha256(data).hexdigest() != manifest["new_data_sha256"]:
        raise RuntimeError("candidate data mismatch")
    flash = output / "working.flash"
    shutil.copyfile(baseline, flash)
    image = bytearray(flash.read_bytes())
    if image[16 + START:16 + START + 4096] != b"\xff" * 4096:
        raise RuntimeError("baseline replacement target is not erased")
    # GB0 already returned NATIVE 42 on physical hardware and in the original
    # guest installation trial. This host-created prefix represents its exact
    # postflight bytes, without claiming another guest GB0 execution here.
    image[16 + START:16 + START + 1024] = data[:1024]
    flash.write_bytes(image)
    stages = manifest["stages"] + manifest["next_stages"]
    results = []
    for stage in stages:
        program = ROOT / stage["program"]
        if hashlib.sha256(program.read_bytes()).hexdigest() != stage["program_sha256"]:
            raise RuntimeError(f"{program.name}: packaged bytes differ")
        before = flash.read_bytes()
        sent = output / f"{program.stem}-sent.state"
        run(output / f"{program.stem}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "INSTALL", str(sent))
        if (flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
                before[16 + 0x680000:16 + 0x1000000]):
            raise RuntimeError(f"{program.name}: transfer changed Archive")
        screenshot = output / f"{program.stem}.png"
        report = run(output / f"{program.stem}.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(flash),
                     "--load-state", str(sent), "--keys", PYTHON_KEYS,
                     "--max-cycles", "650000000", "--screenshot",
                     str(screenshot))
        after = flash.read_bytes()
        if ("resets: 0 " not in report or
                not screenshot_matches(screenshot, INSTALL_SHA256) or
                after[16 + 0x380000:16 + 0x680000] !=
                before[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"{program.name}: guest execution failed")
        changed = [at for at in range(0x680000, 0x1000000)
                   if before[16 + at] != after[16 + at]]
        target = int(stage["target_vma"], 16) if "target_vma" in stage else None
        if target is not None and (not changed or any(
                not target <= at < target + stage["bytes"] for at in changed)):
            raise RuntimeError(f"{program.name}: wrote outside its target")
        results.append({"stage": program.name, "bytes_changed": len(changed),
                        "guest_resets": 0})
    final = flash.read_bytes()
    if (final[16 + 0x680000:16 + 0x1000000] !=
            expected_final.read_bytes()[16 + 0x680000:16 + 0x1000000]):
        raise RuntimeError("short-stage Archive differs from original GCFIXB install")
    cold = boot(output, "cold-home", cli, bundle, flash)
    launch(output, "evocolor", cli, bundle, flash, cold,
           "down down down down enter wait=300")
    result = {"stages": results, "same_archive_as_original_install": True,
              "cold_boot_and_evocolor": True, "evidence_dir": str(output),
              "scope": "guest emulator; first 1024-byte block was host seeded"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
