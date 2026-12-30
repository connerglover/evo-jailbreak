"""Guest-transfer v7 wrappers and Reset RAM after every transfer boundary.

The checkpoint is sent first and guarded EVSA last. This uses disposable
emulator flash only and never connects to calculator hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_resident_v7 import V6_C_SHA256, digest, verify as verify_build
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from probe_launcher_capacity import read_ram
from validate_archive_chain import host_chain
from validate_archive_wrap import HOME_SHA256, run
from validate_resident_gated_order import record_bytes, reset_ram


ORDER = ("EVCKPA", "EVSB", "EVSC", "EVSD", "EVSA")
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)


def named(image: bytes, name: str):
    return [item for item in entries(image) if item.name == name]


def check_apps(output: Path, label: str, flash: Path, home: Path,
               bundle: Path, cli: Path) -> None:
    before = flash.read_bytes()
    screen = output / f"apps-{label}.png"
    report = run(output / f"apps-{label}.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(home),
                 "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                 "--screenshot", str(screen))
    # The loaded Home state already contains the one requested OS RAM reset.
    if ("resets: 1 " not in report or
            digest(screen.read_bytes()) != FIXED_APPS_LIST_SHA256 or
            flash.read_bytes()[PERSISTENT] != before[PERSISTENT]):
        raise RuntimeError(f"Apps list changed after {label}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path,
                        default=ROOT / ".build/resident-v7-source-a")
    parser.add_argument("--installed-d", type=Path, required=True)
    parser.add_argument("--reference-c", type=Path,
                        default=ROOT / ".build/guest-resident-bundle-lkv9gkad/working.flash")
    args = parser.parse_args()
    build_dir = args.build_dir.resolve()
    index = json.loads((build_dir / "v7-index.json").read_text(encoding="utf-8"))
    verify_build(build_dir)
    source = args.installed_d.read_bytes()
    reference = args.reference_c.read_bytes()
    if digest(reference) != V6_C_SHA256:
        raise RuntimeError("v6 canonical GCFIXC reference changed")
    old = [item for item in named(source, "GCFIXD") if item.status == 255]
    wanted = [item for item in named(reference, "GCFIXC") if item.status == 255]
    if (len(old) != 1 or old[0].length != 12288 or len(wanted) != 1 or
            digest(source[16 + old[0].data:16 + old[0].header]) !=
            index["target_data_sha256"] or
            source[SIGNED] != reference[SIGNED]):
        raise RuntimeError("v7 D install or canonical C fixture differs")
    canonical = record_bytes(reference, wanted[0])
    wrappers = json.loads((build_dir / "wrappers/manifest.json").read_text(
        encoding="utf-8"))
    if tuple(wrappers["transfer_order"]) != ORDER:
        raise RuntimeError("v7 wrapper order changed")
    listed = {item["name"]: item for item in wrappers["records"]}
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-v7-wrappers-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(source)
    observations = []
    pre_final = None
    for name in ORDER:
        wrapper = Path(listed[name]["wrapper"])
        if digest(wrapper.read_bytes()) != listed[name]["wrapper_sha256"]:
            raise RuntimeError(f"{name} v7 wrapper differs")
        before = flash.read_bytes()
        free = host_chain(before)[2]
        if before[16 + free - 6144:16 + free + 44] != bytes([255]) * 6188:
            raise RuntimeError(f"staging span occupied before {name}")
        sent = output / f"send-{name}.state"
        run(output / f"send-{name}.txt", str(sender), str(bundle),
            str(flash), str(wrapper), name, str(sent), "--native-file")
        transferred = flash.read_bytes()
        saved = [item for item in named(transferred, name)
                 if item.status == 255 and item.type_id == 17]
        if (len(saved) != 1 or transferred[SIGNED] != source[SIGNED] or
                transferred[16 + host_chain(transferred)[2] - 6144:
                            16 + host_chain(transferred)[2] + 44] !=
                bytes([255]) * 6188):
            raise RuntimeError(f"{name} transfer damaged guarded layout")
        after, home = reset_ram(output, name, flash, sent, bundle, cli)
        check_apps(output, name, flash, home, bundle, cli)
        ram = read_ram(cli, bundle, flash, home,
                       {"marker": (0x2014065c, 4),
                        "checkpoint": (0x20140658, 4)})
        marker = int.from_bytes(ram["marker"], "little")
        checkpoint = int.from_bytes(ram["checkpoint"], "little")
        if checkpoint != 0x02002e0f:
            raise RuntimeError(f"checkpoint selection changed after {name}")
        if name != "EVSA":
            if (marker != 0x5f or after[PERSISTENT] != transferred[PERSISTENT] or
                    named(after, "GCFIXC")):
                raise RuntimeError(f"early v7 callback wrote flash after {name}")
            if name == "EVSD":
                pre_final = bytes(after)
        else:
            active = [item for item in named(after, "GCFIXC") if item.status == 255]
            retired = named(after, "GCFIXD")
            if (marker != 0x55 or len(active) != 1 or
                    record_bytes(after, active[0]) != canonical or
                    len(retired) != 1 or retired[0].status != 0 or
                    after[SIGNED] != source[SIGNED]):
                raise RuntimeError("final v7 callback did not activate canonical GCFIXC")
        observations.append({"after_transfer": name, "reset_ram": True,
                             "apps_list": True, "checkpoint_tag":
                             f"0x{checkpoint:08x}", "callback_marker":
                             f"0x{marker:02x}", "GCFIXC_active": name == "EVSA"})
        print(f"{name}: Reset RAM and Apps list passed", flush=True)
    if pre_final is None:
        raise RuntimeError("pre-EVSA fixture missing")
    (output / "pre-final.flash").write_bytes(pre_final)
    final = flash.read_bytes()
    results = {"transfer_order": list(ORDER), "observations": observations,
               "GCFIXC_record_matches_v6_canonical": True,
               "signed_images_unchanged": True,
               "source_d_sha256": digest(source),
               "final_c_sha256": digest(final),
               "scope": "guest USB transfer in disposable emulator only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(results, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
