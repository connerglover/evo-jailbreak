"""Offline-verified v7 controller with one gated physical stage-zero path.

The Controller accepts a transport with the same small interface as DesktopUsb,
which lets fake and guest-backed tests exercise the complete state machine.
General installation and later writer stages are disabled. Stage zero uses
the reviewed physical GCRES/GDNEXT journal and manual RAM cleanup boundaries.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import time
import uuid
import zipfile

from PIL import Image

from audit_launcher_registry import ROOT
from materialize_resident_v7 import verify_local, verify_zip
from preflight_resident_v6_usb import (
    BASELINE_INDEX, baseline, identity, parse_directory, parse_info,
)
from resident_status_ocr import decode
from run_resident_distinct_usb import (
    FILE_MANAGER_REFERENCE, NATIVE42_REFERENCE, REFERENCE_SHA256, Usb, text_mask,
)
from usb_client import load_client


PACKAGE = ROOT / ".build/resident-distinct-postgc-candidate-v7"
BUNDLE = ROOT / ".build/resident-bundle-usb-v7"
ZIP = ROOT / ".build/evo-sdk-release-v7-candidate.zip"
GCRES = ROOT / "deliver/GCRES.py"
GCRES_REFERENCE = ROOT / ".build/v7-readonly-gate-7auh3r6m/matching-GCRES/result.png"
ZIP_SHA256 = "133ed6d6fb484e1e62044b1662f6b8a3ebac475a33e9c2d75e31342adc93a01f"
GCRES_SHA256 = "eae66e42977b73047b1b0ddd847658a82c59e169d9044fb6d5281175804b6fca"
GDNEXT_SHA256 = "ff9411e85be32e8c2d5734bcaa563d704c6cd9a1f3fad5342569a74be4b20126"
GCRES_REFERENCE_SHA256 = "810169589469b015cb543777b9c61f5cc5d4291043e8848a8a374b0ba5d45491"
DEVICE_IDENTITY_SHA256 = "d36949b2d1cc503bf7a8eaaccd600ae26402c6b793cf28fef50f101e0e5e7d4c"
PHYSICAL_PROBE_DIR = ROOT / ".build/usb-control/v7-hardware-probe-2026-12-29-a"
PHYSICAL_PROBE_EVENTS = (
    ("gcres_probe_ok", "2a627ce222215dc07bc7cc936134a9af4a150a7f174b98ae77401ffa6ac42d31",
     "36034698cc598df6fc7bb89453f25a24edbdb3ae2841170dadba7d816642e183"),
    ("gdnext_probe_ok", "e9686e0963f162c23ae3d277bba2a645158ec999e869f4f696a406e38f8343dc",
     "662a15c9835ba75c830446d6401c52699e1062f634af0801150bffdad49ced47"),
)
ORDER = ("EVCKPA", "EVSB", "EVSC", "EVSD", "EVSA")
EXPORTS = {
    # Guest USB normalizes the token name with one trailing zero token. These
    # hashes are checksummed exports, not the transfer-wrapper hashes.
    "EVCKPA": (196, "fc420c1403ad9a21bf71874782a081efe91eacd9ed5a395396c412549e86a6a9"),
    "EVSB": (14851, "4823c38a58fb750d4a17d055cd7e5fd2edb9917f01612e9ccf40daa9c3107f5f"),
    "EVSC": (15235, "300293b8bcf28e5eba524bae55e20a2e063deeb43092eac10e883ec39f47b04a"),
    "EVSD": (15267, "aa5d291e97c89e359ee2fd03bb7334f67887907241c727e2e158a16cd18a0719"),
    "EVSA": (15395, "6818edc3f8bce5be095c1dfef8a45e9aea80b1e0fa58096137e0337952ba2404"),
}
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
            digest((PACKAGE / "GDNEXT.py").read_bytes()) != GDNEXT_SHA256 or
            digest(GCRES_REFERENCE.read_bytes()) != GCRES_REFERENCE_SHA256 or
            digest(FILE_MANAGER_REFERENCE.read_bytes()) != REFERENCE_SHA256["file_manager"] or
            digest(NATIVE42_REFERENCE.read_bytes()) != REFERENCE_SHA256["native42"]):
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

    def events(self) -> list[dict]:
        if not self.path.exists():
            return []
        rows = []
        previous = "0" * 64
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                claim = row.pop("hash")
                expected = digest((previous + json.dumps(row, sort_keys=True)).encode())
                if row.get("seq") != len(rows) or row.get("prev") != previous or claim != expected:
                    raise ValueError("journal hash chain differs")
                row["hash"] = claim
            except (ValueError, KeyError, TypeError) as exc:
                raise RuntimeError("v7 journal is corrupt; do not resume") from exc
            previous = claim
            rows.append(row)
        return rows

    def bind(self, device_identity: str,
             package_sha256: str = ZIP_SHA256) -> None:
        rows = self.events()
        if rows:
            if (rows[0].get("event") != "session_bound" or
                    rows[0].get("package_sha256") != package_sha256 or
                    rows[0].get("device_identity_sha256") != device_identity):
                raise RuntimeError("v7 journal is bound to another package or device")
        else:
            self.record("session_bound", package_sha256=package_sha256,
                        device_identity_sha256=device_identity)

    def record(self, event: str, **fields) -> None:
        rows = self.events()
        previous = rows[-1]["hash"] if rows else "0" * 64
        value = {"seq": len(rows), "prev": previous, "event": event, **fields}
        value["hash"] = digest((previous + json.dumps(value, sort_keys=True)).encode())
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(value, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    def has(self, event: str) -> bool:
        return any(row.get("event") == event for row in self.events())

    def pending(self, start: str, done: str, field: str):
        pending = None
        for row in self.events():
            if row.get("event") == start:
                pending = row[field]
            elif row.get("event") == done and row.get(field) == pending:
                pending = None
        return pending


@contextmanager
def stage_lock(directory: Path):
    """Leave a lock on process loss so an uncertain writer cannot be replayed."""
    path = directory / "v7-stage.lock"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise RuntimeError("v7 stage lock exists; inspect prior invocation") from exc
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(f"pid={os.getpid()}\n")
            stream.flush()
            os.fsync(stream.fileno())
        yield
    finally:
        path.unlink(missing_ok=True)


class Controller:
    def __init__(self, backend, journal: Journal, metadata: dict,
                 expected_identity: str = DEVICE_IDENTITY_SHA256,
                 package_sha256: str = ZIP_SHA256):
        self.backend = backend
        self.journal = journal
        self.metadata = metadata
        self.expected_identity = expected_identity
        self.journal.bind(expected_identity, package_sha256)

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
        self.check_backup(())
        return status

    def recheck_identity(self) -> None:
        checked_identity(self.backend.info(), self.expected_identity)

    def check_backup(self, extra: tuple[str, ...]) -> None:
        if not self.backend.verify_visible_backup(extra, self.metadata["wrappers"]):
            raise RuntimeError("visible Archive backup differs from reviewed exports")
        self.journal.record("visible_backup_checked", extra=list(extra))

    def require_completed_probe(self, expected_events=PHYSICAL_PROBE_EVENTS) -> None:
        events = self.journal.events()
        if len(events) < 3 or events[0]["event"] != "session_bound":
            raise RuntimeError("stage zero needs the completed physical probe journal")
        for row, (event, event_hash, screen_hash) in zip(events[1:3], expected_events):
            path = Path(row.get("screenshot", ""))
            if (row.get("event") != event or row.get("hash") != event_hash or
                    row.get("sha256") != screen_hash or
                    row.get("identity") != self.expected_identity or
                    not path.is_file() or digest(path.read_bytes()) != screen_hash):
                raise RuntimeError("reviewed physical probe event or screenshot differs")
        if events[2].get("value") != 64 or decode(Path(events[2]["screenshot"])) != 64:
            raise RuntimeError("reviewed physical GDNEXT is not 64")

    def manual_stage_zero(self, phase: str,
                          expected_events=PHYSICAL_PROBE_EVENTS) -> dict:
        """Exactly one stage-zero writer, with manual RAM cleanup at boundaries."""
        if phase not in ("gcres", "preflight", "write", "postflight"):
            raise RuntimeError("unknown stage-zero phase")
        self.require_completed_probe(expected_events)
        events = self.journal.events()
        if phase in ("gcres", "preflight") and any(
                row["event"] == "stage_zero_writer_started" for row in events):
            raise RuntimeError("stage-zero writer already started in this journal")
        if phase == "write" and any(row["event"] == "stage_zero_writer_started"
                                     for row in events):
            raise RuntimeError("stage-zero writer cannot be retried")
        if phase == "postflight" and any(row["event"] == "stage_zero_boundary_ok"
                                          for row in events):
            raise RuntimeError("stage-zero postflight already completed")
        checked_identity(self.backend.info(), self.expected_identity)
        self.check_backup(())
        if self.backend.ram_python_names():
            raise RuntimeError("RAM Python directory is not empty; remove only the prior probe")
        stage = self.metadata["by_index"][0]
        program = checked_path(PACKAGE, stage["program"],
                               r"stage-00-data\.py")
        if phase == "gcres":
            lines, screen = self.backend.gcres_no_cleanup()
            if tuple(lines) != EXPECTED_GCRES:
                raise RuntimeError("fresh stage-zero GCRES layout or erased span differs")
            self.journal.record("stage_zero_gcres_ok", lines=list(lines),
                                screenshot=str(screen), sha256=digest(screen.read_bytes()),
                                at_utc=datetime.now(timezone.utc).timestamp())
            return {"state": "awaiting_manual_GCRES_cleanup", "next": "preflight",
                    "flash_writer_used": False}
        fresh_gcres = next((row for row in reversed(events)
                            if row["event"] == "stage_zero_gcres_ok"), None)
        if fresh_gcres is None:
            raise RuntimeError("stage zero needs a fresh independent GCRES first")
        gcres_screen = Path(fresh_gcres["screenshot"])
        if (tuple(fresh_gcres["lines"]) != EXPECTED_GCRES or
                not gcres_screen.is_file() or
                digest(gcres_screen.read_bytes()) != fresh_gcres["sha256"] or
                (phase != "postflight" and not 0 <=
                 datetime.now(timezone.utc).timestamp() - fresh_gcres["at_utc"] <= 600)):
            raise RuntimeError("fresh stage-zero GCRES evidence changed or expired")
        if phase == "preflight":
            status, screen = self.backend.status_no_cleanup("preflight")
            if status != 64:
                raise RuntimeError(f"stage-zero preflight needs GDNEXT 64, got {status}")
            self.journal.record("stage_zero_preflight_ok", status=status,
                                screenshot=str(screen), sha256=digest(screen.read_bytes()),
                                at_utc=datetime.now(timezone.utc).timestamp())
            return {"state": "awaiting_manual_GDNEXT_cleanup", "next": "write",
                    "stage": 0, "flash_writer_used": False}
        latest = next((row for row in reversed(events)
                       if row["event"] == "stage_zero_preflight_ok"), None)
        if latest is None:
            raise RuntimeError("stage-zero write needs a fresh GDNEXT preflight")
        prior = Path(latest["screenshot"])
        if (latest.get("status") != 64 or not prior.is_file() or
                digest(prior.read_bytes()) != latest["sha256"] or decode(prior) != 64):
            raise RuntimeError("stage-zero preflight screenshot changed")
        if phase == "write":
            age = datetime.now(timezone.utc).timestamp() - latest["at_utc"]
            if not 0 <= age <= 300:
                raise RuntimeError("stage-zero preflight is older than five minutes")
            self.journal.record("stage_zero_writer_started", index=0,
                                program_sha256=stage["program_sha256"])
            try:
                result, screen = self.backend.stage_no_cleanup(0, program)
            except Exception as exc:
                self.journal.record("stage_zero_writer_ambiguous", error=str(exc))
                raise RuntimeError("stage-zero result ambiguous; do not retry writer") from exc
            if result != "NATIVE 42":
                raise RuntimeError("stage-zero result differed from NATIVE 42")
            self.journal.record("stage_zero_writer_result", result=result,
                                screenshot=str(screen), sha256=digest(screen.read_bytes()))
            return {"state": "awaiting_manual_GD00_cleanup", "next": "postflight",
                    "stage": 0, "flash_writer_used": True}
        result = next((row for row in reversed(events)
                       if row["event"] == "stage_zero_writer_result"), None)
        if result is None:
            raise RuntimeError("stage-zero postflight requires confirmed NATIVE 42 result")
        writer_screen = Path(result["screenshot"])
        if not writer_screen.is_file() or digest(writer_screen.read_bytes()) != result["sha256"]:
            raise RuntimeError("saved stage-zero result screenshot changed")
        status, screen = self.backend.status_no_cleanup("postflight")
        self.journal.record("stage_zero_postflight_observed", status=status,
                            screenshot=str(screen), sha256=digest(screen.read_bytes()))
        if status != 65:
            raise RuntimeError(f"stage-zero postflight needs GDNEXT 65, got {status}")
        self.check_backup(())
        self.journal.record("stage_zero_boundary_ok", index=0, gdnext=65)
        return {"state": "stage_zero_complete", "stage": 0,
                "GDNEXT": 65, "RAM_program_left_for_manual_cleanup": True}

    def stages(self, *, fresh: bool, limit: int = 1) -> int:
        if limit != 1:
            raise RuntimeError("v7 permits one guarded stage per supervised invocation")
        if not fresh and not self.journal.has("read_only_status"):
            raise RuntimeError("resume requires the existing device-bound v7 journal")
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
            if completed >= limit:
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
            self.check_backup(())
            self.journal.record("stage_boundary_ok", index=index)
            status = observed
            completed += 1
        if status == 128:
            if not self.backend.gcdpost():
                raise RuntimeError("GCFIXD postflight differs")
            self.journal.record("gcfixd_postflight_ok")
        return status

    def wrappers(self) -> dict:
        if not self.journal.has("gcfixd_postflight_ok"):
            raise RuntimeError("wrapper phase requires the device-bound GCFIXD stage journal")
        checked_identity(self.backend.info(), self.expected_identity)
        records = self.metadata["wrappers"]["records"]
        existing = self.backend.archive_names().intersection(ORDER)
        prefix = set(ORDER[:len(existing)])
        if existing != prefix:
            raise RuntimeError("existing wrapper records are not a complete prefix")
        self.check_backup(ORDER[:len(existing)])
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
        if len(existing) == len(ORDER):
            self.journal.record("all_wrappers_present", next="supervised_reset_then_finalize")
            return {"state": "awaiting_reset_and_gccpost", "transferred": list(ORDER)}
        if self.backend.gdnext() != 128 or not self.backend.gcdpost():
            raise RuntimeError("GCFIXD is not complete")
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
            self.check_backup(ORDER[:ORDER.index(name) + 1])
            self.journal.record("wrapper_boundary_ok", name=name)
        self.journal.record("all_wrappers_present", next="supervised_reset_then_finalize")
        return {"state": "awaiting_reset_and_gccpost", "transferred": list(ORDER)}

    def finalize(self) -> dict:
        """Confirm the callback only after a separately supervised RAM reset."""
        if not self.journal.has("all_wrappers_present"):
            raise RuntimeError("finalization requires the device-bound wrapper journal")
        checked_identity(self.backend.info(), self.expected_identity)
        records = self.metadata["wrappers"]["records"]
        if self.backend.archive_names().intersection(ORDER) != set(ORDER):
            raise RuntimeError("all five v7 wrapper records are required before finalization")
        for item in records:
            if not self.backend.verify_export(item, self.metadata["client"]):
                raise RuntimeError(f"{item['name']} wrapper changed before finalization")
        self.check_backup(ORDER)
        self.journal.record("before_gccpost", expected="GCFIXC active after supervised reset")
        if not self.backend.gccpost():
            raise RuntimeError("GCFIXC postflight differs; no completed install reported")
        self.journal.record("gcfixc_postflight_ok")
        return {"state": "complete", "GCFIXC_postflight": True}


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

    def run_program(self, program: Path, name: str, label: str) -> Path:
        # A repeated read-only phase must never replace an image named in a
        # previous durable journal event.
        label = f"{label}-{uuid.uuid4().hex}"
        if self.ram_python_names():
            raise RuntimeError("RAM Python directory is not empty; inspect before retrying")
        self.record({"event": "before_transfer", "label": label,
                     "program": str(program), "sha256": digest(program.read_bytes())})
        self.call(str(program), name)
        if self.ram_python_names() != [name]:
            raise RuntimeError(f"{label}: transfer did not leave one RAM program")
        self.call("--keys", "0x1F", "0x01", "0x09")
        time.sleep(3)
        selected = self.screenshot(self.journal_dir / f"{label}-selected.png")
        if digest(FILE_MANAGER_REFERENCE.read_bytes()) != REFERENCE_SHA256["file_manager"]:
            raise RuntimeError("File Manager screenshot reference differs")
        with Image.open(FILE_MANAGER_REFERENCE) as source:
            reference = source.convert("RGB")
        blue = selected.getpixel((5, 40))
        if (text_mask(selected, (0, 0, 125, 23)) !=
                text_mask(reference, (0, 0, 125, 23)) or
                not (blue[0] < 16 and blue[1] >= 80 and blue[2] >= 180)):
            raise RuntimeError(f"{label}: Python File Manager selection changed")
        self.record({"event": "before_run", "label": label})
        self.call("--key", "0x35")
        time.sleep(2)
        path = self.journal_dir / f"{label}-result.png"
        self.screenshot(path)
        self.record({"event": "result_captured", "label": label,
                     "screenshot": str(path), "sha256": digest(path.read_bytes())})
        return path

    def screenshot(self, path: Path) -> Image.Image:
        # The serial client can claim success without replacing a prior file.
        if digest(FILE_MANAGER_REFERENCE.read_bytes()) != REFERENCE_SHA256["file_manager"]:
            raise RuntimeError("File Manager screenshot reference differs")
        path.unlink(missing_ok=True)
        result = super().screenshot(path)
        if not path.is_file():
            raise RuntimeError(f"USB screenshot missing after success: {path}")
        return result

    def native42(self, result: Path) -> None:
        if digest(NATIVE42_REFERENCE.read_bytes()) != REFERENCE_SHA256["native42"]:
            raise RuntimeError("NATIVE 42 screenshot reference differs")
        super().native42(result)

    def gdnext(self) -> int:
        path = self.run_program(PACKAGE / "GDNEXT.py", "GDNEXT", "v7-status")
        value = decode(path)
        self.cleanup("GDNEXT")
        return value

    def status_no_cleanup(self, phase: str) -> tuple[int, Path]:
        if phase not in ("preflight", "postflight"):
            raise RuntimeError("unknown stage-zero status phase")
        path = self.run_program(PACKAGE / "GDNEXT.py", "GDNEXT",
                                f"v7-stage0-{phase}-status")
        return decode(path), path

    def gcres_no_cleanup(self) -> tuple[tuple[str, ...], Path]:
        path = self.run_program(GCRES, "GCRES", "v7-stage0-fresh-gcres")
        self.check_gcres_screen(path)
        return EXPECTED_GCRES, path

    def gcres(self) -> tuple[str, ...]:
        path = self.run_program(GCRES, "GCRES", "v7-independent-gcres")
        self.check_gcres_screen(path)
        self.cleanup("GCRES")
        return EXPECTED_GCRES

    def check_gcres_screen(self, path: Path) -> None:
        if digest(GCRES_REFERENCE.read_bytes()) != GCRES_REFERENCE_SHA256:
            raise RuntimeError("GCRES clean-layout screenshot reference differs")
        with Image.open(path) as source, Image.open(GCRES_REFERENCE) as expected:
            actual_mask = text_mask(source.convert("RGB"), (5, 100, 315, 190))
            expected_mask = text_mask(expected.convert("RGB"), (5, 100, 315, 190))
        if actual_mask != expected_mask:
            raise RuntimeError(f"GCRES display differs from clean layout: {path}")

    def stage(self, index: int, path: Path) -> str:
        name = f"GD{index:02d}"
        result = self.run_program(path, name, f"v7-stage-{index:02d}")
        self.native42(result)
        self.cleanup(name)
        return "NATIVE 42"

    def stage_no_cleanup(self, index: int, path: Path) -> tuple[str, Path]:
        if index != 0:
            raise RuntimeError("physical CLI permits stage zero only")
        result = self.run_program(path, "GD00", "v7-stage-zero")
        self.native42(result)
        return "NATIVE 42", result

    def gcdpost(self) -> bool:
        result = self.run_program(PACKAGE / "GCDPOST.py", "GCDPOST", "v7-gcdpost")
        self.native42(result)
        self.cleanup("GCDPOST")
        return True

    def gccpost(self) -> bool:
        result = self.run_program(BUNDLE / "GCCPOST.py", "GCCPOST", "v7-gccpost")
        self.native42(result)
        self.cleanup("GCCPOST")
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

    def verify_visible_backup(self, extra: tuple[str, ...], manifest: dict) -> bool:
        """Re-export every reviewed visible variable around Archive writes."""
        client = load_client()
        expected = baseline(BASELINE_INDEX, client)
        wrapper_rows = {item["name"]: item for item in manifest["records"]}
        if any(name not in wrapper_rows for name in extra):
            raise RuntimeError("unrecognized wrapper in Archive backup gate")
        first_info = parse_info(self.call("--get-info"))
        first_rows = parse_directory(self.call("--list-files"))
        visible = {(name, kind, size) for name, kind, size, place in first_rows
                   if place == "ARC"}
        wanted = {(name, item["type"], item["size"])
                  for name, item in expected.items()}
        # Archive record lengths include the eight-byte Python object prefix;
        # the USB directory reports the source payload size instead.
        wanted.update((name, 15, wrapper_rows[name]["archive_length"] - 8)
                      for name in extra)
        if visible != wanted:
            raise RuntimeError("visible Archive directory differs from backup and wrapper prefix")
        for name, item in sorted(expected.items()):
            path = self.journal_dir / f"baseline-{name}-{uuid.uuid4().hex}.bin"
            self.call("--get-file", name, str(item["type"]), str(path))
            if not path.is_file():
                raise RuntimeError(f"backup export {name} was not written")
            raw = path.read_bytes()
            if (len(raw) != item["bytes"] or digest(raw) != item["sha256"] or
                    client.evo_checksum(raw[:-2]) != int.from_bytes(raw[-2:], "big")):
                raise RuntimeError(f"backup export {name} changed")
        second_rows = parse_directory(self.call("--list-files"))
        second_info = parse_info(self.call("--get-info"))
        if first_rows != second_rows or identity(first_info) != identity(second_info):
            raise RuntimeError("visible Archive or device identity drifted during backup")
        self.record({"event": "v7_visible_backup_verified", "count": len(expected),
                     "wrapper_prefix": list(extra)})
        return True

    def verify_export(self, item: dict, client) -> bool:
        name = item["name"]
        path = self.journal_dir / f"v7-{name}-{uuid.uuid4().hex}-export.8py2"
        if path.exists():
            raise RuntimeError(f"{name} export path unexpectedly exists")
        self.call("--get-file", name, "15", str(path))
        if not path.is_file():
            raise RuntimeError(f"{name} export missing after USB success")
        raw = path.read_bytes()
        if len(raw) < 3:
            raise RuntimeError(f"{name} export is too short")
        wrapper = checked_path(BUNDLE, item["wrapper"],
                               r"(?:EVCKPA|EVSB|EVSC|EVSD|EVSA)\.8py2")
        expected_raw = wrapper.read_bytes()
        expected = client.cbor_loads(expected_raw[:-2], reject_duplicate_keys=True)
        actual = client.cbor_loads(raw[:-2], reject_duplicate_keys=True)
        actual_name = client.directory_display_name({
            "type": 15, "tokName": actual.get("metaData", {}).get("name")})
        expected_name = client.directory_display_name({
            "type": 15, "tokName": expected.get("metaData", {}).get("name")})
        expected_length, expected_hash = EXPORTS[name]
        okay = (len(raw) == expected_length and digest(raw) == expected_hash and
                client.evo_checksum(raw[:-2]) == int.from_bytes(raw[-2:], "big") and
                actual.get("metaData", {}).get("type") == 15 and
                actual.get("metaData", {}).get("flags") == 1 and
                actual.get("metaData", {}).get("version") == 1 and
                actual_name == expected_name == name and
                actual.get("version") == expected.get("version") == 1 and
                actual.get("size") == expected.get("size") ==
                len(actual.get("data", b"")) and
                actual.get("data") == expected.get("data"))
        self.record({"event": "v7_export_checked", "name": name,
                     "sha256": digest(raw), "matched": okay})
        return okay

    def transfer_wrapper(self, name: str, path: Path) -> None:
        self.call("--send-file", str(path), "archive")


def read_only_probe(usb: DesktopUsb, journal: Journal, phase: str,
                    expected_identity: str = DEVICE_IDENTITY_SHA256) -> dict:
    """One physical read-only probe; leave its RAM variable for manual cleanup."""
    if phase not in ("gcres", "gdnext"):
        raise RuntimeError("unknown v7 read-only phase")
    journal.bind(expected_identity)
    fingerprint = checked_identity(usb.info(), expected_identity)
    usb.verify_visible_backup((), json.loads((BUNDLE / "manifest.json").read_text()))
    if usb.ram_python_names():
        raise RuntimeError("RAM Python directory is not empty; remove probe manually")
    if phase == "gcres":
        if journal.has("gcres_probe_ok"):
            raise RuntimeError("GCRES already recorded in this journal")
        result = usb.run_program(GCRES, "GCRES", "v7-readonly-gcres")
        usb.check_gcres_screen(result)
        value = list(EXPECTED_GCRES)
        journal.record("gcres_probe_ok", identity=fingerprint,
                       screenshot=str(result), sha256=digest(result.read_bytes()))
    else:
        if not journal.has("gcres_probe_ok") or journal.has("gdnext_probe_ok"):
            raise RuntimeError("GDNEXT requires one prior clean GCRES in this journal")
        earlier = next(row for row in journal.events()
                       if row["event"] == "gcres_probe_ok")
        prior = Path(earlier["screenshot"])
        if not prior.is_file() or digest(prior.read_bytes()) != earlier["sha256"]:
            raise RuntimeError("saved GCRES screenshot differs")
        result = usb.run_program(PACKAGE / "GDNEXT.py", "GDNEXT", "v7-readonly-gdnext")
        value = decode(result)
        if value != 64:
            raise RuntimeError(f"current v7 layout is not at initial stage: GDNEXT {value}")
        journal.record("gdnext_probe_ok", identity=fingerprint, value=value,
                       screenshot=str(result), sha256=digest(result.read_bytes()))
    return {"mode": "read-only v7 probe", "phase": phase, "result": value,
            "journal": str(journal.path), "RAM_program_left_for_manual_cleanup": True,
            "flash_writer_used": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true",
                        help="reserved; general installer is disabled")
    parser.add_argument("--probe", choices=("gcres", "gdnext"),
                        help="run one Archive-read-only probe, leaving its RAM program for manual cleanup")
    parser.add_argument("--stage-one", choices=("gcres", "preflight", "write", "postflight"),
                        help="run one supervised stage-zero phase; RAM cleanup is manual")
    parser.add_argument("--port", help="USB serial port, required with --probe")
    parser.add_argument("--journal-dir", type=Path,
                        help="new directory for GCRES; same directory for subsequent GDNEXT")
    args = parser.parse_args()
    if args.install:
        parser.error("v7 general installer remains disabled; stage zero only")
    if args.probe and args.stage_one:
        parser.error("choose one read-only probe or stage-zero phase")
    metadata = package()
    if args.stage_one:
        if not args.port or not args.journal_dir:
            parser.error("--stage-one requires --port and the completed probe --journal-dir")
        directory = args.journal_dir.resolve()
        if directory != PHYSICAL_PROBE_DIR.resolve() or not directory.is_dir():
            parser.error("stage zero requires the reviewed physical probe journal directory")
        if not (directory / "v7-probe.jsonl").is_file():
            parser.error("reviewed physical probe journal is missing")
        with stage_lock(directory):
            usb = DesktopUsb(args.port, directory)
            journal = Journal(directory / "v7-probe.jsonl")
            controller = Controller(usb, journal, metadata)
            print(json.dumps(controller.manual_stage_zero(args.stage_one), indent=2))
        return
    if args.probe:
        if not args.port or not args.journal_dir:
            parser.error("--probe requires --port and --journal-dir")
        directory = args.journal_dir.resolve()
        if args.probe == "gcres":
            if directory.exists():
                parser.error("GCRES needs a new journal directory")
            directory.mkdir(parents=True)
        elif not directory.is_dir():
            parser.error("GDNEXT needs the existing GCRES journal directory")
        usb = DesktopUsb(args.port, directory)
        journal = Journal(directory / "v7-probe.jsonl")
        print(json.dumps(read_only_probe(usb, journal, args.probe), indent=2))
        return
    if args.port or args.journal_dir:
        parser.error("--port and --journal-dir require --probe")
    print(json.dumps({"mode": "offline verified package", "stages": len(metadata["indices"]),
                      "wrappers": list(ORDER), "zip_sha256": ZIP_SHA256,
                      "general_install_enabled": False,
                      "stage_zero_enabled": True,
                      "read_only_probe_available": True}, indent=2))


if __name__ == "__main__":
    main()
