"""Run the read-only native stage decoder on disposable emulator flash."""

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
from validate_archive_wrap import KEYS, run


SOURCE = ROOT / ".build/dynamic-gc-one-reset-1oedglj2/paused.flash"


def words(name: str) -> tuple[int, int, int, int]:
    encoded = [0xe800 + ord(ch) - ord("A") if ch.isalpha() else
               0xe401 + ord(ch) - ord("0") for ch in name]
    encoded.extend([0] * (8 - len(encoded)))
    return struct.unpack("<4I", struct.pack("<8H", *encoded))


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    original = SOURCE.read_bytes()
    stage = next(entry for entry in entries(original) if entry.name == "DYSTG0")
    payload = decode_record(original, stage)
    source = python_source(original, stage)
    output = Path(tempfile.mkdtemp(prefix="stage-native-decode-", dir=ROOT / ".build"))
    ascii_words = struct.unpack("<2I", stage.name.encode("ascii").ljust(8, b"\0"))
    keys = ("WORD0", "WORD1", "WORD2", "WORD3", "ASCII_WORD0", "ASCII_WORD1",
            "NAME_LENGTH", "RECORD_LENGTH", "PAYLOAD_LENGTH", "PAYLOAD_FNV")
    values = (*words(stage.name), *ascii_words, len(stage.name), stage.length,
              len(payload), fnv1a(payload))
    definitions = tuple(f"EVO_STAGE_{key}=0x{value:x}u"
                        for key, value in zip(keys, values))
    native, _ = compile_payload(ROOT / "payload/archive_stage_decode_probe.c",
                                output / "native", definitions)
    program = output / "STAGECHK.py"
    loader = (ROOT / "loader/template.py").read_text(encoding="ascii")
    program.write_text(loader.replace("__PAYLOAD_BYTES__", bytes_literal(native)),
                       encoding="ascii")
    marker = source.index(b"PAYLOAD = b'") + len(b"PAYLOAD = b'")
    cases = {"valid": original,
             "bad_name": bytearray(original),
             "bad_hex": bytearray(original),
             "bad_hash": bytearray(original),
             "retired": bytearray(original)}
    source_at = 16 + stage.data + 25 + len(stage.name)
    cases["bad_name"][16 + stage.data + 20] = ord("X")
    cases["bad_hex"][source_at + marker + 1] = ord("y")
    cases["bad_hash"][source_at + marker + 2] = ord("0") if \
        source[marker + 2] != ord("0") else ord("1")
    cases["retired"][16 + stage.header + 4] = 0
    results = {}
    for label, seed in cases.items():
        flash = output / f"{label}.flash"
        flash.write_bytes(seed)
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "STAGECHK", str(sent))
        before = flash.read_bytes()
        screen = output / f"{label}.png"
        report = run(output / f"{label}.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "1200000000",
                     "--screenshot", str(screen))
        after = flash.read_bytes()
        if after[16 + 0x380000:] != before[16 + 0x380000:]:
            raise RuntimeError(f"{label}: decoder changed Archive or signed images")
        if "resets: 0 " not in report:
            raise RuntimeError(f"{label}: guest reset")
        results[label] = {"screen": str(screen),
                          "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
                          "guest_resets": 0, "flash_unchanged": True}
    expected_screens = {
        "valid": "038202ca3442a7ce2f291b03dec1247541bff657da4c4a416eec5228a5622901",
        "bad_name": "876c611ed2af488cb45cc3e31406ec96369159299581ca7e1629fed4bc14e8ae",
        "bad_hex": "1241995cd8cb8c56a5872cdda2e09dc82cccd252b39e4b53436aff72bd5383fd",
        "bad_hash": "56644f6649f6205dd3d8f5a26260f941eef3bc3a515adc84229aee825289c8ca",
        "retired": "d394a9242ea484fccb71c443a8a33797f02b97514cda4d942f0092bba90c29ed",
    }
    for label, wanted in expected_screens.items():
        if results[label]["screen_sha256"] != wanted:
            raise RuntimeError(f"{label}: result screen differs")
    summary = {"native_bytes": len(native), "payload_bytes": len(payload),
               "cases": results, "scope": "disposable emulator only"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
