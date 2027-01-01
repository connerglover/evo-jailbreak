"""Reproduce full-size native loader mismatch when imported from Archive.

This host-seeded OS 7.1 emulator control is a no-write negative case. It does
not change stage guards, the emulator, or a physical calculator.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import sha
from validate_combined_journal_two_stage_resume_guest import PERSISTENT, SIGNED


MODULE_FIXTURE = ROOT / ".build/journal-two-single-entries-cjfcftn_"
MODULES = (
    ("COMBA", "COMB0.py", "b89457bc47bd267051864e8c8b4324bfc3f2778175527e7b2e5dbe2f4075e130"),
    ("COMBB", "COMB1.py", "cf61c3f16ab50a681a93d4765a27e1590c0967d7bbf2a070f6228914ccfeba3b"),
)
EXPECTED_SCREEN = "7011f3bb110ec1273e5a6b4e13b05145dab3f96986a1c118ffb9f3e7f80d08e5"


def aligned_record(name: str, source: bytes) -> tuple[bytes, bytes]:
    if not source.endswith(b"\n") or b"\r" in source or b"\0" in source:
        raise ValueError("native module source differs")
    for count in range(4):
        try:
            return encode(name, source + b"#" * count + b"\n")
        except RuntimeError:
            pass
    raise RuntimeError("native module record did not align")


def main() -> dict:
    stock = SOURCE.read_bytes()
    if sha(stock) != SOURCE_SHA256:
        raise RuntimeError("pinned source flash differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="fullsize-archived-import-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    seeded = bytearray(stock)
    free = entries(stock)[-1].data - 44
    record_summaries = []
    for name, filename, expected_source_sha in MODULES:
        source = (MODULE_FIXTURE / filename).read_bytes()
        if hashlib.sha256(source).hexdigest() != expected_source_sha:
            raise RuntimeError(f"{name}: pinned native module source differs")
        data, header = aligned_record(name, source.replace(b"\r\n", b"\n"))
        address = free - len(data)
        if seeded[16 + address:16 + free + 44] != b"\xff" * (len(data) + 44):
            raise RuntimeError("Archive module target is occupied")
        seeded[16 + address:16 + free] = data
        seeded[16 + free:16 + free + 44] = header
        record_summaries.append({"name": name, "data_address": address,
                                 "record_bytes": len(data) + 44,
                                 "source_sha256": expected_source_sha})
        free = address - 44
    if any(sum(row.name == name for row in entries(seeded)) != 1
           for name, _, _ in MODULES):
        raise RuntimeError("Archive module identities differ")
    program = output / "JIMPORT.py"
    program.write_text("import COMBA\nimport COMBB\n", encoding="ascii")
    flash = output / "working.flash"
    flash.write_bytes(seeded)
    state = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "JIMPORT", str(state))
    if flash.read_bytes()[PERSISTENT] != seeded[PERSISTENT]:
        raise RuntimeError("controller transfer changed persistent flash")
    screen = output / "screen.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "1100000000",
                 "--screenshot", str(screen))
    after = flash.read_bytes()
    screen_sha = hashlib.sha256(screen.read_bytes()).hexdigest()
    if ("resets: 0 " not in report or after[PERSISTENT] != seeded[PERSISTENT] or
            after[SIGNED] != stock[SIGNED] or screen_sha != EXPECTED_SCREEN):
        raise RuntimeError("full-size archived import negative control differs")
    result = {"scope": "full-size Archive native import mismatch; emulator only",
              "output": str(output), "guest_resets": 0,
              "persistent_unchanged": True, "signed_unchanged": True,
              "modules": record_summaries, "screen_sha256": screen_sha}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
