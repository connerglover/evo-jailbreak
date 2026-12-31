"""Guest-install the source-rebound E successor in a disposable guest image."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_segmented_app_installer import fnv1a, make_stage
from probe_apps_menu_regression import FIXED_APPS_LIST_SHA256, KEYS as APPS_KEYS
from validate_archive_wrap import HOME_SHA256, KEYS as PYTHON_KEYS, run
from validate_v7_physical_dual_rebound import E_DATA, E_HEADER, digest
from validate_v7_physical_order_dual_migration import (SOURCE, SIGNED,
                                                       preserved_user_records)


def build_stages(build_dir: Path, source: bytes, stage_folder: str) -> dict:
    data = (build_dir / "candidate/GCFIXE.data.bin").read_bytes()
    header = (build_dir / "candidate/GCFIXE.header.bin").read_bytes()
    old = next(e for e in entries(source)
               if e.name == "GCFIXD" and e.status == 255 and e.length == 12288)
    old_bytes = source[16 + old.data:16 + old.header + 44]
    old_guard = (old.data, len(old_bytes), fnv1a(old_bytes))
    headers = tuple((e.header, fnv1a(source[16 + e.header:16 + e.header + 44]))
                    for e in entries(source)
                    if e.name in ("APPIMG", "EVCAPP", "ICOAPP") and e.status == 255)
    if (len(headers) != 3 or len(entries(source)) != 15 or
            source[16 + E_DATA:16 + E_HEADER + 44] != b"\xff" * 12332):
        raise RuntimeError("guest bootstrap source layout changed")
    stages_dir = build_dir / stage_folder
    if stages_dir.exists():
        raise RuntimeError("stage output already exists; inspect it before rebuilding")
    stages_dir.mkdir()
    stages = []
    for offset in range(0, 12288, 256):
        part = data[offset:offset + 256]
        if part == b"\xff" * 256:
            continue
        preflight = ((E_DATA + 256, 12332 - 256,
                      fnv1a(b"\xff" * (12332 - 256))) if offset == 0 else
                     (E_DATA, offset, fnv1a(data[:offset])))
        stages.append(make_stage(stages_dir, offset // 256, "data",
                                 E_DATA + offset, part, preflight=preflight,
                                 required_headers=headers,
                                 required_spans=(old_guard,)))
    stages.append(make_stage(stages_dir, 48, "header-tail", E_HEADER + 4,
                             header[4:], preflight=(E_DATA, 12288, fnv1a(data)),
                             required_headers=headers,
                             required_spans=(old_guard,)))
    stages.append(make_stage(stages_dir, 49, "header-magic", E_HEADER,
                             header[:4],
                             preflight=(E_DATA, 12332,
                                        fnv1a(data + b"\xff" * 4 + header[4:])),
                             required_headers=headers,
                             required_spans=(old_guard,)))
    manifest = {"source_sha256": digest(source), "target_data_sha256": digest(data),
                "target_header_sha256": digest(header), "old_d_fnv": f"0x{old_guard[2]:08x}",
                "stages": stages, "old_d_kept_active": True}
    (stages_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_dir", type=Path)
    parser.add_argument("--source-flash", type=Path,
                        help="guest-completed original D image for chained migration")
    args = parser.parse_args()
    build_dir = args.build_dir.resolve()
    source_path = (args.source_flash.resolve() if args.source_flash else
                   build_dir / "old-completed.flash")
    source = source_path.read_bytes()
    expected = (build_dir / "old-completed.flash").read_bytes()
    if (source[16 + 0x380000:16 + 0x1000000] !=
            expected[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("chained D completion differs from rebound build's persistent source")
    stage_folder = "guest-stages-gd17-chain" if args.source_flash else "guest-stages"
    manifest = build_stages(build_dir, source, stage_folder)
    if args.source_flash:
        prior = json.loads((build_dir / "guest-stages/manifest.json").read_text())
        identity = lambda item: [(stage["index"], stage["program_sha256"])
                                 for stage in item["stages"]]
        if identity(manifest) != identity(prior):
            raise RuntimeError("chained E stage programs differ from the source-bound package")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-physical-E-guest-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(source)
    for stage in manifest["stages"]:
        index = stage["index"]
        program = Path(stage["program"])
        if digest(program.read_bytes()) != stage["program_sha256"]:
            raise RuntimeError(f"stage {index} program changed")
        before = flash.read_bytes()
        sent = output / f"stage-{index:02d}-sent.state"
        run(output / f"stage-{index:02d}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "INSTALL", str(sent))
        if flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != \
                before[16 + 0x680000:16 + 0x1000000]:
            raise RuntimeError(f"stage {index} transfer changed Archive")
        screen = output / f"stage-{index:02d}.png"
        report = run(output / f"stage-{index:02d}.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", PYTHON_KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        after = flash.read_bytes()
        target, size = int(stage["target_vma"], 16), stage["bytes"]
        lo, hi = 16 + target, 16 + target + size
        if ("resets: 0 " not in report or before[SIGNED] != after[SIGNED] or
                before[16 + 0x680000:lo] != after[16 + 0x680000:lo] or
                before[hi:16 + 0x1000000] != after[hi:16 + 0x1000000] or
                before[lo:hi] == after[lo:hi] or
                ("content_sha256" in stage and
                 digest(after[lo:hi]) != stage["content_sha256"])):
            raise RuntimeError(f"stage {index} failed or escaped its target")
    final = flash.read_bytes()
    hooks = [e for e in entries(final) if e.name == "GCFIXE" and e.status == 255]
    old = [e for e in entries(final) if e.name == "GCFIXD" and e.status == 255]
    if (len(entries(final)) != 16 or len(hooks) != 1 or len(old) != 1 or
            hooks[0].data != E_DATA or hooks[0].header != E_HEADER or
            final[16 + E_DATA:16 + E_HEADER] !=
            (build_dir / "candidate/GCFIXE.data.bin").read_bytes() or
            preserved_user_records(final) != preserved_user_records(SOURCE.read_bytes()) or
            final[SIGNED] != source[SIGNED]):
        raise RuntimeError("guest-installed successor differs or changed protected bytes")
    state = output / "home.state"
    screen = output / "home.png"
    report = run(output / "home.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--keys", "wait=300",
                 "--max-cycles", "700000000", "--save-state", str(state),
                 "--screenshot", str(screen))
    if "resets: 0 " not in report or digest(screen.read_bytes()) != HOME_SHA256:
        raise RuntimeError("guest-installed E did not cold boot to Home")
    apps = output / "apps.png"
    report = run(output / "apps.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", APPS_KEYS, "--max-cycles", "2200000000",
                 "--screenshot", str(apps))
    if "resets: 0 " not in report or digest(apps.read_bytes()) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError("guest-installed E Apps list failed")
    result = {"output": str(output), "guest_stages": len(manifest["stages"]),
              "GCFIXD_and_GCFIXE_active": True,
              "guest_record_matches_source_build": True,
              "Home_and_Apps_list": True, "user_and_signed_preserved": True,
              "scope": "disposable guest; host-driven staged install, no physical writer"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
