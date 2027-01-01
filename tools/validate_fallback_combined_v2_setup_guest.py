"""Guest-install distinct E and EVJRNL2 before a replacement C trial.

The host plan supplies positions and binding. Every Archive byte added here is
written by a guarded emulator guest program on a fresh copy of pinned source.
No physical calculator or sibling emulator source is changed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_combined_checkpoint_journal import _build_record, build_record
from build_segmented_app_installer import fnv1a, make_stage
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import (INNER_AT, build_writer,
                                                      os_record)
from validate_combined_journal_first_guest import guest_stage, immutable_layout
from validate_combined_journal_two_stage_resume_guest import PERSISTENT, SIGNED, expect_one_span
from validate_terminal_fallback_guest_install import stages


DEFAULT_PLAN = ROOT / ".build/fallback-combined-v2-plan-2idhyswl"


def main(plan: Path) -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source flash differs")
    host = json.loads((plan / "summary.json").read_text("utf-8"))
    planned = (plan / "planned-source.flash").read_bytes()
    manifest = json.loads((plan / "stages/manifest.json").read_text("utf-8"))
    hook_dir = plan if (plan / "GCFIXC.data.bin").is_file() else HOOK
    data = (hook_dir / "GCFIXC.data.bin").read_bytes()
    header = (hook_dir / "GCFIXC.header.bin").read_bytes()
    if (host.get("hook_data_sha256", sha(data)) != sha(data) or
            host.get("hook_header_sha256", sha(header)) != sha(header)):
        raise RuntimeError("plan hook artifact fingerprint differs")
    e_data = (plan / "GCFIXE.data.bin").read_bytes()
    e_header = (plan / "GCFIXE.header.bin").read_bytes()
    e = host["fallback_e"]
    j = host["journal"]
    if (host["pinned_source_sha256"] != SOURCE_SHA256 or
            sha(planned) != host["planned_source_sha256"] or
            sha(e_data) != e["data_sha256"] or
            (e["data"], e["header"], e["length"]) !=
            (int(manifest["new_header_vma"], 16) + 44 + j["length"] + 44,
             entries(source)[-1].data - 44, len(e_data)) or
            j["header"] + 44 != e["data"] or
            int(manifest["new_header_vma"], 16) + 44 != j["data"]):
        raise RuntimeError("host plan or source geometry differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="fallback-combined-v2-setup-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    e_rows = stages(output / "e-stages", source, e_data, e_header,
                    {"new_e_data": e["data"], "new_e_header": e["header"]},
                    expected_stages=int(host.get("fallback_stage_count", 13)))
    for row in e_rows:
        before = flash.read_bytes()
        address, size = int(row["target_vma"], 16), row["bytes"]
        if row["label"] == "data":
            wanted = e_data[address - e["data"]:address - e["data"] + size]
        elif row["label"] == "header-tail":
            wanted = e_header[4:]
        else:
            wanted = e_header[:4]
        program = Path(row["program"])
        if sha(program.read_bytes()) != row["program_sha256"]:
            raise RuntimeError("generated fallback stage program differs")
        guest_stage(output, f"E-{row['index']:02d}", before, flash, program,
                    address, wanted, cli, sender, bundle)
        expect_one_span(before, flash.read_bytes(), address, wanted,
                        f"fallback E stage {row['index']}")
        print("FALLBACK", row["index"] + 1, "of", len(e_rows), flush=True)
    with_e = flash.read_bytes()
    expected_e = bytearray(source)
    expected_e[16 + e["data"]:16 + e["header"] + 44] = e_data + e_header
    if (with_e[PERSISTENT] != expected_e[PERSISTENT] or
            len([item for item in entries(with_e)
                 if item.name == "GCFIXE" and item.status == 255]) != 1):
        raise RuntimeError("guest fallback E differs from planned record")
    blank_inner, blank_head = _build_record(b"\xff" * 32, 43)
    blank_inner = bytearray(blank_inner)
    blank_inner[48:52] = b"\xff" * 4
    provisional, provisional_head = os_record(bytes(blank_inner), blank_head)
    if (len(provisional) != j["length"] or
            entries(with_e)[-1].data - 44 != j["header"] or
            with_e[16 + j["data"]:16 + j["header"] + 44] !=
            b"\xff" * (j["length"] + 44)):
        raise RuntimeError("journal append target differs")
    writer = build_writer(output, provisional, provisional_head)
    before = flash.read_bytes()
    sent = output / "JWRITE-sent.state"
    run(output / "JWRITE-send.txt", str(sender), str(bundle), str(flash),
        str(writer), "JWRITE", str(sent))
    if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
        raise RuntimeError("journal transfer changed persistent flash")
    report = run(output / "JWRITE-run.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(sent),
        "--keys", KEYS, "--max-cycles", "650000000",
        "--screenshot", str(output / "JWRITE.png"))
    appended = flash.read_bytes()
    if "resets: 0 " not in report:
        raise RuntimeError("journal append reset")
    expect_one_span(before, appended, j["data"], provisional + provisional_head,
                    "EVJRNL2 provisional append")
    layout = immutable_layout(appended, j["data"])
    final_inner, final_model_head = build_record(manifest, data, header)
    final_data, final_head = os_record(final_inner, final_model_head)
    if (final_head != provisional_head or
            final_data != planned[16 + j["data"]:16 + j["header"]]):
        raise RuntimeError("final journal differs from host plan")
    old_raw = appended[16 + layout.old_data:16 + layout.old_header + 44]
    finalizer_dir = output / "finalizer"
    finalizer_dir.mkdir()
    fin = make_stage(finalizer_dir, 0, "journal-finalize",
                     j["data"] + INNER_AT + 16, final_inner[16:52],
                     required_headers=layout.required_headers,
                     required_spans=((layout.old_data, len(old_raw), fnv1a(old_raw)),
                                     *layout.required_spans))
    guest_stage(output, "JFINAL", appended, flash, Path(fin["program"]),
                j["data"] + INNER_AT + 16, final_inner[16:52], cli, sender, bundle)
    finalized = flash.read_bytes()
    expect_one_span(appended, finalized, j["data"] + INNER_AT + 16,
                    final_inner[16:52], "EVJRNL2 finalize")
    if finalized[PERSISTENT] != planned[PERSISTENT] or finalized[SIGNED] != source[SIGNED]:
        raise RuntimeError("guest setup differs from host planned persistent image")
    result = {"scope": "guest fallback stages plus guest EVJRNL2 append/finalize; emulator only",
              "output": str(output), "host_plan": str(plan),
              "fallback_stages_guest_run": len(e_rows),
              "journal_guest_appended_and_finalized": True,
              "persistent_matches_host_plan": True,
              "signed_unchanged": True,
              "replacement_c_guest_stages": 0}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    main(parser.parse_args().plan)
