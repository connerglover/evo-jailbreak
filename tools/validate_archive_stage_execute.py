"""Execute one verified archived stage on disposable interrupted emulator flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

from archive_checkpoint_scan import entries, python_source
from archive_stage_payload import decode_record
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a
from validate_archive_chain import host_chain
from validate_archive_wrap import KEYS, run


SOURCE = ROOT / ".build/dynamic-gc-one-reset-1oedglj2/paused.flash"
STAGE = "DYSTG12"


def encoded_words(name: str) -> tuple[int, int, int, int]:
    tokens = [0xe800 + ord(ch) - 65 if ch.isalpha() else
              0xe401 + ord(ch) - 48 for ch in name]
    tokens.extend([0] * (8 - len(tokens)))
    return struct.unpack("<4I", struct.pack("<8H", *tokens))


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    original = SOURCE.read_bytes()
    stage = next(entry for entry in entries(original) if entry.name == STAGE)
    payload = decode_record(original, stage)
    ascii_words = struct.unpack("<2I", STAGE.encode("ascii").ljust(8, b"\0"))
    keys = ("WORD0", "WORD1", "WORD2", "WORD3", "ASCII_WORD0", "ASCII_WORD1",
            "NAME_LENGTH", "RECORD_LENGTH", "PAYLOAD_LENGTH", "PAYLOAD_FNV")
    values = (*encoded_words(STAGE), *ascii_words, len(STAGE), stage.length,
              len(payload), fnv1a(payload))
    definitions = tuple(f"EVO_STAGE_{key}=0x{value:x}u"
                        for key, value in zip(keys, values)) + ("EVO_STAGE_EXECUTE=1",)
    output = Path(tempfile.mkdtemp(prefix="stage-native-execute-", dir=ROOT / ".build"))
    native, _ = compile_payload(ROOT / "payload/archive_stage_decode_probe.c",
                                output / "native", definitions)
    loader = (ROOT / "loader/template.py").read_text(encoding="ascii")
    program = output / "STAGERUN.py"
    program.write_text(loader.replace("__PAYLOAD_BYTES__", bytes_literal(native)),
                       encoding="ascii")
    free = host_chain(original)[2]
    target = free - 6144 + 12 * 256
    if original[16 + target:16 + target + 256] != b"\xff" * 256:
        raise RuntimeError("stage 12 target is not erased")
    source = python_source(original, stage)
    source_at = 16 + stage.data + 25 + len(stage.name)
    marker = source.index(b"PAYLOAD = b'") + len(b"PAYLOAD = b'")
    seeds = {"valid": bytearray(original),
             "bad_hex": bytearray(original),
             "bad_hash": bytearray(original),
             "retired": bytearray(original),
             "occupied_target": bytearray(original),
             "partial_target": bytearray(original)}
    seeds["bad_hex"][source_at + marker + 1] = ord("y")
    seeds["bad_hash"][source_at + marker + 2] = ord("0") if \
        source[marker + 2] != ord("0") else ord("1")
    seeds["retired"][16 + stage.header + 4] = 0
    seeds["occupied_target"][16 + target] = 0
    expected_block = (SOURCE.parent / "working.flash").read_bytes()[
        16 + target:16 + target + 256]
    if len(expected_block) != 256 or expected_block == b"\xff" * 256:
        raise RuntimeError("completed fixture lacks the expected stage block")
    seeds["partial_target"][16 + target:16 + target + 128] = expected_block[:128]
    cases = list(seeds.items())
    results = {}
    for label, seed in cases:
        flash = output / f"{label}.flash"
        flash.write_bytes(seed)
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "STAGERUN", str(sent))
        before = flash.read_bytes()
        screen = output / f"{label}.png"
        state = output / f"{label}.state"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "1200000000",
                     "--screenshot", str(screen), "--save-state", str(state))
        after = flash.read_bytes()
        changed = [at for at in range(0x380000, 0x1000000)
                   if before[16 + at] != after[16 + at]]
        if "resets: 0 " not in report:
            raise RuntimeError(f"{label}: guest reset")
        if label in ("valid", "partial_target"):
            if (not changed or min(changed) < target or
                    max(changed) >= target + 256 or
                    after[16 + target:16 + target + 256] != expected_block):
                raise RuntimeError(f"{label}: stage did not write its exact block")
        elif changed:
            raise RuntimeError(f"{label}: refusal changed flash")
        if label == "valid":
            cases.append(("repeat", bytearray(after)))
        results[label] = {
            "changed_bytes": len(changed), "report": report.strip(),
            "screen": str(screen), "state": str(state),
            "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest()}
    expected_screens = {
        "valid": "daf8dde41510d930828de909425b25afcb08d558ea90a2a7d9945febacc5d1e0",
        "bad_hex": "1fc4f12f0ace1d0bbbc580fbcdb7eb1e5731cd195ac25b0f4fac6c6ea2b871c1",
        "bad_hash": "a2d987de047939be3575c67c7f081fb03fc3669d50fa8b8cf6b88a5d446d447c",
        "retired": "830086fa7ffe2b3a4347f35f90f9b6089a66569ed2e2ec30d9eda41249ea0350",
        "occupied_target": "54d708bd9a6e1b771393b53d2c5eca82099d91df1f5e4cafb15449c6b7cb7613",
    }
    for label, wanted in expected_screens.items():
        if results[label]["screen_sha256"] != wanted:
            raise RuntimeError(f"{label}: result screen differs")
    for label in ("partial_target", "repeat"):
        if results[label]["screen_sha256"] != expected_screens["valid"]:
            raise RuntimeError(f"{label}: expected the success result screen")
    summary = {"native_bytes": len(native), "stage_payload_bytes": len(payload),
               "target": f"0x{target:08x}", "cases": results,
               "scope": "disposable emulator; executable stack trial"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
