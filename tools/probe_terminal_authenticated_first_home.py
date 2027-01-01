"""Host-seeded, read-only EVJRNL2 first-Home verifier on a larger GCFIXE.

The 32 KiB E geometry is experimental and separate from the current 12 KiB
guest-install package. This script never writes flash from guest code.
"""

from __future__ import annotations

from dataclasses import replace
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile
import zlib

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_combined_checkpoint_journal import (_build_record, _token, binding,
                                               build_record, read)
from build_combined_hook_stages import build as build_stages
from build_segmented_app_installer import fnv1a
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from plan_fallback_combined_v2 import insert_record
from probe_launcher_capacity import read_ram
from probe_terminal_distinct_fallback import cold, reset_ram
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import os_record
from validate_combined_journal_first_guest import immutable_layout
from validate_evop_home18_persistent_guest import guest_run
from validate_resident_stage_gc import active_hashes
from validate_terminal_fallback_guest_install import GC_KEYS, candidate


E_BYTES = 32768
TEMPLATE_AT = 12288
TABLE_AT = 20800
K_AT = 21440
C_SHA_AT = 21700
C_TAIL_AT = 21732
VERIFIER_AT = 22000
WRAPPER_AT = 4552
WRAPPER_BYTES = 112
ACTIVATION_WRAPPER = ROOT / "payload/archive_terminal_authenticated_activate_wrapper.S"
ACTIVATION_COPY_WORDS = 28
MARKER = 0x2014065c
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SHA_K = (
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5,
    0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
    0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
    0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
    0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
    0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3,
    0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5,
    0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
)


def canonical(manifest: dict, c_data: bytes, c_head: bytes) -> tuple[bytes, bytes]:
    digest, wanted = binding(manifest, c_data, c_head)
    stages = [{"index": row["index"], "label": row["label"],
               "target_vma": address, "bytes": len(part),
               "content_sha256": sha(part)}
              for row, (address, part) in zip(manifest["stages"], wanted)]
    raw = {"format": "EVJOUR-binding-v2",
           "new_data_vma": int(manifest["new_data_vma"], 16),
           "new_header_vma": int(manifest["new_header_vma"], 16),
           "old_record_vma": int(manifest["old_record_vma"], 16),
           "layout": manifest["layout"],
           "hook_data_sha256": sha(c_data),
           "hook_header_sha256": sha(c_head), "stages": stages}
    stream = json.dumps(raw, sort_keys=True, separators=(",", ":")).encode()
    if hashlib.sha256(stream).digest() != digest:
        raise RuntimeError("canonical stream differs from EVJRNL2 binding()")
    return stream, digest


def template_and_table(manifest: dict, c_data: bytes, c_head: bytes,
                       e_start: int) -> tuple[bytes, int, bytes]:
    stream, _ = canonical(manifest, c_data, c_head)
    layout = manifest["layout"]
    e_spans = [row for row in layout["required_spans"]
               if int(row[0], 16) == e_start and row[1] == E_BYTES]
    if len(e_spans) != 1:
        raise RuntimeError("E binding span differs")
    digits = e_spans[0][2][2:].encode()
    if len(digits) != 8 or stream.count(digits) != 1:
        raise RuntimeError("E FNV digits are not unique in canonical stream")
    at = stream.index(digits)
    template = stream[:at] + b"00000000" + stream[at + 8:]
    guards = []
    for address, fingerprint in layout["required_headers"]:
        guards.append((int(address, 16), 44, int(fingerprint, 16)))
    for address, size, fingerprint in layout["required_spans"]:
        vma = int(address, 16)
        guards.append((vma, size, 0 if vma == e_start else int(fingerprint, 16)))
    table = b"".join(struct.pack("<III", *row) for row in guards)
    if (TEMPLATE_AT + len(template) > TABLE_AT or
            TABLE_AT + len(table) > K_AT or len(guards) > 64):
        raise RuntimeError("template/guard table exceeds E extension")
    return template, at, table


def prepare(output: Path, wrapper_path: Path | None = None,
            *, wrapper_copy_words: int = 23,
            hook_dir: Path = HOOK) -> tuple[bytes, dict]:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source differs")
    c_data = (hook_dir / "GCFIXC.data.bin").read_bytes()
    c_head = (hook_dir / "GCFIXC.header.bin").read_bytes()
    e_base, e_header, _ = candidate(source, output)
    if len(e_base) != 12288:
        raise RuntimeError("base E geometry differs")
    if wrapper_copy_words not in (23, 28):
        raise ValueError("unsupported first-Home RAM wrapper copy length")
    old_copy = bytes.fromhex("40f21702")
    if e_base.count(old_copy) != 1 or e_base[544:548] != old_copy:
        raise RuntimeError("pinned base E wrapper copy instruction differs")
    wrapper, _ = compile_payload(
        wrapper_path or ROOT / "payload/archive_terminal_authenticated_wrapper.S",
        output / "wrapper")
    if len(wrapper) > WRAPPER_BYTES:
        raise RuntimeError("read-only wrapper exceeds RAM slot")
    e = bytearray(e_base.ljust(E_BYTES, b"\xff"))
    if wrapper_copy_words == 28:
        e[544:548] = bytes.fromhex("40f21c02")
    e[WRAPPER_AT:WRAPPER_AT + WRAPPER_BYTES] = wrapper.ljust(
        WRAPPER_BYTES, b"\xff")
    e_header = bytearray(e_header)
    struct.pack_into("<I", e_header, 16, E_BYTES)

    def provisional(candidate_e: bytes, directory: Path):
        with_e, e_start, e_head = insert_record(source, candidate_e, bytes(e_header))
        blank_inner, blank_head = _build_record(b"\xff" * 32, 43)
        blank_inner = bytearray(blank_inner)
        blank_inner[48:52] = b"\xff" * 4
        journal_data, journal_header = os_record(bytes(blank_inner), blank_head)
        with_j, j_start, j_head = insert_record(with_e, journal_data, journal_header)
        layout = immutable_layout(with_j, j_start)
        manifest = build_stages(directory, with_j, c_data, c_head, layout)
        return with_j, (e_start, e_head, j_start, j_head), manifest

    first, where, first_manifest = provisional(bytes(e), output / "first-stages")
    e_start, e_head, j_start, j_head = where
    template, digits_at, table = template_and_table(first_manifest, c_data, c_head,
                                                     e_start)
    e[TEMPLATE_AT:TEMPLATE_AT + len(template)] = template
    e[TABLE_AT:TABLE_AT + len(table)] = table
    e[K_AT:K_AT + 256] = struct.pack("<64I", *SHA_K)
    e[C_SHA_AT:C_SHA_AT + 32] = hashlib.sha256(c_data).digest()
    e[C_TAIL_AT:C_TAIL_AT + 40] = c_head[4:]
    old_c = [r for r in entries(source) if r.name == "GCFIXC" and r.status == 255]
    if len(old_c) != 1:
        raise RuntimeError("old C identity differs")
    c_new_head = j_start - 44
    verifier, _ = compile_payload(
        ROOT / "payload/archive_terminal_authenticated_verifier.c",
        output / "verifier",
        (f"EVO_TEMPLATE_BYTES={len(template)}", f"EVO_FNV_DIGITS_AT={digits_at}",
         f"EVO_GUARD_COUNT={len(table)//12}", f"EVO_E_HEADER={e_head}",
         f"EVO_J_HEADER={j_head}", f"EVO_OLD_HEADER={old_c[0].header}",
         f"EVO_C_HEADER={c_new_head}"))
    if len(verifier) > E_BYTES - VERIFIER_AT:
        raise RuntimeError("verifier exceeds E extension")
    e[VERIFIER_AT:VERIFIER_AT + len(verifier)] = verifier
    second, second_where, second_manifest = provisional(bytes(e), output / "second-stages")
    if second_where != where:
        raise RuntimeError("final E changed geometry")
    check_template, check_at, check_table = template_and_table(
        second_manifest, c_data, c_head, e_start)
    if (check_template != template or check_at != digits_at or
            check_table != table):
        raise RuntimeError("E-dependent canonical template did not stabilize")
    digest, targets = binding(second_manifest, c_data, c_head)
    inner, inner_head = build_record(second_manifest, c_data, c_head)
    wrapped, wrapped_head = os_record(inner, inner_head)
    image = bytearray(second)
    image[16 + j_start:16 + j_head] = wrapped
    if image[16 + j_head:16 + j_head + 44] != wrapped_head:
        raise RuntimeError("journal OS header changed")
    final_layout = replace(immutable_layout(bytes(image), j_start),
                           source_sha256=sha(image))
    final_manifest = build_stages(output / "final-stages", bytes(image),
                                  c_data, c_head, final_layout)
    final_digest, final_targets = binding(final_manifest, c_data, c_head)
    final_template, final_at, final_table = template_and_table(
        final_manifest, c_data, c_head, e_start)
    if ((final_digest, final_targets) != (digest, targets) or
            (final_template, final_at, final_table) != (template, digits_at, table)):
        raise RuntimeError("finalized EVJRNL2 changed canonical binding")
    seeded = bytearray(image)
    for address, part in targets[:-1]:
        seeded[16 + address:16 + address + len(part)] = part
    for index in range(43):
        slot = j_start + 36 + 64 + index * 8
        seeded[16 + slot:16 + slot + 8] = _token(digest, index)
    progress = read(seeded[16 + j_start + 36:16 + j_start + 36 + 1024],
                    inner_head, final_manifest, c_data, c_head)
    if (progress.completed, progress.pending) != (42, "terminal-intent"):
        raise RuntimeError("host-seeded terminal intent differs")
    if seeded[SIGNED] != source[SIGNED]:
        raise RuntimeError("signed image changed")
    info = {"e_data": e_start, "e_header": e_head, "e_bytes": E_BYTES,
            "journal_data": j_start, "journal_header": j_head,
            "c_header": c_new_head, "c_data": c_new_head - len(c_data),
            "old_header": old_c[0].header,
            "template_bytes": len(template), "template_digits_at": digits_at,
            "guard_count": len(table)//12, "verifier_bytes": len(verifier),
            "wrapper_bytes": len(wrapper), "digest": digest.hex()}
    return bytes(seeded), info


def prepare_activation(output: Path, *, hook_dir: Path = HOOK) -> tuple[bytes, dict]:
    """Bind E and EVJRNL2 to the first-Home writer; never reuse read-only E."""
    return prepare(output, ACTIVATION_WRAPPER,
                   wrapper_copy_words=ACTIVATION_COPY_WORDS, hook_dir=hook_dir)


def run_case(output: Path, label: str, image: bytes, cli: Path, bundle: Path,
             *, with_reset: bool = False) -> dict:
    case = cold(output, label, image, cli, bundle)
    if case["guest_resets"]:
        case["marker"] = None
        return case
    raw = read_ram(cli, bundle, output / f"{label}.flash",
                   output / f"{label}.state", {"marker": (MARKER, 4)})
    case["marker"] = int.from_bytes(raw["marker"], "little")
    if with_reset:
        case["reset_ram"] = reset_ram(output, label, image, cli, bundle)
        raw = read_ram(cli, bundle, output / f"{label}.flash",
                       output / f"{label}-home.state", {"marker": (MARKER, 4)})
        case["reset_ram"]["marker"] = int.from_bytes(raw["marker"], "little")
    return case


def main() -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    if not cli.is_file():
        raise RuntimeError("OS 7.1 emulator CLI unavailable")
    output = Path(tempfile.mkdtemp(prefix="terminal-auth-first-home-",
                                   dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    valid, info = prepare(output)
    (output / "host-seeded-preterminal.flash").write_bytes(valid)
    journal = info["journal_data"] + 36
    bad_token = bytearray(valid)
    bad_token[16 + journal + 64 + 5 * 8] ^= 1
    bad_binding = bytearray(valid)
    bad_binding[16 + journal + 16] ^= 1
    crc = zlib.crc32(bad_binding[16 + journal:16 + journal + 48])
    struct.pack_into("<I", bad_binding, 16 + journal + 48, crc)
    bad_e = bytearray(valid)
    bad_e[16 + info["e_data"] + 11100] = 0xfe
    bad_c = bytearray(valid)
    bad_c[16 + info["c_data"] + 120] ^= 1
    duplicate = bytearray(valid)
    evrst = next(r for r in entries(valid) if r.name == "EVRST")
    duplicate[16 + evrst.header + 24:16 + evrst.header + 28] = (12).to_bytes(4, "little")
    duplicate[16 + evrst.header + 28:16 + evrst.header + 44] = (
        bytes.fromhex("04e815e809e80ee814e811e8") + b"\0" * 4)
    if len([r for r in entries(duplicate) if r.name == "EVJOUR"]) != 2:
        raise RuntimeError("duplicate journal control differs")
    moved = bytearray(valid)
    new_journal_head = info["c_header"]
    new_journal_data = new_journal_head - 1064
    original_journal = valid[16 + info["journal_data"]:16 + info["journal_header"] + 44]
    moved[16 + info["c_data"]:16 + new_journal_head + 44] = b"\xff" * (
        new_journal_head + 44 - info["c_data"])
    moved[16 + new_journal_data:16 + new_journal_head + 44] = original_journal
    moved[16 + info["journal_header"] + 4] = 0
    moved[16 + info["journal_header"] + 38:16 + info["journal_header"] + 40] = (
        0xe817).to_bytes(2, "little")  # Retired source EVJOUR -> EVJOUX.
    active_moved = [r for r in entries(moved) if r.name == "EVJOUR" and r.status == 255]
    if len(active_moved) != 1 or active_moved[0].header != new_journal_head:
        raise RuntimeError("relocated journal control differs")
    cases = {}
    for label, image, reset in (("valid", valid, True),
                                ("bad-token", bytes(bad_token), False),
                                ("bad-binding", bytes(bad_binding), False),
                                ("changed-e", bytes(bad_e), False),
                                ("changed-c", bytes(bad_c), False),
                                ("moved-journal", bytes(moved), False),
                                ("duplicate-name", bytes(duplicate), False)):
        cases[label] = run_case(output, label, image, cli, bundle,
                                with_reset=reset)
    expected = {"valid": 0xef, "bad-token": 0xb5,
                "bad-binding": 0xb4, "changed-e": 0xb4,
                "changed-c": 0xb3, "moved-journal": 0xb2,
                "duplicate-name": None}
    if ({name: case["marker"] for name, case in cases.items()} != expected or
            cases["valid"]["reset_ram"]["marker"] != 0xef or
            cases["duplicate-name"]["guest_resets"] != 2 or
            any(case["guest_resets"] for name, case in cases.items()
                if name != "duplicate-name")):
        raise RuntimeError("authenticated first-Home controls differ")
    gc_flash = output / "gc-working.flash"
    shutil.copyfile(output / "host-seeded-preterminal.flash", gc_flash)
    before_active = active_hashes(valid)
    home, _ = guest_run(output, "gc-cold", cli, bundle, gc_flash)
    menu, menu_screen = guest_run(output, "gc-menu", cli, bundle, gc_flash,
                                   home, keys=GC_KEYS, cycles=2400000000)
    _, done_screen = guest_run(output, "gc-done", cli, bundle, gc_flash,
                               menu, keys="down enter wait=1000",
                               cycles=1000000000)
    compacted = gc_flash.read_bytes()
    if active_hashes(compacted) != before_active or compacted[SIGNED] != valid[SIGNED]:
        raise RuntimeError("GC changed an active Archive record or signed image")
    post_gc = run_case(output, "post-gc", compacted, cli, bundle)
    if post_gc["guest_resets"] != 0 or post_gc["marker"] != 0xb2:
        raise RuntimeError("post-GC verifier did not refuse compacted terminal gap")
    result = {"scope": "host-seeded 32 KiB E, read-only authenticated first-Home emulator probe",
              "output": str(output), "geometry": info, "cases": cases,
              "gc": {"menu_screen_sha256": sha(menu_screen.read_bytes()),
                     "done_screen_sha256": sha(done_screen.read_bytes()),
                     "active_archive_payloads_unchanged": True,
                     "post_gc": post_gc},
              "signed_unchanged": all((output / f"{label}.flash").read_bytes()[SIGNED] ==
                                      image[SIGNED] for label, image, _ in
                                      (("valid", valid, True), ("bad-token", bytes(bad_token), False),
                                       ("bad-binding", bytes(bad_binding), False),
                                       ("changed-e", bytes(bad_e), False),
                                       ("changed-c", bytes(bad_c), False),
                                       ("moved-journal", bytes(moved), False),
                                       ("duplicate-name", bytes(duplicate), False)))}
    if not result["signed_unchanged"]:
        raise RuntimeError("signed image changed")
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
