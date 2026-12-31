"""Rebind all grouped modules and EVSA's all-module guard to a dual hook."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a
from probe_resident_full_module_gate import preflight_source
from validate_archive_wrap import run
from validate_guest_grouped_bundle import build_runner


REFERENCE = ROOT / ".build/resident-v6-eager-candidate-retryall/candidate/bundle"
INSTALLED = ROOT / ".build/guest-resident-upgrade-wotg2cuo/working.flash"
INSTALLED_SHA = "6d5780ce07ea1574ef626f1a58f3a935995ea9fab55b81ffc1cf8b67c0c0b8b5"
OLD_PREFIX = "#define OLD_PREFIX_FNV 0xc02ccaebu"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build(output: Path, prefix_fnv: int) -> tuple[bytes, Path, dict]:
    output.mkdir(parents=True)
    original = INSTALLED.read_bytes()
    if digest(original) != INSTALLED_SHA:
        raise RuntimeError("pinned reference guest hook changed")
    hook = next(e for e in entries(original)
                if e.name == "GCFIXD" and e.status == 255)
    if fnv1a(original[16 + hook.data:16 + hook.data + 8192]) != prefix_fnv:
        raise RuntimeError("reference hook prefix differs from dual build")
    manifest = json.loads((REFERENCE / "manifest.json").read_text(encoding="utf-8"))
    manifest["old_prefix_fnv"] = f"0x{prefix_fnv:08x}"
    manifest["old_name"] = "GCFIXD"
    for module in manifest["modules"]:
        name = module["name"]
        if name == "EVSA":
            continue
        source = (REFERENCE / f"{name}.c").read_text(encoding="utf-8")
        if source.count(OLD_PREFIX) != 1:
            raise RuntimeError(f"{name} prefix source changed")
        path = output / f"{name}.c"
        path.write_text(source.replace(OLD_PREFIX,
                    f"#define OLD_PREFIX_FNV 0x{prefix_fnv:08x}u"), encoding="utf-8")
        native, _ = compile_payload(path, output / f"{name}-native")
        _set_module(output, module, native)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    reference_flash = output / "reference.flash"
    shutil.copyfile(INSTALLED, reference_flash)
    for module in manifest["modules"][1:]:
        name = module["name"]
        run(output / f"send-{name}.txt", str(sender), str(bundle),
            str(reference_flash), module["file"], name,
            str(output / f"send-{name}.state"), "--archive")
    reference_image = reference_flash.read_bytes()
    package = {"records": []}
    for module in manifest["modules"][1:]:
        name = module["name"]
        item = next(e for e in entries(reference_image)
                    if e.name == name and e.status == 255)
        package["records"].append({
            "name": name, "archive_length": item.length,
            "archive_data_sha256": digest(reference_image[16 + item.data:
                                                         16 + item.data + item.length]),
            "archive_header_sha256": digest(reference_image[16 + item.header:
                                                            16 + item.header + 44])})
    expected_data = (REFERENCE / "GCFIXC.data.bin").read_bytes()
    base_evsa = (REFERENCE / "EVSA.c").read_text(encoding="utf-8")
    marker = "    uint32_t cursor = 0x00ffffd4u;"
    if base_evsa.count(marker) != 1 or base_evsa.count(OLD_PREFIX) != 1:
        raise RuntimeError("EVSA insertion or prefix point changed")
    gated = base_evsa.replace(marker,
                              preflight_source(package, reference_image,
                                               expected_data) + marker)
    gated = gated.replace(OLD_PREFIX,
                          f"#define OLD_PREFIX_FNV 0x{prefix_fnv:08x}u")
    evsa_source = output / "EVSA-gated.c"
    evsa_source.write_text(gated, encoding="utf-8")
    native, _ = compile_payload(evsa_source, output / "EVSA-native")
    _set_module(output, manifest["modules"][0], native)
    package_root = output / "package"
    stage_bundle = package_root / "bundle"
    runner_folder = package_root / "native-grouped-runner"
    stage_bundle.mkdir(parents=True)
    runner_folder.mkdir()
    for name in ("GCFIXC.data.bin", "GCFIXC.header.bin"):
        shutil.copyfile(REFERENCE / name, stage_bundle / name)
    (stage_bundle / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (output / "final-runner").mkdir()
    runner = build_runner(output / "final-runner", manifest, expected_data,
                          (REFERENCE / "GCFIXC.header.bin").read_bytes(),
                          old_name="GCFIXD")
    (runner_folder / "payload.bin").write_bytes(runner)
    info = {"modules": {m["name"]: {"record_length": m["record_length"],
                                   "payload_fnv": m["payload_fnv"]}
                        for m in manifest["modules"]},
            "runner_bytes": len(runner),
            "reference_record_count": len(entries(reference_image)),
            "reference_prefix_fnv": f"0x{prefix_fnv:08x}"}
    (output / "bundle-info.json").write_text(json.dumps(info, indent=2) + "\n")
    return runner, stage_bundle, info


def _set_module(output: Path, module: dict, native: bytes) -> None:
    name = module["name"]
    if len(native) > 4000 or len(native) % 4:
        raise RuntimeError(f"{name} exceeds grouped decoder buffer")
    source = (b"# Emulator-only grouped stage.\r\nPAYLOAD = " +
              bytes_literal(native).encode("ascii") + b"\r\n")
    program = output / f"{name}.py"
    program.write_bytes(source)
    module.update({"file": str(program), "program_sha256": digest(source),
                   "record_length": 25 + 4 + len(source) + 1,
                   "payload_bytes": len(native),
                   "payload_fnv": f"0x{fnv1a(native):08x}"})
