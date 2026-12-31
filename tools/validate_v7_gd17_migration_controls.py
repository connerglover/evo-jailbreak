"""Exercise GD18 interruption, replay lock, and native refusal in emulator."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import KEYS as PYTHON_KEYS, run
from validate_resident_v7_desktop_guest import PERSISTENT, SIGNED
from build_v7_gd17_dual_migration import SOURCE, SOURCE_SHA, digest


BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
SENDER = ROOT / "target/release/evo-jailbreak.exe"


def native_trial(label: str, image: bytes, program: Path, folder: Path) -> tuple[bytes, str]:
    folder.mkdir()
    flash = folder / "working.flash"
    flash.write_bytes(image)
    sent = folder / "sent.state"
    run(folder / "send.txt", str(SENDER), str(BUNDLE), str(flash),
        str(program), "INSTALL", str(sent))
    if flash.read_bytes()[PERSISTENT] != image[PERSISTENT]:
        raise RuntimeError(f"{label} transfer wrote persistent flash")
    screen = folder / "result.png"
    report = run(folder / "run.txt", str(CLI), "run", str(BUNDLE),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", PYTHON_KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    if "resets: 0 " not in report:
        raise RuntimeError(f"{label} reset during native stage")
    return flash.read_bytes(), digest(screen.read_bytes())


def guarded_once(source: bytes, program: Path, folder: Path) -> tuple[bytes, str]:
    """One-use guest boundary: claim is durable before transfer or execution."""
    if folder.exists():
        raise RuntimeError("one-use claim or output exists; no automatic replay")
    folder.mkdir()
    claim = {"source_sha256": digest(source),
             "program_sha256": digest(program.read_bytes()), "stage": 18}
    (folder / "claim.json").write_text(json.dumps(claim, indent=2) + "\n")
    after, screen = native_trial("claimed-GD18", source, program, folder / "guest")
    (folder / "complete.json").write_text(json.dumps(
        {"claim_sha256": digest((folder / "claim.json").read_bytes()),
         "flash_sha256": digest(after), "screen_sha256": screen}, indent=2) + "\n")
    return after, screen


def first_word_variants(wanted: bytes) -> tuple[bytes, bytes]:
    for offset in range(0, len(wanted), 4):
        word = int.from_bytes(wanted[offset:offset + 4], "little")
        zeros = (~word) & 0xffffffff
        if zeros and word:
            bit_zero = zeros & -zeros
            bit_one = word & -word
            compatible = bytearray(b"\xff" * len(wanted))
            incompatible = bytearray(b"\xff" * len(wanted))
            compatible[offset:offset + 4] = (0xffffffff ^ bit_zero).to_bytes(4, "little")
            incompatible[offset:offset + 4] = (0xffffffff ^ bit_one).to_bytes(4, "little")
            return bytes(compatible), bytes(incompatible)
    raise RuntimeError("GD18 data has no suitable partially written word")


def main() -> dict:
    audit(BUNDLE)
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA:
        raise RuntimeError("pinned GD17 guest source changed")
    package = ROOT / ".build/v7-gd17-dual-migration-a"
    manifest = json.loads((package / "manifest.json").read_text())
    stage = next(s for s in manifest["stages"] if s["index"] == 18)
    program = Path(stage["program"])
    if digest(program.read_bytes()) != stage["program_sha256"]:
        raise RuntimeError("rebuilt GD18 program differs")
    target = 16 + int(stage["target_vma"], 16)
    wanted = (package / "GCFIXD.data.bin").read_bytes()[18 * 256:19 * 256]
    if source[target:target + 256] != b"\xff" * 256:
        raise RuntimeError("GD18 target was not erased in pinned guest source")
    output = Path(tempfile.mkdtemp(prefix="v7-gd17-migration-controls-", dir=ROOT / ".build"))
    erased, native42 = guarded_once(source, program, output / "erased")
    if (erased[target:target + 256] != wanted or erased[SIGNED] != source[SIGNED] or
            erased[PERSISTENT.start:target] != source[PERSISTENT.start:target] or
            erased[target + 256:PERSISTENT.stop] != source[target + 256:PERSISTENT.stop]):
        raise RuntimeError("GD18 guest write escaped exact target")
    replay_before = digest(erased)
    try:
        guarded_once(erased, program, output / "erased")
    except RuntimeError as exc:
        if "one-use claim" not in str(exc):
            raise
    else:
        raise RuntimeError("one-use stage replay was accepted")
    if digest(erased) != replay_before:
        raise RuntimeError("replay attempt changed flash")
    ambiguous = output / "ambiguous"
    ambiguous.mkdir()
    (ambiguous / "claim.json").write_text(json.dumps(
        {"source_sha256": SOURCE_SHA, "stage": 18}) + "\n")
    try:
        guarded_once(source, program, ambiguous)
    except RuntimeError as exc:
        if "one-use claim" not in str(exc):
            raise
    else:
        raise RuntimeError("incomplete claim allowed automatic replay")
    if (ambiguous / "complete.json").exists() or (ambiguous / "guest").exists():
        raise RuntimeError("ambiguous claim reached writer")
    compatible, incompatible = first_word_variants(wanted)
    partial = bytearray(source)
    partial[target:target + 256] = compatible
    completed, partial_screen = native_trial("compatible-partial", bytes(partial),
                                              program, output / "compatible")
    if (completed[target:target + 256] != wanted or
            completed[PERSISTENT.start:target] != partial[PERSISTENT.start:target] or
            completed[target + 256:PERSISTENT.stop] != partial[target + 256:PERSISTENT.stop] or
            partial_screen != native42):
        raise RuntimeError("compatible interrupted word did not resume exactly")
    invalid = bytearray(source)
    invalid[target:target + 256] = incompatible
    refused, refusal_screen = native_trial("incompatible-partial", bytes(invalid),
                                           program, output / "incompatible")
    if (refused[PERSISTENT] != invalid[PERSISTENT] or refusal_screen == native42):
        raise RuntimeError("incompatible partial word was not refused")
    corrupt = bytearray(source)
    corrupt[16 + int(manifest["target_data_vma"])] ^= 1
    refused_prefix, prefix_screen = native_trial("corrupt-prefix", bytes(corrupt),
                                                 program, output / "corrupt-prefix")
    if (refused_prefix[PERSISTENT] != corrupt[PERSISTENT] or
            prefix_screen == native42):
        raise RuntimeError("corrupt staged prefix was not refused")
    result = {"source": SOURCE_SHA, "stage": 18,
              "erased_target_exact_write": True,
              "compatible_partial_word_resumed": True,
              "incompatible_partial_word_zero_write": True,
              "corrupt_GD00_GD17_prefix_zero_write": True,
              "one_use_replay_refused_before_transfer": True,
              "ambiguous_claim_refused_before_transfer": True,
              "scope": "disposable emulator; host-seeded partial words; no physical writer",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
