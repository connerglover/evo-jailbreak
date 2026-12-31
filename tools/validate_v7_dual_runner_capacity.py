"""Build a dual resident runner and test one GD00 resume in disposable emulation."""

from __future__ import annotations

import json
import argparse
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_v7_dual_rebound_bundle import build as build_rebound_bundle
from build_gc_fix14 import Layout, retire_source
from build_segmented_app_installer import fnv1a, make_stage
from package_resident_bundle_transfer import archived_wrapper, load_client
from probe_first_tile_stage import words
from probe_launcher_capacity import read_ram
from rebuild_resident_v6 import (repairable_data_stages, repairable_magic_stage,
                                 repairable_retirement)
from validate_archive_wrap import HOME_SHA256, run
from validate_guest_grouped_bundle import build_runner
from validate_resident_gated_order import reset_ram
from validate_v7_rebased_early_hook_reset import (DATA, DATA_SHA, NAME,
    HOOK_WRAPPER_OFFSET, RUNNER_RAM, SIGNED, active_records, digest, payload,
    stage_source)
from validate_v7_transferable_early_hook import (SOURCE, SOURCE_SHA,
    build_candidate)


DECODER_OFFSET = 11264
DISPATCHER_OFFSET = 12064
DECODER_RAM = RUNNER_RAM + DECODER_OFFSET - 8192
DISPATCHER_RAM = RUNNER_RAM + DISPATCHER_OFFSET - 8192
RUNNER_LENGTH = 2720


def build_dual(output: Path, *, gated_bundle: bool = False) -> tuple[Path, Path, dict]:
    # Reuse the proven layout and record-length calculation, then regenerate
    # every data stage against the combined image and its new prefix fingerprint.
    (output / "base").mkdir()
    base, _, _, base_info = build_candidate(output / "base")
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA or digest(DATA.read_bytes()) != DATA_SHA:
        raise RuntimeError("pinned source or full v7 resident data changed")
    old = next(e for e in entries(source) if e.name == "GCFIXB" and e.status == 255)
    free, start = old.data - 44, old.data - 44 - 12288
    if source[16 + start:16 + free + 44] != b"\xff" * 12332:
        raise RuntimeError("combined resident target is occupied")
    data = bytearray((base / "GCFIXD.data.bin").read_bytes())
    full = DATA.read_bytes()
    if full[8192 + RUNNER_LENGTH:] != b"\xff" * (4096 - RUNNER_LENGTH):
        raise RuntimeError("original final-runner slot changed")
    dispatcher_source = output / "dual-dispatch.c"
    dispatcher_source.write_text(
        "#include <stdint.h>\n"
        "uint32_t evo_entry(void *a,uint32_t b,uint32_t c){\n"
        f" uint32_t result=((uint32_t(*)(void*,uint32_t,uint32_t))0x{DECODER_RAM + 1:08x}u)(a,b,c);\n"
        " if(result==95u) result=((uint32_t(*)(void*,uint32_t,uint32_t))"
        f"0x{RUNNER_RAM + 1:08x}u)(a,b,c);\n"
        " return result; }\n", encoding="ascii")
    dispatcher, _ = compile_payload(dispatcher_source, output / "dispatcher")
    if len(dispatcher) > 224 or len(dispatcher) % 4:
        raise RuntimeError(f"dispatcher size {len(dispatcher)} exceeds 224-byte slot")
    wrapper, _ = compile_payload(ROOT / "payload/archive_restore_home_wrapper.c",
                                 output / "wrapper",
                                 (f"EVO_RESTORE_ENTRY=0x{DISPATCHER_RAM + 1:08x}u",))
    if len(wrapper) > 92 or len(wrapper) % 4:
        raise RuntimeError("dual Home wrapper exceeds 92-byte slot")
    data[HOOK_WRAPPER_OFFSET:HOOK_WRAPPER_OFFSET + 92] = wrapper + b"\xff" * (92 - len(wrapper))
    prefix_fnv = fnv1a(data[:8192])
    if gated_bundle:
        final_runner, _, bundle_info = build_rebound_bundle(output / "rebound",
                                                             prefix_fnv)
    else:
        manifest = json.loads((ROOT / ".build/resident-v7-source-a/gate/bundle-manifest.json")
                              .read_text(encoding="utf-8"))
        manifest["old_prefix_fnv"] = f"0x{prefix_fnv:08x}"
        reference = ROOT / ".build/resident-v6-eager-candidate-retryall/candidate/bundle"
        (output / "final-runner").mkdir()
        final_runner = build_runner(output / "final-runner", manifest,
                                    (reference / "GCFIXC.data.bin").read_bytes(),
                                    (reference / "GCFIXC.header.bin").read_bytes(),
                                    old_name="GCFIXD")
        bundle_info = None
    if len(final_runner) != RUNNER_LENGTH:
        raise RuntimeError(f"rebuilt follow-up runner changed length to {len(final_runner)}")
    data[8192:12288] = b"\xff" * 4096
    data[8192:8192 + len(final_runner)] = final_runner
    headers = tuple((e.header, fnv1a(source[16 + e.header:16 + e.header + 44]))
                    for e in entries(source)
                    if e.name in ("APPIMG", "EVCAPP", "ICOAPP") and e.status == 255)
    if len(headers) != 3:
        raise RuntimeError("prior App header guard changed")
    client = load_client()
    stage_address = int(base_info["rebased_GD00_target_vma"], 16)
    stage_dir = output / "GD00"
    stage_dir.mkdir()
    stage = make_stage(stage_dir, 0, "rebased-data", stage_address,
                       full[:256], preflight=(stage_address, 12332,
                                              fnv1a(b"\xff" * 12332)),
                       required_headers=headers,
                       required_spans=((start, 8192, prefix_fnv),))
    native = payload(Path(stage["program"]))
    archived = stage_source(native)
    record_length = len(client.build_appvar(NAME, archived.decode("ascii"))) + 8
    if record_length != base_info["GD00_record_length"]:
        raise RuntimeError("bound GD00 record length changed")
    ascii_words = struct.unpack("<2I", NAME.encode("ascii").ljust(8, b"\0"))
    fields = ("WORD0", "WORD1", "WORD2", "WORD3", "ASCII_WORD0", "ASCII_WORD1",
              "NAME_LENGTH", "RECORD_LENGTH", "PAYLOAD_LENGTH", "PAYLOAD_FNV")
    values = (*words(NAME), *ascii_words, len(NAME), record_length,
              len(native), fnv1a(native))
    defines = tuple(f"EVO_STAGE_{key}=0x{value:x}u" for key, value in zip(fields, values))
    decoder, _ = compile_payload(ROOT / "payload/archive_stage_decode_probe.c",
                                 output / "decoder", defines + ("EVO_STAGE_EXECUTE=1",))
    if len(decoder) > DISPATCHER_OFFSET - DECODER_OFFSET or len(decoder) % 4:
        raise RuntimeError("decoder exceeds 800-byte dedicated slot")
    data[DECODER_OFFSET:DECODER_OFFSET + len(decoder)] = decoder
    data[DISPATCHER_OFFSET:DISPATCHER_OFFSET + len(dispatcher)] = dispatcher
    if (data[:8192] != (base / "GCFIXD.data.bin").read_bytes()[:HOOK_WRAPPER_OFFSET] +
            wrapper + b"\xff" * (92 - len(wrapper)) +
            (base / "GCFIXD.data.bin").read_bytes()[HOOK_WRAPPER_OFFSET + 92:8192]):
        raise RuntimeError("dual build changed EVOP/boot prefix beyond wrapper")
    candidate = output / "candidate"
    candidate.mkdir()
    data = bytes(data)
    header = (base / "GCFIXD.header.bin").read_bytes()
    (candidate / "GCFIXD.data.bin").write_bytes(data)
    (candidate / "GCFIXD.header.bin").write_bytes(header)
    old_record = source[16 + old.data:16 + old.header + 44]
    old_span = (old.data, len(old_record), fnv1a(old_record))
    stages = []
    for offset in range(0, 12288, 256):
        part = data[offset:offset + 256]
        if part == b"\xff" * 256:
            continue
        preflight = ((start + 256, 12332 - 256, fnv1a(b"\xff" * (12332 - 256)))
                     if offset == 0 else (start, offset, fnv1a(data[:offset])))
        stages.append(make_stage(candidate, offset // 256, "data", start + offset,
                                 part, preflight=preflight,
                                 required_headers=headers, required_spans=(old_span,)))
    stages.append(make_stage(candidate, 48, "header-tail", free + 4, header[4:],
                             preflight=(start, 12288, fnv1a(data)),
                             required_headers=headers, required_spans=(old_span,)))
    stages.append(make_stage(candidate, 49, "header-magic", free, header[:4],
                             preflight=(start, 12332, fnv1a(data + b"\xff" * 4 + header[4:])),
                             required_headers=headers, required_spans=(old_span,)))
    layout = Layout(free_header=free, old_header=old.header,
                    old_record_fnv=fnv1a(old_record), required_headers=headers,
                    old_name="GCFIXB", new_name="GCFIXD")
    retire = retire_source(start, fnv1a(data), layout, new_data_size=12288,
                           extra_required_spans=((start, 12332, fnv1a(data + header)),))
    erased_header = f"0x{fnv1a(b'\xff' * 44):08x}"
    if retire.count(erased_header) != 1:
        raise RuntimeError("retirement header guard changed")
    retire = retire.replace(erased_header, f"0x{fnv1a(header):08x}")
    retire_source_path = candidate / "stage-50-retire.S"
    retire_program = candidate / "stage-50-retire.py"
    retire_source_path.write_text(retire, encoding="utf-8")
    run(candidate / "stage-50-build.txt", "python", str(ROOT / "tools/build.py"),
        str(retire_source_path), "--output", str(retire_program))
    stages.append({"index": 50, "label": "retire-old-GCFIXB",
                   "target_vma": f"0x{old.header + 4:08x}", "bytes": 1,
                   "program": str(retire_program),
                   "program_sha256": digest(retire_program.read_bytes())})
    stage_manifest = {"source_flash_sha256": SOURCE_SHA,
                      "source_record_fnv": f"0x{fnv1a(old_record):08x}",
                      "target_name": "GCFIXD", "target_data_vma": start,
                      "target_header_vma": free, "target_data_sha256": digest(data),
                      "target_header_sha256": digest(header), "stages": stages}
    repairable_data_stages(candidate, stage_manifest)
    repairable_retirement(candidate, stage_manifest)
    repairable_magic_stage(candidate, stage_manifest)
    (candidate / "manifest.json").write_text(json.dumps(stage_manifest, indent=2) + "\n")
    wrapper_file = output / "GD00.8py2"
    wrapper_file.write_bytes(archived_wrapper(client, NAME, archived))
    info = {"final_runner_bytes": len(final_runner), "decoder_bytes": len(decoder),
            "dispatcher_bytes": len(dispatcher), "wrapper_bytes": len(wrapper),
            "unused_extension_bytes": 4096 - len(final_runner) - len(decoder) - len(dispatcher),
            "prefix_fnv": f"0x{prefix_fnv:08x}", "stage_count": len(stages),
            "hook_data_sha256": digest(data), "GD00_record_length": record_length,
            "all_module_gate": gated_bundle,
            "rebound_bundle": bundle_info,
            "rebased_GD00_target_vma": f"0x{stage_address:08x}"}
    (output / "capacity.json").write_text(json.dumps(info, indent=2) + "\n")
    return candidate, wrapper_file, info


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspect-output", type=Path,
                        help="inspect a finished guest run without replaying any stage")
    parser.add_argument("--full-bundle", action="store_true",
                        help="embed runner bound to rebuilt guarded EVSA-EVSD modules")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = (args.inspect_output.resolve() if args.inspect_output else
              Path(tempfile.mkdtemp(prefix="v7-dual-runner-", dir=ROOT / ".build")))
    if args.inspect_output:
        candidate = output / "candidate"
        info = json.loads((output / "capacity.json").read_text(encoding="utf-8"))
        installed = Path(json.loads((output / "guest-install.txt").read_text(
            encoding="utf-8"))["output"]) / "working.flash"
    else:
        candidate, stage, info = build_dual(output, gated_bundle=args.full_bundle)
        guest = subprocess.run(("python", str(ROOT / "tools/validate_guest_resident_upgrade.py"),
                                "--source-flash", str(SOURCE), "--stage-dir", str(candidate)),
                               cwd=ROOT, capture_output=True, text=True, timeout=900)
        (output / "guest-install.txt").write_text(guest.stdout + guest.stderr)
        if guest.returncode:
            raise RuntimeError("dual guest bootstrap failed; see guest-install.txt")
        installed = Path(json.loads(guest.stdout)["output"]) / "working.flash"
    before_stage = installed.read_bytes()
    hook = next(e for e in entries(before_stage) if e.name == "GCFIXD" and e.status == 255)
    if (len(entries(before_stage)) != 15 or hook.length != 12288 or
            digest(before_stage[16 + hook.data:16 + hook.header]) != info["hook_data_sha256"] or
            before_stage[SIGNED] != SOURCE.read_bytes()[SIGNED]):
        raise RuntimeError("guest-installed dual record differs")
    flash = output / "working.flash"
    if not args.inspect_output:
        shutil.copyfile(installed, flash)
        sent = output / "sent.state"
        run(output / "send.txt", str(sender), str(bundle), str(flash), str(stage),
            NAME, str(sent), "--native-file")
    before = flash.read_bytes()
    target = int(info["rebased_GD00_target_vma"], 16)
    if args.inspect_output:
        home = output / "reset-valid/home.state"
        after = before
    else:
        if (len(entries(before)) != 16 or
                before[16 + target:16 + target + 12332] != b"\xff" * 12332):
            raise RuntimeError("archived GD00 target changed")
        prior_active = active_records(before)
        after, home = reset_ram(output, "valid", flash, sent, bundle, cli)
    ram = read_ram(cli, bundle, flash, home,
                   {"marker": (0x2014065c, 4),
                    "runner_start": (RUNNER_RAM, 256),
                    "runner_end": (RUNNER_RAM + RUNNER_LENGTH - 256, 256),
                    "decoder_start": (DECODER_RAM, 256),
                    "decoder_end": (DECODER_RAM + info["decoder_bytes"] - 256, 256)})
    installed_data = (candidate / "GCFIXD.data.bin").read_bytes()
    marker = int.from_bytes(ram["marker"], "little")
    source_user = {(e.name, digest(SOURCE.read_bytes()[16 + e.data:16 + e.header + 44]))
                   for e in entries(SOURCE.read_bytes()) if e.status == 255 and e.name != "GCFIXB"}
    after_user = {(e.name, digest(after[16 + e.data:16 + e.header + 44]))
                  for e in entries(after) if e.status == 255 and e.name not in ("GCFIXD", NAME)}
    if (marker != 0x55 or len(entries(after)) != 16 or
            after[16 + target:16 + target + 256] != DATA.read_bytes()[:256] or
            after[SIGNED] != SOURCE.read_bytes()[SIGNED] or source_user != after_user or
            (not args.inspect_output and active_records(after) != prior_active) or
            ram["runner_start"] != installed_data[8192:8448] or
            ram["runner_end"] != installed_data[8192 + RUNNER_LENGTH - 256:8192 + RUNNER_LENGTH] or
            ram["decoder_start"] != installed_data[DECODER_OFFSET:DECODER_OFFSET + 256] or
            ram["decoder_end"] != installed_data[DECODER_OFFSET + info["decoder_bytes"] - 256:
                                                   DECODER_OFFSET + info["decoder_bytes"]]):
        raise RuntimeError(f"dual first-Home resume or RAM copies failed, marker={marker:#x}")
    result = {**info, "guest_installed_record": True,
              "GD00_first_Home_marker": f"0x{marker:02x}",
              "runner_and_decoder_RAM_copies_exact": True,
              "signed_and_active_archive_preserved": True,
              "followup_activation": "not tested",
              "scope": "disposable emulator, host-driven bootstrap, no physical package",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
