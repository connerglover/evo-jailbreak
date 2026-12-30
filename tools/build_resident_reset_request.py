"""Build a guarded, emulator-only deferred Reset RAM request for GCFIXC."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a


DEFAULT_FIXTURE = ROOT / ".build/resident-gc-final-gc-h93hjir2/working.flash"
DEFAULT_PACKAGE = ROOT / ".build/resident-distinct-postgc-candidate-v5/bundle"
DEFAULT_BUNDLE = ROOT / ".build/resident-bundle-usb-v5"


def tokens(name: str) -> str:
    if len(name) > 8 or not name.isalpha() or not name.isupper():
        raise ValueError("reset guard name must be 1..8 uppercase letters")
    values = [0xe800 + ord(letter) - ord("A") for letter in name]
    values += [0] * (8 - len(values))
    return ", ".join(f"0x{values[at] | (values[at + 1] << 16):08x}u"
                     for at in range(0, 8, 2))


def record(flash: bytes, name: str) -> tuple[bytes, bytes]:
    found = [entry for entry in entries(flash)
             if entry.name == name and entry.status == 255]
    if len(found) != 1:
        raise RuntimeError(f"expected one active {name} record")
    entry = found[0]
    return (flash[16 + entry.data:16 + entry.header],
            flash[16 + entry.header:16 + entry.header + 44])


def build(output: Path, fixture: Path = DEFAULT_FIXTURE,
          package: Path = DEFAULT_PACKAGE,
          bundle: Path = DEFAULT_BUNDLE) -> dict:
    flash = fixture.read_bytes()
    hook_data, hook_header = record(flash, "GCFIXC")
    checkpoint_data, checkpoint_header = record(flash, "EVCKPA")
    if (hook_data != (package / "GCFIXC.data.bin").read_bytes() or
            hook_header != (package / "GCFIXC.header.bin").read_bytes()):
        raise RuntimeError("GCFIXC differs from the validated v5 package")
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    checkpoint = next(item for item in manifest["records"]
                      if item["name"] == "EVCKPA")
    if (hashlib.sha256(checkpoint_data).hexdigest() !=
            checkpoint["archive_data_sha256"] or
            hashlib.sha256(checkpoint_header).hexdigest() !=
            checkpoint["archive_header_sha256"]):
        raise RuntimeError("checkpoint differs from the validated v5 bundle")
    source = (ROOT / "payload/archive_resident_reset_request.c.in").read_text(
        encoding="utf-8")
    for old, new in {
        "@HOOK_WORDS@": tokens("GCFIXC"),
        "@HOOK_LENGTH@": str(len(hook_data)),
        "@HOOK_FNV@": f"0x{fnv1a(hook_data + hook_header):08x}",
        "@CHECKPOINT_WORDS@": tokens("EVCKPA"),
        "@CHECKPOINT_LENGTH@": str(len(checkpoint_data)),
        "@CHECKPOINT_FNV@": f"0x{fnv1a(checkpoint_data + checkpoint_header):08x}",
    }.items():
        source = source.replace(old, new)
    output.parent.mkdir(parents=True, exist_ok=True)
    scratch = output.parent / "native"
    scratch.mkdir(exist_ok=True)
    source_path = scratch / "reset.c"
    source_path.write_text(source, encoding="utf-8")
    payload, _ = compile_payload(source_path, scratch)
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    output.write_text("# Emulator-only guarded deferred Reset RAM trial.\n" +
                      loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                      encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "hook_length": len(hook_data),
            "checkpoint_length": len(checkpoint_data),
            "hook_fnv": f"0x{fnv1a(hook_data + hook_header):08x}",
            "checkpoint_fnv": f"0x{fnv1a(checkpoint_data + checkpoint_header):08x}",
            "scope": "emulator-only deferred reset trial; not a hardware installer"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    parser.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.fixture, args.package, args.bundle),
                     indent=2))
