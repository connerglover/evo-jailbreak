"""Source-rebind a GCFIXE dual record in the saved physical-order guest.

The original GCFIXD completion is a host-constructed disposable fixture.
No serial device or physical installer is used here.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_grouped_stage_bundle import build as build_grouped
from build_segmented_app_installer import fnv1a, make_stage
from package_resident_bundle_transfer import archived_wrapper, load_client
from probe_first_tile_stage import words
from probe_resident_full_module_gate import preflight_source
from validate_archive_wrap import HOME_SHA256, run
from validate_guest_grouped_bundle import build_runner
from validate_resident_gated_order import reset_ram
from validate_v7_dual_runner_capacity import (DECODER_OFFSET, DISPATCHER_OFFSET,
                                              DECODER_RAM, DISPATCHER_RAM, RUNNER_LENGTH)
from validate_v7_physical_order_dual_migration import (SOURCE, SOURCE_SHA, PACKAGE,
                                                       TARGET, FREE, SIGNED,
                                                       preserved_user_records)
from validate_v7_rebased_early_hook_reset import (DATA, NAME, RUNNER_RAM,
                                                  HOOK_WRAPPER_OFFSET, payload,
                                                  stage_source)


DUAL = ROOT / ".build/v7-dual-runner-g10y99y5/candidate"
E_DATA = 0x00FBA8BC
E_HEADER = 0x00FBD8BC
STUB_SLOT = slice(32, 104)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def complete_old(source: bytes) -> bytes:
    old_data = (PACKAGE / "GCFIXD.data.bin").read_bytes()
    old_header = (PACKAGE / "GCFIXD.header.bin").read_bytes()
    old_b = next(e for e in entries(source) if e.name == "GCFIXB" and e.status == 255)
    if (digest(source) != SOURCE_SHA or len(entries(source)) != 14 or
            len(preserved_user_records(source)) != 13 or
            source[16 + TARGET:16 + TARGET + 15 * 256] != old_data[:15 * 256] or
            source[16 + TARGET + 15 * 256:16 + FREE + 44] !=
            b"\xff" * (12288 - 15 * 256 + 44) or old_b.data - 44 != FREE):
        raise RuntimeError("saved physical-order source changed")
    finished = bytearray(source)
    finished[16 + TARGET + 15 * 256:16 + FREE] = old_data[15 * 256:]
    finished[16 + FREE:16 + FREE + 44] = old_header
    finished[16 + old_b.header + 4] = 0
    if (len(entries(finished)) != 15 or
            preserved_user_records(finished) != preserved_user_records(source) or
            finished[SIGNED] != source[SIGNED]):
        raise RuntimeError("synthetic old completion changed protected bytes")
    return bytes(finished)


def _set_module(output: Path, module: dict, native: bytes) -> None:
    if len(native) > 4000 or len(native) % 4:
        raise RuntimeError("grouped module exceeds native decoder buffer")
    name = module["name"]
    program = b"# Emulator-only grouped stage.\r\nPAYLOAD = " + \
              bytes_literal(native).encode("ascii") + b"\r\n"
    path = output / f"{name}.py"
    path.write_bytes(program)
    module.update({"file": str(path), "program_sha256": digest(program),
                   "record_length": 25 + 4 + len(program) + 1,
                   "payload_bytes": len(native),
                   "payload_fnv": f"0x{fnv1a(native):08x}"})


def build(output: Path) -> tuple[Path, Path, dict]:
    output.mkdir(parents=True, exist_ok=True)
    original = SOURCE.read_bytes()
    completed = complete_old(original)
    if completed[16 + E_DATA:16 + E_HEADER + 44] != b"\xff" * 12332:
        raise RuntimeError("entire GCFIXE target is not erased")
    (output / "old-completed.flash").write_bytes(completed)
    data = bytearray((DUAL / "GCFIXD.data.bin").read_bytes())
    header = bytearray((DUAL / "GCFIXD.header.bin").read_bytes())
    if len(data) != 12288 or len(header) != 44:
        raise RuntimeError("dual source layout changed")
    stub_source = (ROOT / "payload/archive_gc_stack_relocator.S").read_text(
        encoding="utf-8")
    old_token = "0xe803e817  /* X,D */"
    if stub_source.count(old_token) != 1:
        raise RuntimeError("stack stub name token changed")
    rebound_stub = output / "GCFIXE-stub.S"
    rebound_stub.write_text(stub_source.replace(old_token,
                             "0xe804e817  /* X,E */"), encoding="utf-8")
    stub, _ = compile_payload(rebound_stub, output / "GCFIXE-stub",
                              ("EVO_GC_STUB_GCFIXD=1",))
    if len(stub) > 72 or len(stub) % 4:
        raise RuntimeError("GCFIXE stack stub exceeds 72 bytes")
    data[STUB_SLOT] = stub + b"\xff" * (72 - len(stub))
    tokens = [0xe800 + ord(char) - ord("A") for char in "GCFIXE"] + [0, 0]
    struct.pack_into("<8H", header, 28, *tokens)
    wrapper, _ = compile_payload(ROOT / "payload/archive_restore_home_wrapper.c",
                                 output / "wrapper",
                                 (f"EVO_RESTORE_ENTRY=0x{DISPATCHER_RAM + 1:08x}u",))
    if len(wrapper) > 92 or len(wrapper) % 4:
        raise RuntimeError("dual Home wrapper exceeds slot")
    data[HOOK_WRAPPER_OFFSET:HOOK_WRAPPER_OFFSET + 92] = \
        wrapper + b"\xff" * (92 - len(wrapper))
    prefix = fnv1a(data[:8192])
    provisional = bytearray(completed)
    provisional[16 + E_DATA:16 + E_HEADER] = data
    provisional[16 + E_HEADER:16 + E_HEADER + 44] = header
    if len(entries(provisional)) != 16:
        raise RuntimeError("provisional GCFIXE Archive chain failed")
    (output / "provisional.flash").write_bytes(provisional)
    grouped_dir = output / "grouped"
    manifest = build_grouped(bytes(provisional), grouped_dir,
                             old_name="GCFIXE")
    if int(manifest["old_prefix_fnv"], 16) != prefix:
        raise RuntimeError("grouped modules bound a different E prefix")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    reference = output / "module-reference.flash"
    reference.write_bytes(provisional)
    for module in manifest["modules"][1:]:
        name = module["name"]
        run(output / f"send-ref-{name}.txt", str(sender), str(bundle),
            str(reference), module["file"], name,
            str(output / f"send-ref-{name}.state"), "--archive")
    reference_bytes = reference.read_bytes()
    package = {"records": []}
    for module in manifest["modules"][1:]:
        found = next(e for e in entries(reference_bytes)
                     if e.name == module["name"] and e.status == 255)
        package["records"].append({
            "name": module["name"], "archive_length": found.length,
            "archive_data_sha256": digest(reference_bytes[16 + found.data:
                                                          16 + found.data + found.length]),
            "archive_header_sha256": digest(reference_bytes[16 + found.header:
                                                            16 + found.header + 44])})
    expected = (grouped_dir / "GCFIXC.data.bin").read_bytes()
    base_a = (grouped_dir / "EVSA.c").read_text(encoding="utf-8")
    marker = "    uint32_t cursor = 0x00ffffd4u;"
    if base_a.count(marker) != 1:
        raise RuntimeError("EVSA guard insertion point changed")
    gated = grouped_dir / "EVSA-gated.c"
    gated.write_text(base_a.replace(marker,
                     preflight_source(package, reference_bytes, expected) + marker),
                     encoding="utf-8")
    native, _ = compile_payload(gated, grouped_dir / "native-EVSA-gated")
    _set_module(grouped_dir, manifest["modules"][0], native)
    (grouped_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (output / "runner").mkdir()
    runner = build_runner(output / "runner", manifest, expected,
                          (grouped_dir / "GCFIXC.header.bin").read_bytes(),
                          old_name="GCFIXE")
    if len(runner) != RUNNER_LENGTH:
        raise RuntimeError("GCFIXE follow-up runner exceeds established slot")
    (output / "native-grouped-runner").mkdir()
    (output / "native-grouped-runner/payload.bin").write_bytes(runner)
    data[8192:12288] = b"\xff" * 4096
    data[8192:8192 + RUNNER_LENGTH] = runner
    headers = tuple((e.header, fnv1a(completed[16 + e.header:16 + e.header + 44]))
                    for e in entries(completed)
                    if e.name in ("APPIMG", "EVCAPP", "ICOAPP") and e.status == 255)
    if len(headers) != 3:
        raise RuntimeError("three App headers required")
    client = load_client()
    old_d = next(e for e in entries(completed)
                 if e.name == "GCFIXD" and e.status == 255)
    old_record = completed[16 + old_d.data:16 + old_d.header + 44]
    stage_dir = output / "GD00"
    stage_dir.mkdir()
    # The first compile fixes the archived carrier length; the second binds
    # its actual post-append free position. Both guard the entire next span.
    guess_target = E_DATA - 44 - 2668 - 12332
    provisional_stage = make_stage(stage_dir, 0, "GD00-guess", guess_target,
                                   DATA.read_bytes()[:256],
                                   preflight=(guess_target, 12332,
                                              fnv1a(b"\xff" * 12332)),
                                   required_headers=headers,
                                   required_spans=((E_DATA, 8192, prefix),))
    guess_native = payload(Path(provisional_stage["program"]))
    guess_source = stage_source(guess_native)
    length = len(client.build_appvar(NAME, guess_source.decode("ascii"))) + 8
    padded = (length + 3) & ~3
    after_carrier_free = E_DATA - 44 - padded - 44
    stage_target = after_carrier_free - 12332
    bound = make_stage(stage_dir, 1, "GD00-rebased", stage_target,
                       DATA.read_bytes()[:256],
                       preflight=(stage_target, 12332, fnv1a(b"\xff" * 12332)),
                       required_headers=headers,
                       required_spans=((E_DATA, 8192, prefix),))
    stage_native = payload(Path(bound["program"]))
    archived = stage_source(stage_native)
    if len(client.build_appvar(NAME, archived.decode("ascii"))) + 8 != length:
        raise RuntimeError("GD00 carrier length changed after rebase")
    wrapper_path = output / "GD00.8py2"
    wrapper_path.write_bytes(archived_wrapper(client, NAME, archived))
    ascii_words = struct.unpack("<2I", NAME.encode("ascii").ljust(8, b"\0"))
    fields = ("WORD0", "WORD1", "WORD2", "WORD3", "ASCII_WORD0", "ASCII_WORD1",
              "NAME_LENGTH", "RECORD_LENGTH", "PAYLOAD_LENGTH", "PAYLOAD_FNV")
    values = (*words(NAME), *ascii_words, len(NAME), length,
              len(stage_native), fnv1a(stage_native))
    defines = tuple(f"EVO_STAGE_{key}=0x{value:x}u" for key, value in zip(fields, values))
    decoder, _ = compile_payload(ROOT / "payload/archive_stage_decode_probe.c",
                                 output / "decoder",
                                 defines + ("EVO_STAGE_EXECUTE=1",))
    if len(decoder) > DISPATCHER_OFFSET - DECODER_OFFSET or len(decoder) % 4:
        raise RuntimeError("GD00 decoder exceeds extension slot")
    dispatcher_source = output / "dispatch.c"
    dispatcher_source.write_text(
        "#include <stdint.h>\n"
        "uint32_t evo_entry(void *a,uint32_t b,uint32_t c){\n"
        f" uint32_t result=((uint32_t(*)(void*,uint32_t,uint32_t))0x{DECODER_RAM + 1:08x}u)(a,b,c);\n"
        " if(result==95u) result=((uint32_t(*)(void*,uint32_t,uint32_t))"
        f"0x{RUNNER_RAM + 1:08x}u)(a,b,c);\n"
        " return result; }\n", encoding="ascii")
    dispatcher, _ = compile_payload(dispatcher_source, output / "dispatcher")
    if len(dispatcher) > 224 or len(dispatcher) % 4:
        raise RuntimeError("dispatcher exceeds slot")
    data[DECODER_OFFSET:DECODER_OFFSET + len(decoder)] = decoder
    data[DISPATCHER_OFFSET:DISPATCHER_OFFSET + len(dispatcher)] = dispatcher
    if fnv1a(data[:8192]) != prefix:
        raise RuntimeError("resident prefix changed after decoder and runner build")
    candidate = output / "candidate"
    candidate.mkdir()
    (candidate / "GCFIXE.data.bin").write_bytes(data)
    (candidate / "GCFIXE.header.bin").write_bytes(header)
    info = {"source_record_count": 14, "completed_record_count": 15,
            "successor_record_count": 16, "E_data_vma": f"0x{E_DATA:08x}",
            "E_header_vma": f"0x{E_HEADER:08x}",
            "prefix_fnv": f"0x{prefix:08x}", "GCFIXE_sha256": digest(data),
            "GD00_target_vma": f"0x{stage_target:08x}",
            "GD00_record_length": length, "runner_bytes": len(runner),
            "decoder_bytes": len(decoder), "dispatcher_bytes": len(dispatcher),
            "modules": {m["name"]: m["payload_fnv"] for m in manifest["modules"]}}
    (output / "build-info.json").write_text(json.dumps(info, indent=2) + "\n")
    return candidate, wrapper_path, info


def main() -> None:
    audit(ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    output = Path(tempfile.mkdtemp(prefix="v7-physical-E-rebound-", dir=ROOT / ".build"))
    candidate, wrapper, info = build(output)
    print(json.dumps({**info, "evidence_dir": str(output)}, indent=2))


if __name__ == "__main__":
    main()
