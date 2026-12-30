"""Guarded USB transfer of the five archived GCFIXD follow-up records.

Default mode checks local files only. --transfer writes Archive, with EVCKPA
last. An uncertain transfer stops without retrying. This requires a completed
GCFIXD preflight and must not be used on the current GCFIXB hardware state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT
from package_resident_bundle_transfer import load_client
from run_resident_distinct_usb import (CONTROL, POSTFLIGHT_REFERENCE, Usb,
                                       hardware_preflight, load_package, text_mask)


PACKAGE = ROOT / ".build/resident-bundle-usb-v5"
PACKAGES = {
    "resident-bundle-usb-v4": {
        "stage": "resident-distinct-postgc-candidate-v4",
        "manifest": "c0315e251416742e20a299a902a77fa176f2f1857e8981f39e77067ac4d78649",
        "postflight": "054c412dd4cd47501420fd9c471eba10d450132aebcbbc65c0feac90c63cd253",
    },
    "resident-bundle-usb-v5": {
        "stage": "resident-distinct-postgc-candidate-v5",
        "manifest": "5084bfd6c8aba7cffd28e2a66dbbd310f828df292f3ec0685fc3df6e5633a0f0",
        "postflight": "22e28fe7a46f4039565c91dec7db10b1b103211431527df893480af4d1337ef0",
    },
    "resident-bundle-usb-v6": {
        "stage": "resident-distinct-postgc-candidate-v6",
        "manifest": "fcf7411f26a302bc03ee58f2c54d5959ee2b4716f4b7b84a2259c08058020fda",
        "postflight": "a45701809db8b13d03e9bffb0ef8d320c2986eb3b8146222aef07a3fbdccf989",
        "hardware_enabled": False,
    },
}
ORDER = ["EVSA", "EVSB", "EVSC", "EVSD", "EVCKPA"]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def package_profile(package: Path) -> dict:
    try:
        return PACKAGES[package.name]
    except KeyError as exc:
        raise RuntimeError(f"unsupported bundle package: {package.name}") from exc


def wrapper_file(package: Path, declared: str) -> Path:
    package_profile(package)
    parts = declared.replace("\\", "/").split("/")
    if (len(parts) != 3 or parts[:2] != [".build", package.name] or
            parts[2] not in {f"{name}.8py2" for name in ORDER}):
        raise RuntimeError(f"unsafe or unexpected wrapper path: {declared}")
    return package / parts[2]


def check_package(package: Path) -> tuple[dict, object]:
    profile = package_profile(package)
    if sha256((package / "manifest.json").read_bytes()) != profile["manifest"]:
        raise RuntimeError("bundle manifest differs from pinned bytes")
    client = load_client()
    if sha256((package / "GCCPOST.py").read_bytes()) != profile["postflight"]:
        raise RuntimeError("GCFIXC postflight probe differs")
    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    upgrade, _, _ = load_package(package.parent / profile["stage"])
    if (manifest.get("target") != "GCFIXD to GCFIXC" or
            manifest.get("source_hook_data_sha256") != upgrade["target_data_sha256"] or
            manifest.get("source_hook_header_sha256") != upgrade["target_header_sha256"] or
            manifest.get("transfer_order") != ORDER or
            [r["name"] for r in manifest["records"]] != ORDER):
        raise RuntimeError("Archive transfer order changed")
    for record in manifest["records"]:
        wrapper = wrapper_file(package, record["wrapper"])
        raw = wrapper.read_bytes()
        parsed = client.cbor_loads(raw[:-2])
        if (sha256(raw) != record["wrapper_sha256"] or
                client.evo_checksum(raw[:-2]) != int.from_bytes(raw[-2:], "big") or
                parsed["metaData"].get("type") != 15 or
                parsed["metaData"].get("flags") != 1 or
                not isinstance(parsed["data"], bytes)):
            raise RuntimeError(f"{record['name']} transfer wrapper differs")
    return manifest, client


def archive_names(usb: Usb) -> set[str]:
    names = set()
    for line in usb.call("--list-files").splitlines():
        match = re.fullmatch(r"\s*([A-Z][A-Z0-9]{0,7})\s+type=\s*15\s+size=\s*\d+\s+ARC\s*", line)
        if match:
            name = match.group(1)
            if name in names:
                raise RuntimeError(f"duplicate archived Python name: {name}")
            names.add(name)
    return names


def verify_export(usb: Usb, record: dict, client: object, package: Path) -> None:
    name = record["name"]
    wrapper = wrapper_file(package, record["wrapper"])
    exported = usb.journal_dir / f"{name}-export.8py2"
    usb.call("--get-file", name, "15", str(exported))
    raw = exported.read_bytes()
    if client.evo_checksum(raw[:-2]) != int.from_bytes(raw[-2:], "big"):
        raise RuntimeError(f"{name} exported checksum differs")
    actual = client.cbor_loads(raw[:-2])
    expected = client.cbor_loads(wrapper.read_bytes()[:-2])
    if (actual["metaData"].get("type") != 15 or
            actual["metaData"].get("name") != expected["metaData"].get("name") or
            actual.get("data") != expected.get("data")):
        raise RuntimeError(f"{name} exported source differs")
    usb.record({"event": "archive_export_verified", "name": name,
                "sha256": sha256(raw)})


def transfer(usb: Usb, manifest: dict, client: object, package: Path = PACKAGE) -> None:
    if "pkg-version: 7.1.0.4421" not in usb.call("--get-info"):
        raise RuntimeError("connected calculator OS differs")
    existing = archive_names(usb).intersection(ORDER)
    if "EVCKPA" in existing:
        result = usb.run_program(package / "GCCPOST.py", "GCCPOST", "existing-bundle-postflight")
        usb.native42(result)
        usb.cleanup("GCCPOST")
        print(f"GCFIXC was already committed: {usb.journal_dir}")
        return
    prefix = ORDER[:len(existing)]
    if existing != set(prefix):
        raise RuntimeError("existing modules are not a complete prefix")
    if not existing and hardware_preflight(usb) != 128:
        raise RuntimeError("GCFIXD is not complete; no Archive transfer attempted")
    result = usb.run_program(usb.package / "GCDPOST.py", "GCDPOST", "bundle-preflight")
    actual = Image.open(result).convert("RGB")
    reference = Image.open(POSTFLIGHT_REFERENCE).convert("RGB")
    if text_mask(actual, (0, 100, 320, 112)) != \
            text_mask(reference, (0, 100, 320, 112)):
        raise RuntimeError(f"GCFIXD postflight differs: {result}")
    usb.cleanup("GCDPOST")
    for record in manifest["records"][:len(existing)]:
        verify_export(usb, record, client, package)
    for record in manifest["records"]:
        name = record["name"]
        if name in existing:
            continue
        wrapper = wrapper_file(package, record["wrapper"])
        usb.record({"event": "before_archive_transfer", "name": name,
                    "wrapper_sha256": record["wrapper_sha256"]})
        usb.call("--send-file", str(wrapper), "archive")
        usb.record({"event": "archive_transfer_returned", "name": name})
        if name not in archive_names(usb):
            raise RuntimeError(f"{name} is missing from Archive directory")
        verify_export(usb, record, client, package)
    result = usb.run_program(package / "GCCPOST.py", "GCCPOST", "bundle-postflight")
    usb.native42(result)
    usb.record({"event": "gcfixc_postflight_ok", "screenshot": str(result)})
    usb.cleanup("GCCPOST")
    print(f"GCFIXC committed and checked: {usb.journal_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    parser.add_argument("--port", default="COM4")
    parser.add_argument("--transfer", action="store_true",
                        help="write five Archive variables after GCFIXD preflight")
    args = parser.parse_args()
    manifest, client = check_package(args.package)
    if args.transfer and not package_profile(args.package).get(
            "hardware_enabled", True):
        parser.error("v6 hardware use awaits a fresh device preflight and backup review")
    if not args.transfer:
        print(json.dumps({"mode": "offline package verification",
                          "order": manifest["transfer_order"]}, indent=2))
        return
    journal = Path(tempfile.mkdtemp(prefix="resident-bundle-transfer-", dir=CONTROL))
    usb = Usb(args.port, journal, args.package.resolve().parent /
              package_profile(args.package)["stage"])
    print(f"Hardware journal: {journal}", flush=True)
    transfer(usb, manifest, client, args.package.resolve())


if __name__ == "__main__":
    main()
