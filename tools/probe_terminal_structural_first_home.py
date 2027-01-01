"""Host-seeded, read-only first-Home structural probe on disposable OS 7.1.

This is deliberately weaker than EVJRNL2 authentication. The callback checks
record structure and staged C FNV, but does not recompute the journal binding
digest or SHA-256 slot tokens. No flash writer is included.
"""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_combined_checkpoint_journal import (_build_record, _token,
                                               binding, build_record, read)
from build_combined_hook_stages import build as build_stages
from build_segmented_app_installer import fnv1a
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from probe_launcher_capacity import read_ram
from probe_terminal_distinct_fallback import cold, reset_ram
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import os_record
from validate_combined_journal_first_guest import immutable_layout
from validate_terminal_fallback_guest_install import candidate
from plan_fallback_combined_v2 import insert_record


E_EXTENSION = 6912
WRAPPER_OFFSET = 4552
WRAPPER_BYTES = 92
MARKER = 0x2014065c
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def planned(output: Path) -> tuple[bytes, dict, list[tuple[int, bytes]]]:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source differs")
    e_data, e_head, _ = candidate(source, output)
    c_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    c_head = (HOOK / "GCFIXC.header.bin").read_bytes()
    verifier, _ = compile_payload(
        ROOT / "payload/archive_terminal_structural_verifier.c",
        output / "verifier", (f"EVO_C_TAIL_FNV={fnv1a(c_head[4:])}u",
                               f"EVO_C_DATA_FNV={fnv1a(c_data)}u"))
    wrapper, _ = compile_payload(
        ROOT / "payload/archive_terminal_structural_wrapper.S",
        output / "wrapper")
    if (len(verifier) > 1024 or len(wrapper) > WRAPPER_BYTES or
            e_data[E_EXTENSION:E_EXTENSION + 1024] != b"\xff" * 1024):
        raise RuntimeError("read-only callback exceeds erased E slots")
    e_data = bytearray(e_data)
    e_data[E_EXTENSION:E_EXTENSION + len(verifier)] = verifier
    e_data[WRAPPER_OFFSET:WRAPPER_OFFSET + WRAPPER_BYTES] = wrapper.ljust(
        WRAPPER_BYTES, b"\xff")
    with_e, e_start, e_header = insert_record(source, bytes(e_data), e_head)
    blank_inner, blank_head = _build_record(b"\xff" * 32, 43)
    blank_inner = bytearray(blank_inner)
    blank_inner[48:52] = b"\xff" * 4
    provisional_data, provisional_head = os_record(bytes(blank_inner), blank_head)
    provisional, journal_data, journal_head = insert_record(
        with_e, provisional_data, provisional_head)
    layout = immutable_layout(provisional, journal_data)
    preliminary = build_stages(output / "preliminary", provisional,
                               c_data, c_head, layout)
    digest, targets = binding(preliminary, c_data, c_head)
    final_inner, model_head = build_record(preliminary, c_data, c_head)
    final_data, final_head = os_record(final_inner, model_head)
    if final_head != provisional_head or final_inner[16:48] != digest:
        raise RuntimeError("journal finalization differs")
    image = bytearray(provisional)
    image[16 + journal_data:16 + journal_head] = final_data
    layout = replace(layout, source_sha256=sha(image))
    manifest = build_stages(output / "stages", bytes(image), c_data, c_head,
                            layout)
    rebound, final_targets = binding(manifest, c_data, c_head)
    if rebound != digest or final_targets != targets:
        raise RuntimeError("journal binding changed after finalization")
    if not (journal_head + 44 == e_start and
            int(manifest["new_header_vma"], 16) + 44 == journal_data):
        raise RuntimeError("E/journal/C placement differs")
    preterminal = bytearray(image)
    for address, part in targets[:-1]:
        preterminal[16 + address:16 + address + len(part)] = part
    for index in range(len(targets)):
        slot = journal_data + 36 + 64 + index * 8
        preterminal[16 + slot:16 + slot + 8] = _token(digest, index)
    current_inner = preterminal[16 + journal_data + 36:16 + journal_data + 36 + 1024]
    current_head = preterminal[16 + journal_head:16 + journal_head + 44]
    if current_head != final_head:
        raise RuntimeError("OS journal header differs")
    progress = read(current_inner, model_head, manifest, c_data, c_head)
    if progress.pending != "terminal-intent" or progress.completed != 42:
        raise RuntimeError("host-seeded terminal intent differs")
    if (preterminal[PERSISTENT] == source[PERSISTENT] or
            preterminal[SIGNED] != source[SIGNED]):
        raise RuntimeError("persistent fixture or signed image differs")
    geometry = {"e_data": e_start, "e_header": e_header,
                "journal_data": journal_data, "journal_header": journal_head,
                "c_header": int(manifest["new_header_vma"], 16),
                "old_header": int(manifest["layout"]["old_header"], 16),
                "verifier_bytes": len(verifier), "wrapper_bytes": len(wrapper),
                "digest": digest.hex(), "manifest": manifest,
                "source_sha256": sha(source)}
    return bytes(preterminal), geometry, targets


def run_case(output: Path, label: str, image: bytes, cli: Path, bundle: Path,
             *, with_reset: bool = False) -> dict:
    result = cold(output, label, image, cli, bundle)
    if result["guest_resets"]:
        result["marker"] = None
        return result
    ram = read_ram(cli, bundle, output / f"{label}.flash",
                   output / f"{label}.state", {"marker": (MARKER, 4)})
    result["marker"] = int.from_bytes(ram["marker"], "little")
    if with_reset:
        result["reset_ram"] = reset_ram(output, label, image, cli, bundle)
        ram = read_ram(cli, bundle, output / f"{label}.flash",
                       output / f"{label}-home.state", {"marker": (MARKER, 4)})
        result["reset_ram"]["marker"] = int.from_bytes(ram["marker"], "little")
    if output.joinpath(f"{label}.flash").read_bytes()[SIGNED] != image[SIGNED]:
        raise RuntimeError(f"{label}: signed image changed")
    return result


def main() -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    if not cli.is_file():
        raise RuntimeError("OS 7.1 emulator CLI unavailable")
    output = Path(tempfile.mkdtemp(prefix="terminal-structural-first-home-",
                                   dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    valid, geometry, targets = planned(output)
    (output / "host-seeded-preterminal.flash").write_bytes(valid)
    journal = geometry["journal_data"] + 36
    bad_prefix = bytearray(valid)
    bad_prefix[16 + journal + 48] ^= 1
    bad_slot = bytearray(valid)
    bad_slot[16 + journal + 64 + 4 * 8:16 + journal + 64 + 4 * 8 + 8] = b"\xff" * 8
    bad_data = bytearray(valid)
    bad_data[16 + int(geometry["manifest"]["new_data_vma"], 16) + 120] ^= 1
    duplicate = bytearray(valid)
    evrst = next(r for r in entries(valid) if r.name == "EVRST")
    duplicate[16 + evrst.header + 24:16 + evrst.header + 28] = (12).to_bytes(4, "little")
    duplicate[16 + evrst.header + 28:16 + evrst.header + 44] = (
        b"\x04\xe8\x15\xe8\x09\xe8\x0e\xe8\x14\xe8\x11\xe8" + b"\0" * 4)
    if len([r for r in entries(duplicate) if r.name == "EVJOUR"]) != 2:
        raise RuntimeError("duplicate journal control differs")
    moved = bytearray(valid)
    old_journal_head = geometry["journal_header"]
    new_journal_head = geometry["c_header"]
    new_journal_data = new_journal_head - 1064
    c_data_start = int(geometry["manifest"]["new_data_vma"], 16)
    original_journal = valid[16 + geometry["journal_data"]:16 + old_journal_head + 44]
    moved[16 + c_data_start:16 + new_journal_head + 44] = b"\xff" * (
        new_journal_head + 44 - c_data_start)
    moved[16 + new_journal_data:16 + new_journal_head + 44] = original_journal
    moved[16 + old_journal_head + 4] = 0
    moved[16 + old_journal_head + 38:16 + old_journal_head + 40] = (
        0xe817).to_bytes(2, "little")  # Rename retired source EVJOUR -> EVJOUX.
    if (len([r for r in entries(moved) if r.name == "EVJOUR" and r.status == 255]) != 1 or
            next(r for r in entries(moved) if r.name == "EVJOUR").header != new_journal_head):
        raise RuntimeError("moved journal control differs")
    bad_token = bytearray(valid)
    bad_token[16 + journal + 64 + 5 * 8] ^= 1
    cases = {}
    for label, image, reset in (("valid", valid, True),
                                ("bad-prefix", bytes(bad_prefix), False),
                                ("bad-slot", bytes(bad_slot), False),
                                ("bad-c-data", bytes(bad_data), False),
                                ("duplicate-name", bytes(duplicate), False),
                                ("moved-journal", bytes(moved), False),
                                ("bad-token-limit", bytes(bad_token), False)):
        cases[label] = run_case(output, label, image, cli, bundle,
                                with_reset=reset)
    expected = {"valid": 0xee, "bad-prefix": 0xda, "bad-slot": 0xdc,
                "bad-c-data": 0xde, "duplicate-name": None,
                "moved-journal": 0xdf, "bad-token-limit": 0xee}
    if ({key: row["marker"] for key, row in cases.items()} != expected or
            cases["valid"]["reset_ram"]["marker"] != 0xee or
            cases["duplicate-name"]["guest_resets"] != 2 or
            any(row["guest_resets"] for key, row in cases.items()
                if key != "duplicate-name")):
        raise RuntimeError("read-only structural first-Home markers differ")
    report = {"scope": "host-seeded read-only structural probe; no binding/SHA token authentication or magic write",
              "output": str(output),
              "geometry": {key: value for key, value in geometry.items()
                           if key != "manifest"},
              "targets": len(targets), "cases": cases,
              "signed_images_unchanged": True}
    (output / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    main()
