"""Package the measured GCFIXD follow-up modules for Evo USB Archive transfer.

This only creates local transfer files. The checkpoint is deliberately last:
once it is active, the resident Home callback may start writing GCFIXC.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from archive_checkpoint_scan import entries, python_source
from audit_launcher_registry import ROOT
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from install_checkpoint import source as checkpoint_source
from usb_client import CLIENT, CLIENT_SHA256, load_client


PACKAGE = ROOT / ".build/resident-distinct-postgc-candidate-v4"
FIXTURE = ROOT / ".build/guest-resident-bundle-vrekj17a/working.flash"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def archived_wrapper(client, name: str, source: bytes) -> bytes:
    text = source.decode("ascii")
    base = client.build_payload(name, text)
    prefix = (b"\xbf" + client.cbor_text("metaData") + b"\xbf" +
              client.cbor_text("type") + client.cbor_uint(15) +
              client.cbor_text("version") + client.cbor_uint(1) +
              client.cbor_text("name") +
              client.cbor_bytes(client.token_encode_name(name)))
    if not base.startswith(prefix + b"\xff"):
        raise RuntimeError("pinned Python wrapper layout changed")
    body = prefix + client.cbor_text("flags") + client.cbor_uint(1) + base[len(prefix):]
    return body + client.evo_checksum(body).to_bytes(2, "big")


def build(package: Path, fixture: Path, output: Path) -> dict:
    client = load_client()
    package = package.resolve()
    upgrade = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    bundle = json.loads((package / "bundle/manifest.json").read_text(encoding="utf-8"))
    if (upgrade.get("target_name") != "GCFIXD" or
            bundle.get("old_name") != "GCFIXD" or
            len(bundle.get("modules", [])) != 4 or
            [m["name"] for m in bundle["modules"]] !=
            ["EVSA", "EVSB", "EVSC", "EVSD"]):
        raise RuntimeError("unexpected resident follow-up bundle")
    output.mkdir(parents=True, exist_ok=True)
    flash = fixture.read_bytes()
    archived = entries(flash)
    sources = []
    for item in bundle["modules"]:
        name = item["name"]
        source = (ROOT / item["file"]).read_bytes()
        if sha256(source) != item["program_sha256"]:
            raise RuntimeError(f"{name} source differs from bundle")
        sources.append((name, source, item["record_length"]))
    checkpoint = checkpoint_source(FIXTURE_MANIFEST, 7, 23).replace(b"\n", b"\r\n")
    sources.append(("EVCKPA", checkpoint, None))
    records = []
    for name, source, expected_length in sources:
        if b"\r\n" not in source or b"\r" in source.replace(b"\r\n", b""):
            raise RuntimeError(f"{name} source is not CRLF-normalized")
        matches = [item for item in archived
                   if item.name == name and item.status == 255 and item.type_id == 17]
        if len(matches) != 1 or python_source(flash, matches[0]) != source:
            raise RuntimeError(f"{name} guest Archive record differs from source")
        entry = matches[0]
        data = flash[16 + entry.data:16 + entry.data + entry.length]
        header = flash[16 + entry.header:16 + entry.header + 44]
        if expected_length is not None and len(data) != expected_length:
            raise RuntimeError(f"{name} Archive record length changed")
        wrapper = archived_wrapper(client, name, source)
        parsed = client.cbor_loads(wrapper[:-2])
        if (client.evo_file_type(wrapper) != 15 or
                parsed["metaData"]["type"] != 15 or
                parsed["metaData"]["flags"] != 1 or
                parsed["data"] != client.build_appvar(name, source.decode("ascii"))):
            raise RuntimeError(f"{name} transfer wrapper changed")
        path = output / f"{name}.8py2"
        path.write_bytes(wrapper)
        records.append({"name": name, "wrapper": str(path),
                        "source_sha256": sha256(source),
                        "wrapper_sha256": sha256(wrapper),
                        "archive_length": len(data),
                        "archive_data_sha256": sha256(data),
                        "archive_header_sha256": sha256(header)})
    result = {"target": "GCFIXD to GCFIXC",
              "source_hook_data_sha256": upgrade["target_data_sha256"],
              "source_hook_header_sha256": upgrade["target_header_sha256"],
              "guest_fixture_sha256": sha256(flash), "checkpoint_manifest":
              FIXTURE_MANIFEST.hex(), "transfer_order": [r["name"] for r in records],
              "records": records,
              "scope": "offline package only; no calculator transfer"}
    (output / "manifest.json").write_text(json.dumps(result, indent=2) + "\n",
                                           encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--output", type=Path,
                        default=ROOT / ".build/resident-bundle-usb-v4")
    args = parser.parse_args()
    result = build(args.package, args.fixture, args.output)
    print(json.dumps({"output": str(args.output),
                      "transfer_order": result["transfer_order"],
                      "scope": result["scope"]}, indent=2))


if __name__ == "__main__":
    main()
