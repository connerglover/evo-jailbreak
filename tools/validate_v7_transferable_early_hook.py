"""Guest-install a source-built early hook, then resume GD00 after Reset RAM.

All writes run in a disposable emulator. This is a host-driven bootstrap, not
an autonomous installer or a physical calculator package.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_gc_fix14 import Layout, retire_source
from build_segmented_app_installer import fnv1a, make_stage
from package_resident_bundle_transfer import archived_wrapper, load_client
from probe_first_tile_stage import words
from probe_launcher_capacity import read_ram
from rebuild_resident_v6 import (repairable_data_stages, repairable_magic_stage,
                                 repairable_retirement)
from validate_archive_wrap import HOME_SHA256, run
from validate_resident_gated_order import reset_ram
from validate_v7_rebased_early_hook_reset import (DATA, DATA_SHA, HOOK_RUNNER_OFFSET,
                                                  HOOK_WRAPPER_OFFSET, NAME, RUNNER_RAM,
                                                  SOURCE as INSTALLED, SOURCE_SHA as INSTALLED_SHA,
                                                  active_records, digest, payload,
                                                  stage_source)


SOURCE = ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash"
SOURCE_SHA = "1e176a068dbcacd6e1b1117587823f5301b70b671ae38123df328cdac7c6c7eb"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)


def build_candidate(output: Path) -> tuple[Path, Path, Path, dict]:
    source = SOURCE.read_bytes()
    installed = INSTALLED.read_bytes()
    data = DATA.read_bytes()
    if (digest(source) != SOURCE_SHA or digest(installed) != INSTALLED_SHA or
            digest(data) != DATA_SHA):
        raise RuntimeError("pinned source, installed hook, or v7 data changed")
    old = [item for item in entries(source)
           if item.name == "GCFIXB" and item.status == 255 and item.length == 4096]
    hooks = [item for item in entries(installed)
             if item.name == "GCFIXD" and item.status == 255 and item.length == 12288]
    if len(entries(source)) != 14 or len(old) != 1 or len(hooks) != 1:
        raise RuntimeError("source and installed Archive chains differ")
    old, hook = old[0], hooks[0]
    free = old.data - 44
    start = free - 12288
    post_hook_free = start - 44
    if (start != hook.data or free != hook.header or
            source[16 + start:16 + free + 44] != b"\xff" * 12332):
        raise RuntimeError("new resident record target is not fully erased")
    candidate = output / "candidate"
    candidate.mkdir()
    patched_data = bytearray(installed[16 + hook.data:16 + hook.header])
    header = installed[16 + hook.header:16 + hook.header + 44]
    wrapper, _ = compile_payload(ROOT / "payload/archive_restore_home_wrapper.c",
                                 output / "home-wrapper",
                                 (f"EVO_RESTORE_ENTRY=0x{RUNNER_RAM + 1:08x}u",))
    if len(wrapper) > 92 or len(wrapper) % 4:
        raise RuntimeError("Home wrapper exceeds resident copy slot")
    patched_data[HOOK_WRAPPER_OFFSET:HOOK_WRAPPER_OFFSET + 92] = \
        wrapper + b"\xff" * (92 - len(wrapper))
    prefix = (start, 8192, fnv1a(patched_data[:8192]))
    keys = tuple((item.header, fnv1a(source[16 + item.header:16 + item.header + 44]))
                 for item in entries(source)
                 if item.name in ("APPIMG", "EVCAPP", "ICOAPP") and item.status == 255)
    if len(keys) != 3:
        raise RuntimeError("three active prior App headers are required")
    client = load_client()

    def one_stage(folder: Path, address: int) -> Path:
        folder.mkdir()
        item = make_stage(folder, 0, "rebased-data", address, data[:256],
                          preflight=(address, 12332, fnv1a(b"\xff" * 12332)),
                          required_headers=keys, required_spans=(prefix,))
        return Path(item["program"])

    provisional = one_stage(output / "provisional", post_hook_free - 16384)
    provisional_source = stage_source(payload(provisional))
    record_length = len(client.build_appvar(NAME, provisional_source.decode("ascii"))) + 8
    padded = (record_length + 3) & ~3
    later_free = post_hook_free - padded - 44
    rebased_start = later_free - 12288
    bound = one_stage(output / "rebased", rebased_start)
    native = payload(bound)
    archived = stage_source(native)
    if len(client.build_appvar(NAME, archived.decode("ascii"))) + 8 != record_length:
        raise RuntimeError("GD00 Archive record length is not stable")
    ascii_words = struct.unpack("<2I", NAME.encode("ascii").ljust(8, b"\0"))
    fields = ("WORD0", "WORD1", "WORD2", "WORD3", "ASCII_WORD0", "ASCII_WORD1",
              "NAME_LENGTH", "RECORD_LENGTH", "PAYLOAD_LENGTH", "PAYLOAD_FNV")
    values = (*words(NAME), *ascii_words, len(NAME), record_length,
              len(native), fnv1a(native))
    defines = tuple(f"EVO_STAGE_{key}=0x{value:x}u" for key, value in zip(fields, values))
    decoder, _ = compile_payload(ROOT / "payload/archive_stage_decode_probe.c",
                                 output / "decoder", defines + ("EVO_STAGE_EXECUTE=1",))
    if len(decoder) > 1024 or len(decoder) % 4:
        raise RuntimeError("first-stage decoder exceeds resident slot")
    patched_data[HOOK_RUNNER_OFFSET:12288] = b"\xff" * 4096
    patched_data[HOOK_RUNNER_OFFSET:HOOK_RUNNER_OFFSET + len(decoder)] = decoder
    if fnv1a(patched_data[:8192]) != prefix[2]:
        raise RuntimeError("decoder changed the first-stage hook prefix")
    patched_data = bytes(patched_data)
    (candidate / "GCFIXD.data.bin").write_bytes(patched_data)
    (candidate / "GCFIXD.header.bin").write_bytes(header)
    old_record = source[16 + old.data:16 + old.header + 44]
    old_span = (old.data, len(old_record), fnv1a(old_record))
    stages = []
    for offset in range(0, 12288, 256):
        part = patched_data[offset:offset + 256]
        if part == b"\xff" * 256:
            continue
        preflight = ((start + 256, 12332 - 256,
                      fnv1a(b"\xff" * (12332 - 256))) if offset == 0 else
                     (start, offset, fnv1a(patched_data[:offset])))
        stages.append(make_stage(candidate, offset // 256, "data", start + offset,
                                 part, preflight=preflight,
                                 required_headers=keys, required_spans=(old_span,)))
    stages.append(make_stage(candidate, 48, "header-tail", free + 4, header[4:],
                             preflight=(start, 12288, fnv1a(patched_data)),
                             required_headers=keys, required_spans=(old_span,)))
    stages.append(make_stage(candidate, 49, "header-magic", free, header[:4],
                             preflight=(start, 12332,
                                        fnv1a(patched_data + b"\xff" * 4 + header[4:])),
                             required_headers=keys, required_spans=(old_span,)))
    layout = Layout(free_header=free, old_header=old.header,
                    old_record_fnv=fnv1a(old_record), required_headers=keys,
                    old_name="GCFIXB", new_name="GCFIXD")
    retire = retire_source(start, fnv1a(patched_data), layout,
                           new_data_size=12288,
                           extra_required_spans=((start, 12332,
                                                  fnv1a(patched_data + header)),))
    erased_header = f"0x{fnv1a(b'\xff' * 44):08x}"
    if retire.count(erased_header) != 1:
        raise RuntimeError("retirement header guard changed")
    retire = retire.replace(erased_header, f"0x{fnv1a(header):08x}")
    retire_source_path = candidate / "stage-50-retire.S"
    retire_program = candidate / "stage-50-retire.py"
    retire_source_path.write_text(retire, encoding="utf-8")
    run(candidate / "stage-50-retire-build.txt", "python",
        str(ROOT / "tools/build.py"), str(retire_source_path), "--output", str(retire_program))
    stages.append({"index": 50, "label": "retire-old-GCFIXB",
                   "target_vma": f"0x{old.header + 4:08x}", "bytes": 1,
                   "program": str(retire_program),
                   "program_sha256": digest(retire_program.read_bytes())})
    manifest = {"source_flash_sha256": SOURCE_SHA,
                "source_record_fnv": f"0x{fnv1a(old_record):08x}",
                "target_name": "GCFIXD", "target_data_vma": start,
                "target_header_vma": free,
                "target_data_sha256": digest(patched_data),
                "target_header_sha256": digest(header),
                "stages": stages,
                "scope": "source-built guarded guest bootstrap; no physical mode"}
    repairable_data_stages(candidate, manifest)
    repairable_retirement(candidate, manifest)
    repairable_magic_stage(candidate, manifest)
    (candidate / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    valid = output / "GD00.8py2"
    valid.write_bytes(archived_wrapper(client, NAME, archived))
    damaged = bytearray(archived)
    nibble = archived.index(b"PAYLOAD = b'\\x") + len(b"PAYLOAD = b'\\x")
    damaged[nibble] = ord("f") if damaged[nibble] != ord("f") else ord("e")
    bad = output / "GD00-damaged.8py2"
    bad.write_bytes(archived_wrapper(client, NAME, bytes(damaged)))
    info = {"stage_count": len(stages), "first_stage_target": f"0x{start:08x}",
            "source_record_count": len(entries(source)),
            "hook_data_sha256": digest(patched_data),
            "GD00_record_length": record_length,
            "GD00_data_vma": f"0x{post_hook_free - padded:08x}",
            "after_GD00_free_vma": f"0x{later_free:08x}",
            "rebased_GD00_target_vma": f"0x{rebased_start:08x}",
            "decoder_bytes": len(decoder), "wrapper_bytes": len(wrapper)}
    (output / "candidate-info.json").write_text(json.dumps(info, indent=2) + "\n")
    return candidate, valid, bad, info


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-transferable-early-hook-", dir=ROOT / ".build"))
    candidate, valid, bad, info = build_candidate(output)
    guest = subprocess.run(
        ("python", str(ROOT / "tools/validate_guest_resident_upgrade.py"),
         "--source-flash", str(SOURCE), "--stage-dir", str(candidate)),
        cwd=ROOT, capture_output=True, text=True, timeout=900)
    (output / "guest-install.txt").write_text(guest.stdout + guest.stderr)
    if guest.returncode:
        raise RuntimeError("guarded guest bootstrap failed; see guest-install.txt")
    installed = Path(json.loads(guest.stdout)["output"]) / "working.flash"
    installed_image = installed.read_bytes()
    original = SOURCE.read_bytes()
    hook = [item for item in entries(installed_image)
            if item.name == "GCFIXD" and item.status == 255]
    old = [item for item in entries(installed_image)
           if item.name == "GCFIXB" and item.status == 0]
    if (len(entries(installed_image)) != 15 or len(hook) != 1 or len(old) != 1 or
            digest(installed_image[16 + hook[0].data:16 + hook[0].header]) !=
            info["hook_data_sha256"] or installed_image[SIGNED] != original[SIGNED]):
        raise RuntimeError("guest-installed early hook differs from source-built package")
    target = int(info["rebased_GD00_target_vma"], 16)
    expected = DATA.read_bytes()[:256]
    cases = {}
    for label, wrapper in (("valid", valid), ("damaged", bad)):
        flash = output / f"{label}.flash"
        flash.write_bytes(installed_image)
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(wrapper), NAME, str(sent), "--native-file")
        before = flash.read_bytes()
        stage = [item for item in entries(before)
                 if item.name == NAME and item.status == 255]
        if (len(entries(before)) != 16 or len(stage) != 1 or
                stage[0].length != info["GD00_record_length"] or
                stage[0].data - 44 != int(info["after_GD00_free_vma"], 16) or
                before[16 + target:16 + target + 12332] != b"\xff" * 12332):
            raise RuntimeError(f"{label}: archived stage or target layout differs")
        prior_active = active_records(before)
        after, home = reset_ram(output, label, flash, sent, bundle, cli)
        marker = int.from_bytes(read_ram(cli, bundle, flash, home,
                                         {"marker": (0x2014065c, 4)})["marker"], "little")
        changed = [i - 16 for i, (a, b) in enumerate(zip(before, after))
                   if a != b and 0x380000 <= i - 16 < 0x1000000]
        if (after[SIGNED] != before[SIGNED] or active_records(after) != prior_active or
                len(entries(after)) != 16):
            raise RuntimeError(f"{label}: active Archive or signed region changed")
        if label == "valid":
            if (marker != 0x55 or not changed or
                    any(not target <= address < target + 256 for address in changed) or
                    after[16 + target:16 + target + 256] != expected):
                raise RuntimeError("guest-installed early hook did not execute GD00")
        elif marker != 0x67 or changed or after[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError("damaged GD00 was not refused without persistent write")
        cases[label] = {"marker": f"0x{marker:08x}",
                        "persistent_bytes_changed": len(changed),
                        "home_screen_sha256": HOME_SHA256}
    summary = {**info, "installed_flash_sha256": digest(installed_image),
               "guest_installed_hook": True, "after_stage_record_count": 16,
               "cases": cases,
               "signed_and_active_archive_preserved": True,
               "scope": "host-driven guest bootstrap and guest Reset RAM; not one-click or hardware",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
