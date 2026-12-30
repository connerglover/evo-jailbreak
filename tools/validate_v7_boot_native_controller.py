"""Prove the v7 first-Home native controller executes after Reset RAM.

This checks the equivalent native installer controller, not Python DYRUN.
It uses disposable emulator flash and never opens a physical USB port.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_resident_v7 import digest, verify as verify_build
from probe_launcher_capacity import read_ram
from validate_archive_wrap import run
from validate_resident_gated_order import reset_ram
from validate_resident_v7_wrappers import PERSISTENT, SIGNED
import validate_v7_gc_reset_autoresume as earlier


SOURCE = ROOT / ".build/resident-gc-final-gc-s2nba_kl/working.flash"
SOURCE_SHA256 = "25d929d90783d479a7beab05729483ea8d15ae1456284e4cbe533781c147bea6"
BUILD = ROOT / ".build/resident-v7-source-a"


def active(image: bytes, name: str):
    return [item for item in entries(image) if item.name == name and item.status == 255]


def main() -> None:
    verify_build(BUILD)
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256 or len(active(source, "GCFIXD")) != 1 or active(source, "EVSA"):
        raise RuntimeError("pinned post-GC pre-EVSA fixture differs")
    manifest = json.loads((BUILD / "wrappers/manifest.json").read_text(encoding="utf-8"))
    row = next(item for item in manifest["records"] if item["name"] == "EVSA")
    wrapper = Path(row["wrapper"])
    if digest(wrapper.read_bytes()) != row["wrapper_sha256"]:
        raise RuntimeError("source-generated EVSA wrapper differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-boot-native-controller-", dir=ROOT / ".build"))
    transferred_flash = output / "transfer.flash"
    transferred_flash.write_bytes(source)
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(transferred_flash),
        str(wrapper), "EVSA", str(sent), "--native-file")
    transferred = transferred_flash.read_bytes()
    evsa = active(transferred, "EVSA")
    if (len(evsa) != 1 or active(transferred, "GCFIXC") or
            transferred[SIGNED] != source[SIGNED] or
            earlier.preserved(transferred, {"EVSA"}) != earlier.preserved(source, set())):
        raise RuntimeError("EVSA transfer changed signed or prior Archive data")
    # Positive: a plain OS Reset RAM reaches Home without opening Python.
    positive_flash = output / "positive.flash"
    positive_flash.write_bytes(transferred)
    positive, positive_home = reset_ram(output, "positive", positive_flash, sent, bundle, cli)
    positive_ram = read_ram(cli, bundle, positive_flash, positive_home,
                            {"marker": (0x2014065c, 4)})
    marker = int.from_bytes(positive_ram["marker"], "little")
    installed = active(positive, "GCFIXC")
    if (marker != 0x55 or len(installed) != 1 or
            active(positive, "GCFIXD") or positive[SIGNED] != transferred[SIGNED]):
        raise RuntimeError("first-Home native controller did not execute GCFIXC install")
    prior = earlier.preserved(transferred, {"GCFIXD"})
    if earlier.preserved(positive, {"GCFIXC"}) != prior:
        raise RuntimeError("native controller changed another active Archive record")
    # Negative: corrupt one archived EVSA data byte before the same Reset RAM.
    damaged = bytearray(transferred)
    offset = next(i for i in range(96, evsa[0].length)
                  if damaged[16 + evsa[0].data + i] not in (0, 255))
    at = 16 + evsa[0].data + offset
    damaged[at] ^= 1
    negative_flash = output / "negative.flash"
    negative_flash.write_bytes(damaged)
    negative_start = output / "negative-start.state"
    run(output / "negative-start.txt", str(cli), "run", str(bundle),
        "--flash-file", str(negative_flash), "--keys", "wait=300",
        "--max-cycles", "400000000", "--save-state", str(negative_start))
    if negative_flash.read_bytes()[PERSISTENT] != bytes(damaged)[PERSISTENT]:
        raise RuntimeError("damaged EVSA cold boot changed persistent flash")
    negative, negative_home = reset_ram(output, "negative", negative_flash,
                                        negative_start, bundle, cli)
    negative_ram = read_ram(cli, bundle, negative_flash, negative_home,
                            {"marker": (0x2014065c, 4)})
    negative_marker = int.from_bytes(negative_ram["marker"], "little")
    if (negative_marker == 0x55 or active(negative, "GCFIXC") or
            negative[PERSISTENT] != bytes(damaged)[PERSISTENT] or
            negative[SIGNED] != transferred[SIGNED]):
        raise RuntimeError("damaged EVSA did not stop boot callback before flash write")
    result = {"source_sha256": SOURCE_SHA256,
              "EVSA_wrapper_sha256": row["wrapper_sha256"],
              "positive_callback_marker": f"0x{marker:02x}",
              "positive_GCFIXC_installed_without_Python_launch": True,
              "negative_damaged_EVSA_marker": f"0x{negative_marker:02x}",
              "negative_no_flash_write": True,
              "signed_and_other_active_archive_preserved": True,
              "Python_DYRUN_invoked": False,
              "scope": "disposable emulator native controller, not hardware or Python auto-launch",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
