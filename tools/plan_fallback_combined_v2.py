"""Plan a distinct GCFIXE, EVJRNL2, and replacement GCFIXC in fresh Archive.

This produces a host-only layout and guarded stage programs. No guest program
is run, no hardware port is opened, and no existing trial image is changed.
"""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_combined_checkpoint_journal import _build_record, binding, build_record
from build_combined_hook_stages import build as build_stages
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import INNER_AT, os_record
from validate_combined_journal_first_guest import immutable_layout
from validate_terminal_fallback_guest_install import candidate


SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def insert_record(source: bytes, data: bytes, header: bytes) -> tuple[bytes, int, int]:
    free = entries(source)[-1].data - 44
    start = free - len(data)
    if (start % 4 or free % 4 or len(header) != 44 or
            source[16 + start:16 + free + 44] != b"\xff" * (len(data) + 44)):
        raise RuntimeError("new Archive record target is occupied or unaligned")
    image = bytearray(source)
    image[16 + start:16 + free + 44] = data + header
    return bytes(image), start, free


def main(hook_dir: Path = HOOK) -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source flash differs")
    output = Path(tempfile.mkdtemp(prefix="fallback-combined-v2-plan-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    e_data, e_header, where = candidate(source, output)
    with_e, e_start, e_head = insert_record(source, e_data, e_header)
    if (e_start, e_head) != (where["new_e_data"], where["new_e_header"]):
        raise RuntimeError("fallback E geometry differs from candidate")
    hook_data = (hook_dir / "GCFIXC.data.bin").read_bytes()
    hook_header = (hook_dir / "GCFIXC.header.bin").read_bytes()
    (output / "GCFIXC.data.bin").write_bytes(hook_data)
    (output / "GCFIXC.header.bin").write_bytes(hook_header)
    count = sum(hook_data[offset:offset + 256] !=
                b"\xff" * len(hook_data[offset:offset + 256])
                for offset in range(0, len(hook_data), 256)) + 3
    if count != 43:
        raise RuntimeError("combined stage count differs")
    blank_inner, blank_head = _build_record(b"\xff" * 32, count)
    blank_inner = bytearray(blank_inner)
    blank_inner[48:52] = b"\xff" * 4
    provisional_data, provisional_head = os_record(bytes(blank_inner), blank_head)
    with_provisional, journal_data, journal_head = insert_record(
        with_e, provisional_data, provisional_head)
    layout = immutable_layout(with_provisional, journal_data)
    preliminary = build_stages(output / "preliminary", with_provisional,
                               hook_data, hook_header, layout)
    digest, targets = binding(preliminary, hook_data, hook_header)
    final_inner, final_model_head = build_record(preliminary, hook_data, hook_header)
    journal_bytes, final_journal_head = os_record(final_inner, final_model_head)
    if (final_journal_head != provisional_head or
            final_inner[16:48] != digest or
            len(journal_bytes) != len(provisional_data)):
        raise RuntimeError("two-pass journal identity differs")
    with_final = bytearray(with_provisional)
    with_final[16 + journal_data:16 + journal_head] = journal_bytes
    with_final = bytes(with_final)
    final_layout = replace(layout, source_sha256=sha(with_final))
    manifest = build_stages(output / "stages", with_final,
                            hook_data, hook_header, final_layout)
    rebound, final_targets = binding(manifest, hook_data, hook_header)
    if (rebound != digest or final_targets != targets or
            [(r["target_vma"], r["program_sha256"]) for r in manifest["stages"]] !=
            [(r["target_vma"], r["program_sha256"]) for r in preliminary["stages"]]):
        raise RuntimeError("finalized journal changed stage binding or executables")
    c_start = int(manifest["new_data_vma"], 16)
    c_head = int(manifest["new_header_vma"], 16)
    if not (c_head + 44 == journal_data and
            journal_head + 44 == e_start and
            e_head + 44 == entries(source)[-1].data and
            c_start < c_head < journal_data < journal_head < e_start < e_head):
        raise RuntimeError("distinct fallback, journal, and new hook overlap")
    protected = {(int(address, 16), size)
                 for address, size, _ in manifest["layout"]["required_spans"]}
    if (e_start, len(e_data)) not in protected:
        raise RuntimeError("fallback payload is absent from stage guards")
    old_c = [entry for entry in entries(source)
             if entry.name == "GCFIXC" and entry.status == 255]
    if (len(old_c) != 1 or with_final[SIGNED] != source[SIGNED] or
            len([entry for entry in entries(with_final)
                 if entry.name == "GCFIXE" and entry.status == 255]) != 1 or
            len([entry for entry in entries(with_final)
                 if entry.name == "EVJOUR" and entry.status == 255]) != 1):
        raise RuntimeError("planned source loses signed image or active records")
    (output / "planned-source.flash").write_bytes(with_final)
    result = {"scope": "host-only fallback E plus EVJRNL2 plus replacement C plan",
              "output": str(output), "pinned_source_sha256": SOURCE_SHA256,
              "planned_source_sha256": sha(with_final),
              "hook_source": str(hook_dir),
              "hook_data_sha256": sha(hook_data),
              "hook_header_sha256": sha(hook_header),
              "fallback_e": {"data": e_start, "header": e_head,
                             "length": len(e_data), "data_sha256": sha(e_data)},
              "journal": {"data": journal_data, "header": journal_head,
                          "length": len(journal_bytes), "digest": digest.hex()},
              "replacement_c": {"data": c_start, "header": c_head,
                                "length": len(hook_data)},
              "stage_count": len(targets),
              "all_e_payload_bytes_guarded": True,
              "no_target_overlap": True, "signed_unchanged": True,
              "guest_execution": "none"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hook-dir", type=Path, default=HOOK)
    main(parser.parse_args().hook_dir)
