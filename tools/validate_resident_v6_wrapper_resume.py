"""Check v6 wrapper transfer pauses on disposable emulator flash.

This covers interruptions *between completed Archive transfers*. It does not
model a torn USB transfer, calculator RAM pressure, or physical recovery.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from run_resident_bundle_usb import ORDER, check_package, wrapper_file
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run


SOURCE = ROOT / ".build/guest-resident-upgrade-jj4_3oou/working.flash"
CANONICAL = ROOT / ".build/guest-resident-bundle-lkv9gkad/working.flash"
PACKAGE = ROOT / ".build/resident-bundle-usb-v6"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
ARCHIVE_AND_SIGNED = slice(16 + 0x380000, 16 + 0x1000000)
ARCHIVE_FLOOR = 0x680000


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def assert_prefix(flash: bytes, manifest: dict, prefix: int,
                  original: bytes) -> int:
    records = manifest["records"]
    found = entries(flash)
    if flash[SIGNED] != original[SIGNED]:
        raise RuntimeError("signed images changed during wrapper transfer")
    if [e.name for e in found if e.name in ORDER] != ORDER[:prefix]:
        raise RuntimeError(f"prefix {prefix}: archived wrapper order changed")
    for item in records[:prefix]:
        matches = [e for e in found if e.name == item["name"] and e.status == 255
                   and e.type_id == 17 and e.length == item["archive_length"]]
        if len(matches) != 1:
            raise RuntimeError(f"prefix {prefix}: {item['name']} missing or duplicate")
        record = matches[0]
        data = flash[16 + record.data:16 + record.data + record.length]
        header = flash[16 + record.header:16 + record.header + 44]
        if (digest(data) != item["archive_data_sha256"] or
                digest(header) != item["archive_header_sha256"]):
            raise RuntimeError(f"prefix {prefix}: {item['name']} bytes differ")
    free = host_chain(flash)[2]
    remaining = sum(((item["archive_length"] + 3) & ~3) + 44
                    for item in records[prefix:])
    # Reserve the GCFIXC record that the resident runner writes after EVCKPA.
    target = free - remaining - 6144 - 44
    if target < ARCHIVE_FLOOR or flash[16 + target:16 + free] != b"\xff" * (free - target):
        raise RuntimeError(f"prefix {prefix}: follow-up Archive span is not erased")
    return free - ARCHIVE_FLOOR


def send(output: Path, flash: Path, item: dict, package: Path, sender: Path,
         bundle: Path, label: str) -> None:
    wrapper = wrapper_file(package, item["wrapper"])
    run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
        str(wrapper), item["name"], str(output / f"{label}-sent.state"),
        "--native-file")


def cold_boot(output: Path, flash: Path, cli: Path, bundle: Path,
              label: str) -> None:
    screen = output / f"{label}-home.png"
    report = run(output / f"{label}-home.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "3000000000", "--screenshot", str(screen))
    if "resets: 0 " not in report or digest(screen.read_bytes()) != HOME_SHA256:
        raise RuntimeError(f"{label}: cold Home reset or differed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--canonical", type=Path, default=CANONICAL)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    args = parser.parse_args()
    package = args.package.resolve()
    manifest, _ = check_package(package)
    original = args.source.read_bytes()
    canonical = args.canonical.read_bytes()
    if (manifest["transfer_order"] != ORDER or
            digest(canonical) != manifest["guest_fixture_sha256"] or
            len([e for e in entries(original) if e.name == "GCFIXD" and
                 e.status == 255 and e.length == 12288]) != 1 or
            any(e.name in ORDER for e in entries(original))):
        raise RuntimeError("v6 source, canonical fixture, or wrapper order changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-v6-wrapper-resume-",
                                   dir=ROOT / ".build"))
    staging = output / "staging.flash"
    shutil.copyfile(args.source, staging)
    prefixes = {}
    for prefix, item in enumerate(manifest["records"][:-1], 1):
        send(output, staging, item, package, sender, bundle, f"staging-{prefix}")
        image = staging.read_bytes()
        headroom = assert_prefix(image, manifest, prefix, original)
        paused = output / f"prefix-{prefix}.flash"
        paused.write_bytes(image)
        # Cold boot before the final checkpoint must leave all staged records
        # alone, and the remaining exact wrappers must still complete.
        cold_boot(output, paused, cli, bundle, f"prefix-{prefix}")
        booted = paused.read_bytes()
        if booted[ARCHIVE_AND_SIGNED] != image[ARCHIVE_AND_SIGNED]:
            raise RuntimeError(f"prefix {prefix}: boot changed Archive")
        reset_evidence = None
        if prefix == 4:
            # Check the largest completed-transfer prefix across OS Reset RAM
            # before sending the final checkpoint wrapper.
            reset = subprocess.run(
                [sys.executable, str(ROOT / "tools/validate_gc_sdk_reset.py"),
                 str(paused)], cwd=ROOT, capture_output=True, text=True,
                timeout=240)
            (output / "prefix-4-reset.txt").write_text(
                reset.stdout + reset.stderr, encoding="utf-8")
            if reset.returncode:
                raise RuntimeError("prefix 4: OS Reset RAM control failed")
            reset_result = json.loads(reset.stdout)
            if not (reset_result["os_reset_ram"] and
                    reset_result["archive_and_signed_images_unchanged"]):
                raise RuntimeError("prefix 4: OS Reset RAM changed Archive")
            reset_flash = Path(reset_result["evidence_dir"]) / "working.flash"
            if reset_flash.read_bytes()[ARCHIVE_AND_SIGNED] != booted[ARCHIVE_AND_SIGNED]:
                raise RuntimeError("prefix 4: reset image differs from paused image")
            shutil.copyfile(reset_flash, paused)
            reset_evidence = reset_result["evidence_dir"]
        for index, remaining in enumerate(manifest["records"][prefix:], prefix + 1):
            send(output, paused, remaining, package, sender, bundle,
                 f"resume-{prefix}-{index}")
            assert_prefix(paused.read_bytes(), manifest, index, original)
        cold_boot(output, paused, cli, bundle, f"complete-{prefix}")
        completed = paused.read_bytes()
        if completed[ARCHIVE_AND_SIGNED] != canonical[ARCHIVE_AND_SIGNED]:
            raise RuntimeError(f"prefix {prefix}: resumed flash differs")
        prefixes[str(prefix)] = {"stopped_after": item["name"],
                                 "archive_headroom_above_floor": headroom,
                                 "cold_home": True,
                                 "os_reset_ram_before_checkpoint": prefix == 4,
                                 "reset_evidence_dir": reset_evidence,
                                 "resumed_archive_and_signed_identical": True}
        print(f"prefix {prefix}: boot and resume passed", flush=True)
    result = {"prefixes": prefixes, "output": str(output),
              "scope": "disposable emulator; between complete transfers only"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
