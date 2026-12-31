"""Check stage-zero retry and refusal boundaries on copied guest flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS, run


PACKAGE = ROOT / ".build/v7-auto-evop-candidate-resume-a"
DATA_SHA256 = "f1c9f807c6237e9077450b31486a9b462b0f1a1b3ee00c23eca8c4ac2dcc2bf8"
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> dict:
    source = SOURCE.read_bytes()
    manifest = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    data = (PACKAGE / "GCFIXC.data.bin").read_bytes()
    stage = manifest["stages"][0]
    program = Path(stage["program"])
    if (sha(source) != SOURCE_SHA256 or sha(data) != DATA_SHA256 or
            stage["index"] != 0 or stage["bytes"] != 256 or
            sha(program.read_bytes()) != stage["program_sha256"]):
        raise RuntimeError("stage-zero package or source differs")
    start = int(manifest["new_record_data"], 16)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-auto-evop-stage0-", dir=ROOT / ".build"))

    cases = {}
    for label in ("partial_prefix", "conflicting_word", "occupied_suffix", "complete_retry"):
        before = bytearray(source)
        if label == "partial_prefix":
            before[16 + start:16 + start + 64] = data[:64]
        elif label == "conflicting_word":
            before[16 + start] = 0
        elif label == "occupied_suffix":
            before[16 + start + 300] = 0
        else:
            before[16 + start:16 + start + 256] = data[:256]
        flash = output / f"{label}.flash"
        flash.write_bytes(before)
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "INSTALL", str(sent))
        if flash.read_bytes()[PERSISTENT] != bytes(before)[PERSISTENT]:
            raise RuntimeError(f"{label}: RAM transfer changed persistent flash")
        report = run(output / f"{label}-run.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(flash), "--load-state",
                     str(sent), "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(output / f"{label}.png"))
        after = flash.read_bytes()
        expected = bytearray(before)
        if label == "partial_prefix":
            expected[16 + start:16 + start + 256] = data[:256]
        if ("resets: 0 " not in report or
                after[PERSISTENT] != bytes(expected)[PERSISTENT] or
                after[16 + 0x380000:16 + 0x680000] !=
                source[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"{label}: stage-zero retry or refusal differed")
        cases[label] = {"persistent_changed_bytes": sum(
            left != right for left, right in
            zip(bytes(before)[PERSISTENT], after[PERSISTENT])),
            "resets": 0}
    result = {"scope": "stage zero on disposable emulator flash; no physical USB",
              "source_sha256": SOURCE_SHA256,
              "stage0_program_sha256": stage["program_sha256"],
              "cases": cases, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
