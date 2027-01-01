"""Host-plan authenticated 32 KiB E + EVJRNL2 + corrected C on fresh Archive.

No guest program is run. The final hook uses the no-retire-old-E variant;
the authenticated E is rebuilt and rebound to those exact bytes. The default
E wrapper is read-only; --activation selects the magic-writing wrapper.
"""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_combined_checkpoint_journal import binding, build_record
from build_combined_hook_stages import build as build_stages
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from plan_fallback_combined_v2 import insert_record
from probe_terminal_authenticated_first_home import E_BYTES, prepare, prepare_activation
from validate_combined_hook_install_guest import sha
from validate_combined_journal_archive_guest import os_record
from validate_combined_journal_first_guest import immutable_layout


CORRECTED = ROOT / ".build/fallback-c-no-retire-jk45ejrt/hook"
CORRECTED_SHA256 = "6c6b783fd46173ab3814e30c65363053d15c6ad16e2259c9c71fbddda3b35bcf"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def main(hook_dir: Path = CORRECTED, *, activation: bool = False) -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned OS 7.1 source differs")
    c_data = (hook_dir / "GCFIXC.data.bin").read_bytes()
    c_head = (hook_dir / "GCFIXC.header.bin").read_bytes()
    if sha(c_data) != CORRECTED_SHA256 or len(c_data) != 14080 or len(c_head) != 44:
        raise RuntimeError("corrected no-retire C artifact differs")
    prefix = ("terminal-auth32-activation-plan-" if activation else
              "terminal-auth32-corrected-plan-")
    output = Path(tempfile.mkdtemp(prefix=prefix,
                                   dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    candidate_dir = output / "candidate"
    candidate_dir.mkdir()
    seeded, where = (prepare_activation(candidate_dir, hook_dir=hook_dir)
                     if activation else prepare(candidate_dir, hook_dir=hook_dir))
    e_start, e_head = where["e_data"], where["e_header"]
    j_start, j_head = where["journal_data"], where["journal_header"]
    e_data = seeded[16 + e_start:16 + e_head]
    e_header = seeded[16 + e_head:16 + e_head + 44]
    if len(e_data) != E_BYTES or len(e_header) != 44:
        raise RuntimeError("authenticated E geometry differs")
    with_e, actual_e_start, actual_e_head = insert_record(source, e_data, e_header)
    if (actual_e_start, actual_e_head) != (e_start, e_head):
        raise RuntimeError("E placement differs from verifier binding")
    seed_manifest = json.loads((candidate_dir / "final-stages/manifest.json").read_text("utf-8"))
    j_inner, j_model_head = build_record(seed_manifest, c_data, c_head)
    j_data, j_header = os_record(j_inner, j_model_head)
    with_j, actual_j_start, actual_j_head = insert_record(with_e, j_data, j_header)
    if (actual_j_start, actual_j_head) != (j_start, j_head):
        raise RuntimeError("journal placement differs from verifier binding")
    layout = replace(immutable_layout(with_j, j_start), source_sha256=sha(with_j))
    manifest = build_stages(output / "stages", with_j, c_data, c_head, layout)
    digest, targets = binding(manifest, c_data, c_head)
    if (digest.hex() != where["digest"] or len(targets) != 43 or
            sha(with_j) != seed_manifest["source_sha256"] or
            [(r["target_vma"], r["program_sha256"]) for r in manifest["stages"]] !=
            [(r["target_vma"], r["program_sha256"]) for r in seed_manifest["stages"]]):
        raise RuntimeError("rebound stage package differs from authenticated E")
    c_start = int(manifest["new_data_vma"], 16)
    c_header = int(manifest["new_header_vma"], 16)
    protected = {(int(address, 16), size)
                 for address, size, _ in manifest["layout"]["required_spans"]}
    if (c_header + 44 != j_start or j_head + 44 != e_start or
            e_head + 44 != entries(source)[-1].data or
            not c_start < c_header < j_start < j_head < e_start < e_head or
            (e_start, E_BYTES) not in protected or with_j[SIGNED] != source[SIGNED]):
        raise RuntimeError("E, journal, C target, or full-E guard overlaps")
    if (len([r for r in entries(with_j) if r.name == "GCFIXE" and r.status == 255]) != 1 or
            len([r for r in entries(with_j) if r.name == "EVJOUR" and r.status == 255]) != 1):
        raise RuntimeError("planned Archive identity differs")
    (output / "GCFIXE.data.bin").write_bytes(e_data)
    (output / "GCFIXE.header.bin").write_bytes(e_header)
    (output / "GCFIXC.data.bin").write_bytes(c_data)
    (output / "GCFIXC.header.bin").write_bytes(c_head)
    (output / "planned-source.flash").write_bytes(with_j)
    e_stage_count = sum(e_data[i:i + 1024] != b"\xff" * 1024
                        for i in range(0, E_BYTES, 1024)) + 2
    if e_stage_count != 29:
        raise RuntimeError("authenticated E stage count differs")
    result = {"scope": "host-only 32 KiB authenticated E + EVJRNL2 + corrected C plan",
              "output": str(output), "pinned_source_sha256": SOURCE_SHA256,
              "planned_source_sha256": sha(with_j),
              "hook_source": str(hook_dir), "hook_data_sha256": sha(c_data),
              "hook_header_sha256": sha(c_head),
              "fallback_e": {"data": e_start, "header": e_head,
                             "length": E_BYTES, "data_sha256": sha(e_data)},
              "journal": {"data": j_start, "header": j_head,
                          "length": len(j_data), "digest": digest.hex()},
              "replacement_c": {"data": c_start, "header": c_header,
                                "length": len(c_data)},
              "stage_count": len(targets), "fallback_stage_count": e_stage_count,
              "all_e_payload_bytes_guarded": True, "no_target_overlap": True,
              "signed_unchanged": True, "guest_execution": "none",
              "activation": ("authenticated first-Home magic writer"
                             if activation else "read-only E; no magic writer")}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--activation", action="store_true")
    args = parser.parse_args()
    main(activation=args.activation)
