"""Test a host-patched early callback with a guest-archived rebased GD00.

The resident hook modification is an emulator fixture only. The GD00 carrier
is transferred through the guest USB client before OS Reset RAM.
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a, make_stage
from package_resident_bundle_transfer import archived_wrapper, load_client
from probe_first_tile_stage import words
from probe_launcher_capacity import read_ram
from validate_archive_wrap import HOME_SHA256, run
from validate_resident_gated_order import reset_ram


SOURCE = ROOT / ".build/guest-resident-upgrade-ta8aqbsi/working.flash"
SOURCE_SHA = "8bc4109ff5b322d95d054e8df633c0671095731fdb4fcfb1bf91c9883f134010"
DATA = ROOT / ".build/resident-v7-source-a/candidate/GCFIXD.data.bin"
DATA_SHA = "752b7af2d02d7df4ba60b04070634c92f6da36ec543b14cc8cff65e143e8e3ec"
HOOK_WRAPPER_OFFSET = 4552
HOOK_RUNNER_OFFSET = 8192
RUNNER_RAM = 0x20171400
NAME = "GD00"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def payload(program: Path) -> bytes:
    tree = ast.parse(program.read_text(encoding="utf-8"))
    matches = [ast.literal_eval(node.value.args[0]) for node in ast.walk(tree)
               if isinstance(node, ast.Assign) and
               any(isinstance(item, ast.Name) and item.id == "payload"
                   for item in node.targets) and
               isinstance(node.value, ast.Call) and
               isinstance(node.value.func, ast.Name) and
               node.value.func.id == "bytearray" and len(node.value.args) == 1]
    if len(matches) != 1 or not isinstance(matches[0], bytes):
        raise RuntimeError("native stage payload format changed")
    return matches[0]


def stage_source(native: bytes) -> bytes:
    return ("# Emulator-only staged module v7 rebased GD00.\r\n"
            "PAYLOAD = " + bytes_literal(native) + "\r\n").encode("ascii")


def active_records(image: bytes) -> list[tuple[str, int, str]]:
    return sorted((item.name, item.header,
                   digest(image[16 + item.data:16 + item.header + 44]))
                  for item in entries(image) if item.status == 255)


def build_stage(output: Path, start: int, prefix: tuple[int, int, int],
                headers: tuple[tuple[int, int], ...], data: bytes) -> Path:
    output.mkdir()
    stage = make_stage(output, 0, "rebased-data", start, data[:256],
                       preflight=(start, 12332, fnv1a(b"\xff" * 12332)),
                       required_headers=headers, required_spans=(prefix,))
    return Path(stage["program"])


def main() -> None:
    source, data = SOURCE.read_bytes(), DATA.read_bytes()
    if digest(source) != SOURCE_SHA or digest(data) != DATA_SHA:
        raise RuntimeError("pinned source or v7 data changed")
    chain = entries(source)
    hook = [item for item in chain if item.name == "GCFIXD" and item.status == 255]
    if len(chain) != 15 or len(hook) != 1 or hook[0].length != 12288:
        raise RuntimeError("expected one active 12 KiB resident hook")
    hook = hook[0]
    free = hook.data - 44
    if free != 0x00FBD8BC:
        raise RuntimeError("source free position changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    client = load_client()
    output = Path(tempfile.mkdtemp(prefix="v7-rebased-home-reset-", dir=ROOT / ".build"))
    patched = bytearray(source)
    wrapper, _ = compile_payload(ROOT / "payload/archive_restore_home_wrapper.c",
                                 output / "home-wrapper",
                                 (f"EVO_RESTORE_ENTRY=0x{RUNNER_RAM + 1:08x}u",))
    if len(wrapper) > 92 or len(wrapper) % 4:
        raise RuntimeError("first-Home wrapper exceeds existing 92-byte slot")
    wrapper_at = 16 + hook.data + HOOK_WRAPPER_OFFSET
    patched[wrapper_at:wrapper_at + 92] = wrapper + b"\xff" * (92 - len(wrapper))
    prefix = (hook.data, 8192,
              fnv1a(patched[16 + hook.data:16 + hook.data + 8192]))
    headers = tuple((item.header, fnv1a(source[16 + item.header:16 + item.header + 44]))
                    for item in chain if item.name in ("APPIMG", "EVCAPP", "ICOAPP")
                    and item.status == 255)
    if len(headers) != 3:
        raise RuntimeError("three active App headers are required")
    # The archived stage consumes space above the new target. Compile once to
    # measure its record length, then bind a second build below its actual span.
    provisional = build_stage(output / "provisional", free - 16384,
                              prefix, headers, data)
    provisional_source = stage_source(payload(provisional))
    # The USB AppVar payload omits the OS's eight-byte Archive data prefix.
    record_length = len(client.build_appvar(NAME, provisional_source.decode("ascii"))) + 8
    padded = (record_length + 3) & ~3
    next_free = free - padded - 44
    target = next_free - 12288
    stage = build_stage(output / "bound", target, prefix, headers, data)
    native = payload(stage)
    archived_source = stage_source(native)
    if (len(client.build_appvar(NAME, archived_source.decode("ascii"))) + 8 != record_length or
            target < 0x680000 or
            patched[16 + target:16 + next_free + 44] != b"\xff" * 12332):
        raise RuntimeError("stage record length or lower erased target changed")
    ascii_words = struct.unpack("<2I", NAME.encode("ascii").ljust(8, b"\0"))
    keys = ("WORD0", "WORD1", "WORD2", "WORD3", "ASCII_WORD0", "ASCII_WORD1",
            "NAME_LENGTH", "RECORD_LENGTH", "PAYLOAD_LENGTH", "PAYLOAD_FNV")
    values = (*words(NAME), *ascii_words, len(NAME), record_length,
              len(native), fnv1a(native))
    defines = tuple(f"EVO_STAGE_{key}=0x{value:x}u" for key, value in zip(keys, values))
    decoder, _ = compile_payload(ROOT / "payload/archive_stage_decode_probe.c",
                                 output / "decoder", defines + ("EVO_STAGE_EXECUTE=1",))
    if len(decoder) > 1024 or len(decoder) % 4:
        raise RuntimeError("native decoder exceeds resident 4 KiB slot")
    runner_at = 16 + hook.data + HOOK_RUNNER_OFFSET
    patched[runner_at:runner_at + 4096] = b"\xff" * 4096
    patched[runner_at:runner_at + len(decoder)] = decoder
    if fnv1a(patched[16 + hook.data:16 + hook.data + 8192]) != prefix[2]:
        raise RuntimeError("decoder unexpectedly changed its guarded hook prefix")
    damaged_source = bytearray(archived_source)
    nibble = archived_source.index(b"PAYLOAD = b'\\x") + len(b"PAYLOAD = b'\\x")
    damaged_source[nibble] = ord("f") if damaged_source[nibble] != ord("f") else ord("e")
    cases = {"valid": archived_source, "damaged": bytes(damaged_source)}
    if cases["valid"] == cases["damaged"] or len(cases["valid"]) != len(cases["damaged"]):
        raise RuntimeError("damaged stage control changed length")
    results = {}
    for label, stage_source_bytes in cases.items():
        flash = output / f"{label}.flash"
        flash.write_bytes(patched)
        wrapper_file = output / f"{label}.8py2"
        wrapper_file.write_bytes(archived_wrapper(client, NAME, stage_source_bytes))
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(wrapper_file), NAME, str(sent), "--native-file")
        before = flash.read_bytes()
        inserted = [item for item in entries(before)
                    if item.name == NAME and item.status == 255]
        if (len(inserted) != 1 or len(entries(before)) != 16 or
                inserted[0].length != record_length or
                inserted[0].data - 44 != next_free or
                before[16 + target:16 + next_free + 44] != b"\xff" * 12332):
            raise RuntimeError(f"{label}: guest stage Archive placement differs")
        prior_active = active_records(before)
        after, home = reset_ram(output, label, flash, sent, bundle, cli)
        marker = int.from_bytes(read_ram(cli, bundle, flash, home,
                                         {"marker": (0x2014065c, 4)})["marker"], "little")
        changed = [i - 16 for i, (a, b) in enumerate(zip(before, after))
                   if a != b and 0x380000 <= i - 16 < 0x1000000]
        if (after[SIGNED] != before[SIGNED] or active_records(after) != prior_active or
                len(entries(after)) != 16):
            raise RuntimeError(f"{label}: signed or active Archive record changed")
        if label == "valid":
            if (marker != 0x55 or not changed or
                    any(not target <= address < target + 256 for address in changed) or
                    after[16 + target:16 + target + 256] != data[:256]):
                raise RuntimeError("first-Home callback did not write exact rebased GD00")
        elif marker != 0x67 or changed or after[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError("damaged stage was not refused without a flash change")
        results[label] = {"marker": f"0x{marker:08x}",
                          "persistent_bytes_changed": len(changed),
                          "home_screen_sha256": HOME_SHA256}
    summary = {"source_sha256": SOURCE_SHA, "original_records": 15,
               "with_stage_records": 16, "hook_free_vma": f"0x{free:08x}",
               "stage_record_length": record_length,
               "stage_data_vma": f"0x{free - padded:08x}",
               "after_stage_free_vma": f"0x{next_free:08x}",
               "rebased_target_vma": f"0x{target:08x}",
               "decoder_bytes": len(decoder), "wrapper_bytes": len(wrapper),
               "cases": results,
               "scope": "host-patched resident hook, guest stage transfer and OS Reset RAM; no transferable hook or physical use",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
