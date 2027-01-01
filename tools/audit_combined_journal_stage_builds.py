"""Compile all 43 guarded stage-plus-journal entries without running stages.

The journal fixture is guest-created on disposable OS 7.1 emulator flash.
This audit only compiles the combined stage programs; it does not execute them
or establish that the retirement and magic stages work on a calculator.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_combined_checkpoint_journal import SLOTS_AT, _token, binding
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_combined_hook_install_guest import HOOK, sha
from validate_combined_journal_archive_guest import INNER_AT
from validate_combined_journal_single_entry_guest import combined_payload
from validate_combined_journal_terminal_guest import setup


DIRECT_SUCCESS = "    movs r0,#85\n    pop {r4,pc}"
RETIRE_SUCCESS = "done_ok:\n    movs r0,#85\n    b done"
WRITER_LABEL = ".align 2\nslot_entry:\n"
MAX_PROGRAM_BYTES = 16384
EXPECTED_ARTIFACT_MANIFEST_SHA256 = "237b6aa87e7f697e109b03a299ab3da50c106b1d9b690c518a18a7aaae47edf9"


def special_payload(output: Path, index: int, stage_source: Path,
                    stage0_source: Path, slot_at: int, token: bytes,
                    journal_header: int, journal_data: int,
                    journal_digest: bytes) -> bytes:
    """Adapt only the success exits of the two nonstandard final stages."""
    source = stage_source.read_text(encoding="utf-8")
    if "slot_entry:" in source:
        raise RuntimeError("original stage already contains slot_entry")
    if index == 41:
        if source.count(RETIRE_SUCCESS) != 1 or source.count(DIRECT_SUCCESS):
            raise RuntimeError("retirement success shape differs")
        patched = source.replace(RETIRE_SUCCESS, "done_ok:\n    b slot_entry")
        restore_stack = "    add sp,#8\n"
    elif index == 42:
        if source.count(DIRECT_SUCCESS) != 3:
            raise RuntimeError("magic success shape differs")
        patched = source.replace(DIRECT_SUCCESS, "    b slot_entry")
        restore_stack = ""
    else:
        raise ValueError("special stage index differs")
    # Reuse the already validated word-at-a-time writer emitted by the
    # one-stage builder. Only its slot address and token differ.
    writer_dir = output / "writer-source"
    writer_dir.mkdir()
    combined_payload(writer_dir, stage0_source, slot_at, token,
                     journal_header, journal_data, journal_digest)
    writer_source = (writer_dir / "single-entry-stage.S").read_text("utf-8")
    if writer_source.count(WRITER_LABEL) != 1:
        raise RuntimeError("shared slot writer label differs")
    writer_tail = writer_source.split(WRITER_LABEL, 1)[1]
    assembly = patched + "\n" + WRITER_LABEL + restore_stack + writer_tail
    asm_path = output / "single-entry-stage.S"
    asm_path.write_text(assembly, encoding="utf-8")
    payload, _ = compile_payload(asm_path, output / "single-entry-build")
    return payload


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source flash differs")
    hook_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    hook_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="journal-combined-build-sweep-",
                                   dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    (output / "EMULATOR_ONLY_DO_NOT_DEPLOY.txt").write_text(
        "All generated COMB programs are emulator prototypes, not calculator "
        "installers. Do not transfer to hardware. Stages 0-40 check their "
        "prior, current, and future journal slots but have not passed a full "
        "guest sequence. Terminal stages 41 and 42 have unsafe ordering gaps "
        "and no Python output.\n",
        encoding="ascii")
    baseline, manifest, journal_data, _, digest, targets = setup(
        output, source, hook_data, hook_header, sender, cli, bundle)
    if len(targets) != 43 or binding(manifest, hook_data, hook_header)[0] != digest:
        raise RuntimeError("43-stage journal binding differs")
    journal, = (item for item in entries(baseline)
                if item.name == "EVJOUR" and item.status == 255)
    loader = (ROOT / "loader/template.py").read_text("utf-8")
    if loader.count("__PAYLOAD_BYTES__") != 1:
        raise RuntimeError("native loader template differs")
    stage0_source = Path(manifest["stages"][0]["source"])
    rows = []
    for index, (row, (address, wanted)) in enumerate(zip(manifest["stages"], targets)):
        if row["index"] != index or int(row["target_vma"], 16) != address or row["bytes"] != len(wanted):
            raise RuntimeError(f"stage {index}: manifest target differs")
        stage_source = Path(row["source"])
        original = stage_source.read_bytes()
        if sha(original) != row["source_sha256"]:
            raise RuntimeError(f"stage {index}: original assembly hash differs")
        slot_at = journal_data + INNER_AT + SLOTS_AT + 8 * index
        if slot_at % 4 or slot_at + 8 > journal.header:
            raise RuntimeError(f"stage {index}: slot escapes journal")
        token = _token(digest, index)
        stage_dir = output / f"combined-{index:02d}"
        stage_dir.mkdir()
        if index <= 40:
            payload = combined_payload(stage_dir, stage_source, slot_at, token,
                                       journal.header, journal_data, digest)
            success_exits = 2
        else:
            payload = special_payload(stage_dir, index, stage_source,
                                      stage0_source, slot_at, token,
                                      journal.header, journal_data, digest)
            success_exits = 1 if index == 41 else 3
        assembly = (stage_dir / "single-entry-stage.S").read_bytes()
        if index <= 40 and assembly.count(b"slot_preflight_done:") != 1:
            raise RuntimeError(f"stage {index}: pre-stage slot guard is missing")
        if index <= 40 and assembly.count(b"slot_future_loop:") != 1:
            raise RuntimeError(f"stage {index}: future-slot guard is missing")
        if 1 <= index <= 40 and (assembly.count(b"slot_prior_loop:") != 1 or
                                 assembly.count(b"slot_prior_expected:") != 1):
            raise RuntimeError(f"stage {index}: prior-slot guard is missing")
        # Stage 41 retires the old hook before checking its journal slot;
        # stage 42 writes C magic before the terminal slot. Neither combined
        # variant is safe to expose as a runnable Python program yet.
        program = output / f"COMB{index:02d}.py"
        if index < 41:
            program.write_text(loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                               encoding="ascii")
            if program.stat().st_size > MAX_PROGRAM_BYTES:
                raise RuntimeError(f"stage {index}: program exceeds configured size ceiling")
        else:
            (stage_dir / "UNSAFE_DO_NOT_RUN.txt").write_text(
                ("Stage 41 retires the old hook before checking its EVJOUR slot. "
                 if index == 41 else
                 "Stage 42 writes C activation magic before its terminal EVJOUR slot. ") +
                "Compiled assembly is static evidence only; do not transfer or run.\n",
                encoding="ascii")
        rows.append({"index": index, "label": row["label"],
                     "target_vma": row["target_vma"], "target_bytes": len(wanted),
                     "journal_slot_vma": f"0x{slot_at:08x}",
                     "journal_token": token.hex(), "success_exits": success_exits,
                     "emulator_program_emitted": index < 41,
                     "hardware_status": "NOT_VALIDATED_DO_NOT_DEPLOY",
                     "safety": ("UNSAFE_RETIRE_BEFORE_SLOT_CHECK" if index == 41 else
                                "UNSAFE_MAGIC_BEFORE_TERMINAL_TOKEN" if index == 42 else
                                "SEQUENCE_GUARDED_EMULATOR_PROTOTYPE_NOT_DEPLOYABLE"),
                     "original_assembly_sha256": sha(original),
                     "combined_assembly_sha256": sha(assembly),
                     "payload_sha256": sha(payload), "payload_bytes": len(payload),
                     "program_sha256": sha(program.read_bytes()) if index < 41 else None,
                     "program_bytes": program.stat().st_size if index < 41 else None})
    if (len({row["journal_slot_vma"] for row in rows}) != 43 or
            len({row["journal_token"] for row in rows}) != 43):
        raise RuntimeError("journal slots or tokens overlap")
    manifest_hash = hashlib.sha256(json.dumps(
        rows, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()
    if manifest_hash != EXPECTED_ARTIFACT_MANIFEST_SHA256:
        raise RuntimeError("combined artifact manifest differs from pinned OS 7.1 build")
    result = {"scope": "host compile sweep only; emulator guest-created journal; no stage execution",
              "output": str(output), "source_flash_sha256": sha(source),
              "hook_data_sha256": sha(hook_data), "hook_header_sha256": sha(hook_header),
              "journal_setup_persistent_sha256": hashlib.sha256(baseline[16 + 0x380000:16 + 0x1000000]).hexdigest(),
              "journal_digest": digest.hex(), "stage_count": len(rows),
              "artifact_manifest_sha256": manifest_hash,
              "max_program_bytes": max(row["program_bytes"] for row in rows
                                       if row["program_bytes"] is not None),
              "unsafe_terminal_stages": [41, 42],
              "stages": rows}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    summary = main()
    print(json.dumps({key: value for key, value in summary.items() if key != "stages"},
                     indent=2))
