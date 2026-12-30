"""Build an eager-icon resident SDK upgrade from pinned local flash inputs.

This produces guarded emulator stages, not a calculator installation package.
The original source and donor flashes stay untouched.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import compile_payload
from build_resident_distinct_upgrade import build as build_distinct
from build_resident_upgrade import build as build_base
from build_segmented_app_installer import fnv1a
from validate_archive_wrap import run


SOURCE_SHA256 = "1e176a068dbcacd6e1b1117587823f5301b70b671ae38123df328cdac7c6c7eb"
DONOR_SHA256 = "27e621f9c9bc13bf1b1ad10242deb49a15fa0a9a0cb182973bbfed93f3df7a73"
PROVIDER_OFFSET = 1360
DEFINES = ("EVO_GC_RUNNER=1", "EVO_HOVER_CORNER=0x182d",
           "EVO_HOVER_SELECTED=0x07ff", "EVO_HOVER_IDLE=0x035a",
           "EVO_HOVER_PALETTE_OFFSET=12")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def repairable_data_stages(stage_dir: Path, candidate: dict) -> None:
    """Permit flash writes to finish words containing only intended zero bits."""
    old_check = (
        "    ldr r3,=0xffffffff\n"
        "check_next:\n"
        "    ldr r12,[r0],#4\n"
        "    cmp r12,r3\n"
        "    bne partial_occupied\n"
        "    subs r2,#4\n"
        "    bne check_next\n"
    )
    new_check = (
        "check_next:\n"
        "    ldr r12,[r0],#4\n"
        "    ldr r3,[r1],#4\n"
        "    ands r12,r3\n"
        "    cmp r12,r3\n"
        "    bne partial_occupied\n"
        "    subs r2,#4\n"
        "    bne check_next\n"
    )
    for stage in candidate["stages"]:
        if stage["label"] not in ("data", "header-tail"):
            continue
        program = Path(stage["program"])
        source = program.with_suffix(".S")
        assembly = source.read_text(encoding="utf-8")
        if assembly.count(old_check) != 1:
            raise RuntimeError(f"v6 stage {stage['index']} write guard changed")
        source.write_text(assembly.replace(old_check, new_check), encoding="utf-8")
        run(stage_dir / f"stage-{stage['index']:02d}-resumable-build.txt",
            "python", str(ROOT / "tools/build.py"), str(source),
            "--output", str(program))
        stage["program_sha256"] = digest(program.read_bytes())


def repairable_retirement(stage_dir: Path, candidate: dict) -> None:
    """Normalize a partially cleared old status while checking its record."""
    stage = next(item for item in candidate["stages"] if item["index"] == 50)
    program = Path(stage["program"])
    source = program.with_suffix(".S")
    assembly = source.read_text(encoding="utf-8")
    old_status = int(stage["target_vma"], 16)
    status_check = "    cbz r2,done_ok\n    cmp r2,#255\n    bne wrong_layout\n"
    if assembly.count(status_check) != 1:
        raise RuntimeError("v6 retirement status guard changed")
    assembly = assembly.replace(status_check, "    cbz r2,done_ok\n")
    old_fingerprint = (
        "fingerprint:\n"
        "    ldr r2,=0x811c9dc5\n"
        "    ldr r3,=0x01000193\n"
        "fingerprint_next:\n"
        "    ldrb r12,[r0],#1\n"
        "    eor r2,r2,r12\n"
    )
    new_fingerprint = (
        "fingerprint:\n"
        "    ldr r2,=0x811c9dc5\n"
        "    ldr r3,=0x01000193\n"
        f"    ldr r4,=0x{old_status + 1:08x}\n"
        "fingerprint_next:\n"
        "    ldrb r12,[r0],#1\n"
        "    cmp r0,r4\n"
        "    bne fingerprint_raw\n"
        "    movs r12,#255\n"
        "fingerprint_raw:\n"
        "    eor r2,r2,r12\n"
    )
    if assembly.count(old_fingerprint) != 1:
        raise RuntimeError("v6 retirement fingerprint changed")
    source.write_text(assembly.replace(old_fingerprint, new_fingerprint),
                      encoding="utf-8")
    run(stage_dir / "stage-50-resumable-build.txt", "python",
        str(ROOT / "tools/build.py"), str(source), "--output", str(program))
    stage["program_sha256"] = digest(program.read_bytes())


def repairable_magic_stage(stage_dir: Path, candidate: dict) -> None:
    """Make v6's final magic word resumable after an exact byte prefix.

    The generic stage hashes an erased magic word and rejects any interrupted
    write. This v6-only variant hashes the data and header tail separately,
    then accepts only the three exact magic prefixes or a wholly erased word.
    """
    stage = next(item for item in candidate["stages"] if item["index"] == 49)
    source = stage_dir / "stage-49-header-magic.S"
    program = stage_dir / "stage-49-header-magic.py"
    assembly = source.read_text(encoding="utf-8")
    data = (stage_dir / "GCFIXD.data.bin").read_bytes()
    header = (stage_dir / "GCFIXD.header.bin").read_bytes()
    start, address = candidate["target_data_vma"], candidate["target_header_vma"]
    expected = (
        f"    ldr r0,=0x{start:08x}\n"
        "    ldr r1,=12332\n"
        "    ldr r2,=0x811c9dc5\n"
        "    ldr r3,=0x01000193\n"
        "fingerprint_next:\n"
        "    ldrb r12,[r0],#1\n"
        "    eor r2,r2,r12\n"
        "    muls r2,r3\n"
        "    subs r1,#1\n"
        "    bne fingerprint_next\n"
        f"    ldr r1,=0x{fnv1a(data + b'\xff' * 4 + header[4:]):08x}\n"
        "    cmp r2,r1\n"
        "    bne wrong_layout\n"
    )
    checks = ""
    for index, (where, contents) in enumerate(((start, data), (address + 4, header[4:]))):
        checks += (
            f"    ldr r0,=0x{where:08x}\n"
            f"    ldr r1,={len(contents)}\n"
            "    ldr r2,=0x811c9dc5\n"
            "    ldr r3,=0x01000193\n"
            f"magic_fingerprint_{index}:\n"
            "    ldrb r12,[r0],#1\n"
            "    eor r2,r2,r12\n"
            "    muls r2,r3\n"
            "    subs r1,#1\n"
            f"    bne magic_fingerprint_{index}\n"
            f"    ldr r1,=0x{fnv1a(contents):08x}\n"
            "    cmp r2,r1\n"
            "    bne wrong_layout\n"
        )
    if assembly.count(expected) != 1:
        raise RuntimeError("v6 magic stage preflight template changed")
    assembly = assembly.replace(expected, checks)
    old_check = (
        "    ldr r3,=0xffffffff\n"
        "check_next:\n"
        "    ldr r12,[r0],#4\n"
        "    cmp r12,r3\n"
        "    bne partial_occupied\n"
        "    subs r2,#4\n"
        "    bne check_next\n"
    )
    prefixes = [int.from_bytes(header[:count] + b"\xff" * (4 - count), "little")
                for count in range(4)]
    new_check = "    ldr r12,[r0]\n" + "".join(
        f"    ldr r3,=0x{value:08x}\n"
        "    cmp r12,r3\n"
        "    beq magic_prefix_ok\n"
        for value in prefixes
    ) + "    b partial_occupied\nmagic_prefix_ok:\n"
    if assembly.count(old_check) != 1:
        raise RuntimeError("v6 magic stage write guard template changed")
    assembly = assembly.replace(old_check, new_check)
    source.write_text(assembly, encoding="utf-8")
    run(stage_dir / "stage-49-resumable-build.txt", "python",
        str(ROOT / "tools/build.py"), str(source), "--output", str(program))
    stage["program_sha256"] = digest(program.read_bytes())
    (stage_dir / "manifest.json").write_text(
        json.dumps(candidate, indent=2) + "\n", encoding="utf-8")


def build(source_path: Path, donor_path: Path, output: Path) -> dict:
    if output.exists():
        raise RuntimeError(f"output already exists: {output}")
    source, donor = source_path.read_bytes(), donor_path.read_bytes()
    if digest(source) != SOURCE_SHA256 or digest(donor) != DONOR_SHA256:
        raise RuntimeError("input flash differs from the measured source or donor")
    output.mkdir(parents=True)
    provider = ROOT / "payload/archive_gc_icon_provider.S"
    legacy, _ = compile_payload(provider, output / "legacy-provider",
                                DEFINES + ("EVO_HOVER_THROTTLED=1",))
    eager, _ = compile_payload(provider, output / "eager-provider", DEFINES)
    hooks = [entry for entry in entries(donor)
             if entry.name == "GCFIXB" and entry.status == 255 and
             entry.length == 12288]
    if len(hooks) != 1 or len(legacy) != len(eager) or len(eager) > 224:
        raise RuntimeError("donor resident provider layout changed")
    at = 16 + hooks[0].data + PROVIDER_OFFSET
    if donor[at:at + len(legacy)] != legacy:
        raise RuntimeError("donor's icon provider differs from legacy source")
    revised = bytearray(donor)
    revised[at:at + len(eager)] = eager
    if (revised[:at] != donor[:at] or
            revised[at + len(eager):] != donor[at + len(legacy):] or
            revised[16 + 0x380000:16 + 0x680000] !=
            donor[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("donor patch touched more than the icon provider")
    patched = output / "eager-donor.flash"
    patched.write_bytes(revised)
    base_dir = output / "base"
    build_base(source_path, patched, base_dir, legacy_runner=True)
    stage_dir = output / "candidate"
    candidate = build_distinct(source_path, base_dir, stage_dir,
                               relocate_evop=True)
    repairable_data_stages(stage_dir, candidate)
    repairable_retirement(stage_dir, candidate)
    repairable_magic_stage(stage_dir, candidate)
    target = (stage_dir / "GCFIXD.data.bin").read_bytes()
    if (candidate["source_flash_sha256"] != SOURCE_SHA256 or
            candidate["target_name"] != "GCFIXD" or
            target[PROVIDER_OFFSET:PROVIDER_OFFSET + len(eager)] != eager or
            len(candidate["stages"]) != 41):
        raise RuntimeError("v6 candidate lacks the eager provider or stage sequence")
    grouped_data = (stage_dir / "bundle/GCFIXC.data.bin").read_bytes()
    grouped = json.loads((stage_dir / "bundle/manifest.json").read_text(
        encoding="utf-8"))
    if (grouped_data.find(eager) != 5760 or
            [item["name"] for item in grouped["modules"]] !=
            ["EVSA", "EVSB", "EVSC", "EVSD"]):
        raise RuntimeError("v6 grouped follow-up lacks the eager provider")
    artifacts = {}
    for path in (stage_dir / "GCFIXD.data.bin",
                 stage_dir / "GCFIXD.header.bin",
                 stage_dir / "bundle/GCFIXC.data.bin",
                 stage_dir / "bundle/GCFIXC.header.bin"):
        artifacts[path.relative_to(stage_dir).as_posix()] = digest(path.read_bytes())
    for stage in candidate["stages"]:
        path = Path(stage["program"])
        if digest(path.read_bytes()) != stage["program_sha256"]:
            raise RuntimeError(f"stage {stage['index']} differs from manifest")
        artifacts[path.relative_to(stage_dir).as_posix()] = digest(path.read_bytes())
    for module in grouped["modules"]:
        path = Path(module["file"])
        if digest(path.read_bytes()) != module["program_sha256"]:
            raise RuntimeError(f"grouped module {module['name']} differs")
        artifacts[path.relative_to(stage_dir).as_posix()] = digest(path.read_bytes())
    result = {"format": "evo-resident-v6-emulator-candidate",
              "source_flash_sha256": SOURCE_SHA256,
              "donor_flash_sha256": DONOR_SHA256,
              "provider_source_sha256": digest(provider.read_bytes()),
              "legacy_provider_sha256": digest(legacy),
              "eager_provider_sha256": digest(eager),
              "patched_donor_sha256": digest(revised),
              "base_record_sha256": digest((base_dir / "GCFIXB.data.bin").read_bytes()),
              "target_record_sha256": digest(target),
              "target_header_sha256": digest((stage_dir / "GCFIXD.header.bin").read_bytes()),
              "grouped_record_sha256": digest(grouped_data),
              "stage_count": len(candidate["stages"]),
              "artifacts": artifacts,
              "scope": "disposable emulator candidate; hardware preflight required"}
    (output / "v6-index.json").write_text(json.dumps(result, indent=2) + "\n",
                                           encoding="utf-8")
    return result


def verify(output: Path) -> dict:
    index = json.loads((output / "v6-index.json").read_text(encoding="utf-8"))
    files = index.get("artifacts")
    if (index.get("format") != "evo-resident-v6-emulator-candidate" or
            index.get("source_flash_sha256") != SOURCE_SHA256 or
            index.get("donor_flash_sha256") != DONOR_SHA256 or
            index.get("provider_source_sha256") !=
            digest((ROOT / "payload/archive_gc_icon_provider.S").read_bytes()) or
            index.get("stage_count") != 41 or not isinstance(files, dict) or
            len(files) != 49):
        raise RuntimeError("v6 candidate index or source differs")
    for name, expected in files.items():
        parts = Path(name).parts
        if (not parts or Path(name).is_absolute() or ".." in parts or
                not name.endswith((".bin", ".py")) or
                digest((output / "candidate" / name).read_bytes()) != expected):
            raise RuntimeError(f"v6 artifact differs: {name}")
    stage = json.loads((output / "candidate/manifest.json").read_text(
        encoding="utf-8"))
    grouped = json.loads((output / "candidate/bundle/manifest.json").read_text(
        encoding="utf-8"))
    if (stage.get("target_name") != "GCFIXD" or
            stage.get("target_data_sha256") != index["target_record_sha256"] or
            grouped.get("new_data_sha256") != index["grouped_record_sha256"] or
            {f"bundle/{item['name']}.py": item["program_sha256"]
             for item in grouped["modules"]} !=
            {key: value for key, value in files.items()
             if key.startswith("bundle/") and key.endswith(".py")}):
        raise RuntimeError("v6 stage or grouped manifest differs")
    return {"artifact_count": len(files), "stage_count": 41,
            "eager_provider_sha256": index["eager_provider_sha256"],
            "scope": index["scope"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--donor", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        if args.source or args.donor or args.output_dir:
            parser.error("--verify takes no build inputs")
        result = verify(args.verify.resolve())
    else:
        if not args.source or not args.donor or not args.output_dir:
            parser.error("build needs --source, --donor, and --output-dir")
        result = build(args.source.resolve(), args.donor.resolve(),
                       args.output_dir.resolve())
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
