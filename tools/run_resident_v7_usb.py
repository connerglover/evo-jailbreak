"""Offline-verified v7 staged USB controller; physical writes are disabled.

The Controller accepts a transport with the same small interface as DesktopUsb,
which lets fake and guest-backed tests exercise the complete state machine.
Neither CLI mode opens a serial port. A future hardware enablement must review
the current read-only GCRES/GDNEXT result and visible Archive backup first.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

from PIL import Image

from audit_launcher_registry import ROOT
from materialize_resident_v7 import verify_local, verify_zip
from preflight_resident_v6_usb import identity, parse_info
from resident_status_ocr import decode
from run_resident_distinct_usb import Usb, text_mask
from usb_client import load_client


PACKAGE = ROOT / ".build/resident-distinct-postgc-candidate-v7"
BUNDLE = ROOT / ".build/resident-bundle-usb-v7"
ZIP = ROOT / ".build/evo-sdk-release-v7-candidate.zip"
GCRES = ROOT / "deliver/GCRES.py"
GCRES_REFERENCE = ROOT / ".build/v7-readonly-gate-7auh3r6m/matching-GCRES/result.png"
ZIP_SHA256 = "133ed6d6fb484e1e62044b1662f6b8a3ebac475a33e9c2d75e31342adc93a01f"
GCRES_SHA256 = "eae66e42977b73047b1b0ddd847658a82c59e169d9044fb6d5281175804b6fca"
GDNEXT_SHA256 = "ff9411e85be32e8c2d5734bcaa563d704c6cd9a1f3fad5342569a74be4b20126"
DEVICE_IDENTITY_SHA256 = "d36949b2d1cc503bf7a8eaaccd600ae26402c6b793cf28fef50f101e0e5e7d4c"
ORDER = ("EVCKPA", "EVSB", "EVSC", "EVSD", "EVSA")
EXPECTED_GCRES = ("GCHOOK 42 14 16521492 4096 0x3b3f6da3",
                  "GCSPACE 16517352 1",
                  "GCAPPS 16531896 16530316 16526176")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checked_path(base: Path, declared: str, pattern: str) -> Path:
    parts = declared.replace("\\", "/").split("/")
    if (len(parts) != 3 or parts[:2] != [".build", base.name] or
            not re.fullmatch(pattern, parts[2])):
        raise RuntimeError(f"unsafe package path: {declared}")
    return base / parts[2]


def package() -> dict:
    local = verify_local()
    zipped = verify_zip(ZIP)
    if (local["files"] != 63 or zipped["sha256"] != ZIP_SHA256 or
            digest(GCRES.read_bytes()) != GCRES_SHA256 or
            digest((PACKAGE / "GDNEXT.py").read_bytes()) != GDNEXT_SHA256):
        raise RuntimeError("v7 package or read-only gate differs")
    with zipfile.ZipFile(ZIP) as archive:
        packaged_index = json.loads(archive.read("resident-v7-local-index.json"))
    local_index = json.loads((ROOT / ".build/resident-v7-local-index.json").read_text())
    if packaged_index != local_index:
        raise RuntimeError("local v7 package differs from pinned ZIP index")
    stages = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    wrappers = json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    by_index = {item["index"]: item for item in stages["stages"]}
    indices = [item["index"] for item in stages["stages"]]
    if (stages["source_record_fnv"] != "0x3b3f6da3" or
            stages["target_name"] != "GCFIXD" or
            stages["target_data_vma"] != 16505064 or
            stages["target_header_vma"] != 16517352 or
            len(indices) != 41 or len(by_index) != 41 or indices != sorted(indices) or
            indices[-3:] != [48, 49, 50] or
            wrappers["source_hook_data_sha256"] != stages["target_data_sha256"] or
            tuple(wrappers["transfer_order"]) != ORDER or
            [item["name"] for item in wrappers["records"]] != list(ORDER)):
        raise RuntimeError("v7 stage or wrapper layout differs")
    for item in stages["stages"]:
        path = checked_path(PACKAGE, item["program"],
                            r"stage-\d\d-(?:data|header-tail|header-magic|retire)\.py")
        if digest(path.read_bytes()) != item["program_sha256"]:
            raise RuntimeError(f"stage {item['index']} differs")
    client = load_client()
    for item in wrappers["records"]:
        path = checked_path(BUNDLE, item["wrapper"],
                            r"(?:EVCKPA|EVSB|EVSC|EVSD|EVSA)\.8py2")
        raw = path.read_bytes()
        payload = client.cbor_loads(raw[:-2], reject_duplicate_keys=True)
        if (path.stem != item["name"] or digest(raw) != item["wrapper_sha256"] or
                client.evo_checksum(raw[:-2]) != int.from_bytes(raw[-2:], "big") or
                payload["metaData"].get("type") != 15 or
                payload["metaData"].get("flags") != 1 or
                not isinstance(payload.get("data"), bytes)):
            raise RuntimeError(f"wrapper {item['name']} differs")
    return {"stages": stages, "wrappers": wrappers, "indices": indices,
            "by_index": by_index, "client": client}


def checked_identity(info_text: str, expected: str = DEVICE_IDENTITY_SHA256) -> str:
    info = parse_info(info_text)
    fingerprint = digest(json.dumps(identity(info), sort_keys=True).encode())
    if fingerprint != expected:
        raise RuntimeError("device identity differs from reviewed backup")
    return fingerprint


def next_index(status: int, indices: list[int]) -> int | None:
    if status == 128:
        return None
    index = status - 64
    if index not in indices:
        raise RuntimeError(f"unsupported GDNEXT progress {status}")
    return index


class Journal:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, event: str, **fields) -> None:
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"event": event, **fields}, sort_keys=True) + "\n")

    def pending(self, start: str, done: str, field: str):
        if not self.path.exists():
            return None
        pending = None
        for line in self.path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row.get("event") == start:
                pending = row[field]
            elif row.get("event") == done and row.get(field) == pending:
                pending = None
        return pending


class Controller:
    def __init__(self, backend, journal: Journal, metadata: dict,
                 expected_identity: str = DEVICE_IDENTITY_SHA256):
        self.backend = backend
        self.journal = journal
        self.metadata = metadata
        self.expected_identity = expected_identity

    def gate(self, *, fresh: bool) -> int:
        fingerprint = checked_identity(self.backend.info(), self.expected_identity)
        status = self.backend.gdnext()
        self.journal.record("read_only_status", identity=fingerprint, gdnext=status)
        if fresh:
            if status != 64:
                raise RuntimeError("fresh v7 gate needs GDNEXT 64")
            lines = tuple(self.backend.gcres())
            self.journal.record("read_only_gcres", lines=list(lines))
            if lines != EXPECTED_GCRES:
                raise RuntimeError("independent GCRES layout or erased span differs")
        else:
            next_index(status, self.metadata["indices"])
        return status

    def recheck_identity(self) -> None:
        checked_identity(self.backend.info(), self.expected_identity)

    def stages(self, *, fresh: bool, limit: int | None = None) -> int:
        status = self.gate(fresh=fresh)
        indices = self.metadata["indices"]
        pending = self.journal.pending("before_stage", "stage_boundary_ok", "index")
        if pending is not None:
            current = next_index(status, indices)
            if current == pending:
                raise RuntimeError(f"stage {pending} is ambiguous and did not advance; inspect before retry")
            if current is not None and indices.index(current) < indices.index(pending):
                raise RuntimeError("GDNEXT regressed behind an ambiguous stage")
            self.journal.record("ambiguous_stage_reconciled", index=pending,
                                gdnext=status)
            self.journal.record("stage_boundary_ok", index=pending)
        completed = 0
        while (index := next_index(status, indices)) is not None:
            if limit is not None and completed >= limit:
                break
            item = self.metadata["by_index"][index]
            path = checked_path(PACKAGE, item["program"],
                                r"stage-\d\d-(?:data|header-tail|header-magic|retire)\.py")
            self.recheck_identity()
            self.journal.record("before_stage", index=index,
                                program_sha256=item["program_sha256"])
            try:
                result = self.backend.stage(index, path)
            except Exception as exc:
                self.journal.record("ambiguous_stage", index=index, error=str(exc))
                raise RuntimeError(f"stage {index} ambiguous; probe on a new run, never auto-retry") from exc
            self.journal.record("stage_result", index=index, result=result)
            if result != "NATIVE 42":
                raise RuntimeError(f"stage {index} did not report NATIVE 42")
            following = indices[indices.index(index) + 1] if index != indices[-1] else None
            observed = self.backend.gdnext()
            self.journal.record("stage_postflight", index=index, gdnext=observed)
            if observed != (128 if following is None else 64 + following):
                raise RuntimeError(f"stage {index} postflight differs")
            self.journal.record("stage_boundary_ok", index=index)
            status = observed
            completed += 1
        if status == 128:
            if not self.backend.gcdpost():
                raise RuntimeError("GCFIXD postflight differs")
            self.journal.record("gcfixd_postflight_ok")
        return status

    def wrappers(self) -> tuple[str, ...]:
        checked_identity(self.backend.info(), self.expected_identity)
        if self.backend.gdnext() != 128 or not self.backend.gcdpost():
            raise RuntimeError("GCFIXD is not complete")
        records = self.metadata["wrappers"]["records"]
        existing = self.backend.archive_names().intersection(ORDER)
        prefix = set(ORDER[:len(existing)])
        if existing != prefix:
            raise RuntimeError("existing wrapper records are not a complete prefix")
        pending = self.journal.pending("before_wrapper_transfer",
                                       "wrapper_boundary_ok", "name")
        if pending is not None and pending not in existing:
            raise RuntimeError(f"{pending} transfer ambiguous and absent; inspect before retry")
        for item in records[:len(existing)]:
            if not self.backend.verify_export(item, self.metadata["client"]):
                raise RuntimeError(f"existing {item['name']} wrapper differs")
        if pending is not None:
            self.journal.record("ambiguous_wrapper_reconciled", name=pending)
            self.journal.record("wrapper_boundary_ok", name=pending)
        for item in records[len(existing):]:
            name = item["name"]
            path = checked_path(BUNDLE, item["wrapper"],
                                r"(?:EVCKPA|EVSB|EVSC|EVSD|EVSA)\.8py2")
            self.recheck_identity()
            self.journal.record("before_wrapper_transfer", name=name,
                                wrapper_sha256=item["wrapper_sha256"])
            try:
                self.backend.transfer_wrapper(name, path)
            except Exception as exc:
                self.journal.record("ambiguous_wrapper_transfer", name=name,
                                    error=str(exc))
                raise RuntimeError(f"{name} transfer ambiguous; inspect Archive before resuming") from exc
            self.journal.record("wrapper_transfer_returned", name=name)
            observed = self.backend.archive_names().intersection(ORDER)
            expected = set(ORDER[:ORDER.index(name) + 1])
            if observed != expected or not self.backend.verify_export(item, self.metadata["client"]):
                raise RuntimeError(f"{name} boundary did not match exact wrapper bytes")
            self.journal.record("wrapper_boundary_ok", name=name)
        return ORDER


class DesktopUsb(Usb):
    """Future physical adapter, deliberately unreachable from the CLI.

    Every writer goes through the parent Usb journal and strict result capture.
    Unknown screen text fails closed. This class is exercised with a fake
    transport; its physical path remains unapproved.
    """

    def __init__(self, port: str, journal_dir: Path):
        super().__init__(port, journal_dir, PACKAGE)

    def info(self) -> str:
        return self.call("--get-info")

    def gdnext(self) -> int:
        path = self.run_program(PACKAGE / "GDNEXT.py", "GDNEXT", "v7-status")
        value = decode(path)
        self.cleanup("GDNEXT")
        return value

    def gcres(self) -> tuple[str, ...]:
        path = self.run_program(GCRES, "GCRES", "v7-independent-gcres")
        with Image.open(path) as source, Image.open(GCRES_REFERENCE) as expected:
            actual_mask = text_mask(source.convert("RGB"), (5, 100, 315, 190))
            expected_mask = text_mask(expected.convert("RGB"), (5, 100, 315, 190))
        if actual_mask != expected_mask:
            raise RuntimeError(f"GCRES display differs from clean layout: {path}")
        self.cleanup("GCRES")
        return EXPECTED_GCRES

    def stage(self, index: int, path: Path) -> str:
        name = f"GD{index:02d}"
        result = self.run_program(path, name, f"v7-stage-{index:02d}")
        self.native42(result)
        self.cleanup(name)
        return "NATIVE 42"

    def gcdpost(self) -> bool:
        result = self.run_program(PACKAGE / "GCDPOST.py", "GCDPOST", "v7-gcdpost")
        self.native42(result)
        self.cleanup("GCDPOST")
        return True

    def archive_names(self) -> set[str]:
        names: set[str] = set()
        for line in self.call("--list-files").splitlines():
            match = re.fullmatch(
                r"\s*([A-Z][A-Z0-9]{0,7})\s+type=\s*15\s+size=\s*\d+\s+ARC\s*",
                line)
            if match:
                if match[1] in names:
                    raise RuntimeError(f"duplicate archived Python name: {match[1]}")
                names.add(match[1])
        return names

    def verify_export(self, item: dict, client) -> bool:
        name = item["name"]
        path = self.journal_dir / f"v7-{name}-export.8py2"
        self.call("--get-file", name, "15", str(path))
        raw = path.read_bytes()
        wrapper = checked_path(BUNDLE, item["wrapper"],
                               r"(?:EVCKPA|EVSB|EVSC|EVSD|EVSA)\.8py2")
        expected = client.cbor_loads(wrapper.read_bytes()[:-2], reject_duplicate_keys=True)
        actual = client.cbor_loads(raw[:-2], reject_duplicate_keys=True)
        okay = (client.evo_checksum(raw[:-2]) == int.from_bytes(raw[-2:], "big") and
                actual.get("metaData", {}).get("type") == 15 and
                actual.get("metaData", {}).get("name") ==
                expected.get("metaData", {}).get("name") and
                actual.get("data") == expected.get("data"))
        self.record({"event": "v7_export_checked", "name": name,
                     "sha256": digest(raw), "matched": okay})
        return okay

    def transfer_wrapper(self, name: str, path: Path) -> None:
        self.call("--send-file", str(path), "archive")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true",
                        help="reserved; physical writes are disabled")
    parser.add_argument("--probe", action="store_true",
                        help="reserved; physical USB is disabled pending current gate review")
    args = parser.parse_args()
    if args.install or args.probe:
        parser.error("v7 physical USB mode disabled pending GDNEXT and backup review")
    metadata = package()
    print(json.dumps({"mode": "offline verified package", "stages": len(metadata["indices"]),
                      "wrappers": list(ORDER), "zip_sha256": ZIP_SHA256,
                      "physical_usb_enabled": False}, indent=2))


if __name__ == "__main__":
    main()
