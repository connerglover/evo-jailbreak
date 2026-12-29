"""Build an Archive-read-only GCFIXC postflight for the measured USB bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a


FIXTURE = ROOT / ".build/resident-bundle-wrappers-oev_7pl7/working.flash"
PACKAGE = ROOT / ".build/resident-distinct-postgc-candidate-v4/bundle"


def build_exact_probe(output: Path, data: bytes, header: bytes,
                      data_address: int, old_status: int,
                      new_status: int) -> dict:
    template = (ROOT / "payload/archive_resident_bundle_postflight.c.in").read_text()
    source = (template.replace("@NEW_DATA@", f"0x{data_address:08x}")
                      .replace("@OLD_STATUS@", f"0x{old_status:08x}")
                      .replace("@NEW_STATUS@", f"0x{new_status:08x}")
                      .replace("@RECORD_BYTES@", str(len(data) + len(header)))
                      .replace("@RECORD_FNV@", f"0x{fnv1a(data + header):08x}"))
    scratch = ROOT / ".build/resident-bundle-postflight-build"
    scratch.mkdir(parents=True, exist_ok=True)
    c_path = scratch / "probe.c"
    c_path.write_text(source, encoding="utf-8")
    payload, _ = compile_payload(c_path, scratch / "native")
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Archive-read-only resident postflight.\n" +
                      loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                      encoding="utf-8")
    return {"program": str(output),
            "program_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "expected_line": "NATIVE 42", "native_bytes": len(payload),
            "scope": "Archive-read-only exact-layout postflight"}


def build(output: Path, fixture: Path = FIXTURE, package: Path = PACKAGE) -> dict:
    flash = fixture.read_bytes()
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    old = [e for e in entries(flash) if e.name == "GCFIXD" and e.length == 12288]
    new = [e for e in entries(flash) if e.name == "GCFIXC" and e.length == 6144]
    if (len(old) != 1 or old[0].status != 0 or len(new) != 1 or
            new[0].status != 255 or manifest["old_name"] != "GCFIXD"):
        raise RuntimeError("fixture is not the completed distinct resident bundle")
    data = flash[16 + new[0].data:16 + new[0].data + new[0].length]
    header = flash[16 + new[0].header:16 + new[0].header + 44]
    if (hashlib.sha256(data).hexdigest() != manifest["new_data_sha256"] or
            data != (package / "GCFIXC.data.bin").read_bytes() or
            header != (package / "GCFIXC.header.bin").read_bytes()):
        raise RuntimeError("completed GCFIXC differs from bundle")
    result = build_exact_probe(output, data, header, new[0].data,
                               old[0].header + 4, new[0].header + 4)
    result["fixture_sha256"] = hashlib.sha256(flash).hexdigest()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / ".build/resident-bundle-usb-v4/GCCPOST.py")
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    args = parser.parse_args()
    result = build(args.output, args.fixture, args.package)
    print(json.dumps(result, indent=2))
