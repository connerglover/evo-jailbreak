"""Offline stage-indexed v7 data continuation from the GD12 boundary.

Only one reviewed predecessor hash is pinned at a time. GD13 is anchored to
the physical GD12 certificate; GD14 onward refuse until the previous stage's
one-use certificate is independently reviewed and pinned. No physical port
entry or writer is exposed by this module.
"""

from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import tempfile
import time

from audit_launcher_registry import ROOT
from build_resident_v7_block_probe import build as build_probe
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from validate_gd11_recovery_writer import native_result
from validate_gd12_recovery_parent import checked_transport_events, validate as validate_gd11
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_gd12_from_recovery_candidate as gd12
import run_resident_v7_usb as v7


PHYSICAL_CONTINUATION_ENABLED = False
MAX_PROBE_AGE = 300
GD12_BOUNDARY = gd12.BOUNDARY
GD12_CLAIM = gd12.CLAIM
GD12_EVIDENCE = gd12.EVIDENCE
STAGE_ROOT = original.BASE / "v7-data-after-gd12-2026-12-30-a"
REVIEWED_PARENT_SHA256 = {
    13: "55f3d4a94f7dcae6860443856be7d5e40f5f809afd9dbf7e689674a04782be39",
    14: "59173ac4f2808a02d4030e7a6234ecb5f3f058e142fb97dd263ed30890febb5a",
    15: "a5d3c08000d9f6de121eb123e76a09de32bfbb2f95419f39405fcd75c213a78c",
    16: "cd4268223f3f59ee26b818340c7aee547481f0ca474c8d56c7d71f7f26477785",
    17: "fd44dabe18895cfa9f013b8e4a02a656434a5551156d4db60530c3cec3d1a8e7",
    18: "5af47b8860b2613e9386404ccc94710044570750699c1c52a8c8ac3861916570",
    19: "9d15eab31f4cbaf48ea7bf14a3a6b986cb96bc5e84bcc49508aac2f6b63d211b",
    20: "362d364ca6604894b93abd94a476229db555fc11199ad04146e74ebcbf4a342a",
    21: "077118c8cbbc1c948cdc15f4bb594d3632c88f5d6426e0f277375bc6dbbd7fb7",
    22: "d6b3f683c51749fb77971de57488db3e901be785ef447c82a998fcf463fc5e85",
    23: "9229d5452033e0a469761177b98800d11fa9ecfc6db9145f49485ab9ec172ee6",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_output(index: int) -> Path:
    return STAGE_ROOT / f"GD{index:02d}"


def probe_path(index: int) -> Path:
    return ROOT / f".build/v7-next-block-probe-{index:02d}-offline/GDBK{index:02d}.py"


def artifacts(index: int) -> dict:
    metadata = v7.package()
    item = metadata["by_index"].get(index)
    if (index < 13 or index > 47 or item is None or
            item.get("label") != "data" or item.get("bytes") != 256):
        raise RuntimeError("only GD13 through GD47 packaged data stages are supported")
    probe = probe_path(index)
    writer = v7.PACKAGE / f"stage-{index:02d}-data.py"
    if not probe.is_file() or not writer.is_file():
        raise RuntimeError(f"GD{index:02d} requires a saved source-derived probe")
    saved = json.loads((probe.parent / "manifest.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix=f"gd{index:02d}-probe-recheck-",
                                     dir=ROOT / ".build") as name:
        generated = build_probe(index, Path(name) / "probe")
        if (probe.read_bytes() != Path(generated["program"]).read_bytes() or
                any(saved.get(key) != generated[key] for key in
                    ("stage", "program_sha256", "target_vma", "target_sha256",
                     "prefix_sha256", "native_bytes"))):
            raise RuntimeError("independently rebuilt block probe differs")
    if (digest(probe) != saved["program_sha256"] or
            digest(writer) != item["program_sha256"] or
            saved["target_sha256"] != item["content_sha256"] or
            digest(v7.PACKAGE / "GDNEXT.py") != original.GDNEXT_PROGRAM):
        raise RuntimeError("data writer, block probe, or v7 package differs")
    return {"index": index, "probe": probe, "probe_sha256": digest(probe),
            "writer": writer, "writer_sha256": digest(writer),
            "target_sha256": item["content_sha256"],
            "target_vma": item["target_vma"],
            "status_sha256": original.GDNEXT_PROGRAM}


def _historical_observation(row: dict, name: str, expected: int, program: str,
                            evidence: Path, *, after: float = 0) -> float:
    path = Path(row.get("screen", ""))
    at = row.get("captured_at")
    if (row.get("name") != name or row.get("value") != expected or
            row.get("program_sha256") != program or
            row.get("before_run") is not True or
            row.get("result_captured") is not True or
            not path.is_file() or path.resolve().parent != evidence.resolve() or
            digest(path) != row.get("screen_sha256") or
            type(at) not in (float, int) or at < after):
        raise RuntimeError(f"historical {name}={expected} evidence differs")
    decoder = (decode_status if name == "GDNEXT" else
               decode_block if name.startswith("GDBK") else native_result)
    if decoder(path) != expected:
        raise RuntimeError(f"historical {name} screenshot OCR differs")
    return float(at)


def _boundary_paths(index: int) -> tuple[Path, Path, Path]:
    if index == 12:
        return GD12_BOUNDARY, GD12_CLAIM, GD12_EVIDENCE
    folder = stage_output(index)
    return folder / "boundary.json", folder / "claim.json", folder / "evidence"


def reviewed_parent(index: int) -> dict:
    """Check the exact preceding one-use certificate and its evidence chain."""
    previous = index - 1
    expected_sha = REVIEWED_PARENT_SHA256.get(index)
    if expected_sha is None:
        raise RuntimeError(f"GD{previous:02d} certificate is not reviewed/pinned for GD{index:02d}")
    certificate, claim, evidence = _boundary_paths(previous)
    if (not certificate.is_file() or digest(certificate) != expected_sha or
            not claim.is_file() or not evidence.is_dir()):
        raise RuntimeError("exact preceding one-use certificate differs")
    parent = json.loads(certificate.read_text(encoding="utf-8"))
    intent = json.loads(claim.read_text(encoding="utf-8"))
    marker = evidence / (gd12.MARKER if previous == 12 else "stage-marker.json")
    if (not marker.is_file() or
            parent.get("claim_sha256") != digest(claim) or
            parent.get("evidence_marker_sha256") != digest(marker) or
            intent.get("evidence_marker_sha256") != digest(marker) or
            parent.get("device_identity_sha256") != original.IDENTITY or
            parent.get("package_sha256") != v7.ZIP_SHA256 or
            parent.get("archive_exports") != 13 or
            parent.get("GDNEXT") != previous + 65):
        raise RuntimeError("preceding one-use claim, marker, or package differs")
    if previous == 12:
        gd11 = validate_gd11()
        if (parent.get("kind") != "distinct_GD12_after_GDR11_boundary_v1" or
                parent.get("parent_certificate_sha256") != gd11["parent_certificate_sha256"]):
            raise RuntimeError("GD12 boundary is not linked to distinct GDR11 recovery")
        probe_sha = gd12.artifacts.PROBE_SHA256
        writer_sha = gd12.artifacts.WRITER_SHA256
    else:
        # Later boundaries are unlocked one at a time by a new reviewed hash.
        earlier = reviewed_parent(previous)
        if (parent.get("kind") != "v7_data_after_GD12_boundary_v1" or
                parent.get("stage") != previous or
                parent.get("parent_certificate_sha256") != earlier["sha256"]):
            raise RuntimeError("stage certificate does not chain to its predecessor")
        derived = artifacts(previous)
        probe_sha, writer_sha = derived["probe_sha256"], derived["writer_sha256"]
    observations = parent.get("preflight", [])
    if not isinstance(observations, list) or len(observations) != 2:
        raise RuntimeError("predecessor preflight is missing")
    first = _historical_observation(observations[0], "GDNEXT", previous + 64,
                                     original.GDNEXT_PROGRAM, evidence)
    second = _historical_observation(observations[1], f"GDBK{previous:02d}", 42,
                                      probe_sha, evidence, after=first)
    started = parent.get("writer_started_at")
    if (type(started) not in (int, float) or
            not 0 <= started - first <= MAX_PROBE_AGE or
            not 0 <= started - second <= MAX_PROBE_AGE):
        raise RuntimeError("predecessor probes were stale at its write")
    writer_at = _historical_observation(parent.get("writer_result", {}),
                                        f"GD{previous:02d}", 42, writer_sha,
                                        evidence, after=started)
    _historical_observation(parent.get("postflight", {}), "GDNEXT", previous + 65,
                            original.GDNEXT_PROGRAM, evidence, after=writer_at)
    checked_transport_events(evidence / "events.jsonl",
                             [*observations, parent["writer_result"], parent["postflight"]])
    return {"sha256": expected_sha, "certificate": certificate,
            "device_identity_sha256": original.IDENTITY,
            "package_sha256": v7.ZIP_SHA256,
            "GDNEXT": previous + 65}


class StageBackend(recovery.PhysicalBackend):
    """Stage-indexed adapter; physical writer remains disabled."""

    def __init__(self, port: str, evidence: Path, index: int, package: dict):
        super().__init__(port, evidence)
        self.index = index
        self.package = package

    def _capture(self, name: str, program: Path, program_sha: str, decoder):
        if digest(program) != program_sha:
            raise RuntimeError("stage program hash differs")
        before = len(self.journal.read_text(encoding="utf-8").splitlines()) if self.journal.exists() else 0
        screen = self.run_program(program, name, f"v7-after-gd12-{name.lower()}")
        rows = [json.loads(x) for x in self.journal.read_text(encoding="utf-8").splitlines()][before:]
        starts = [r for r in rows if r.get("event") == "before_run"]
        results = [r for r in rows if r.get("event") == "result_captured"]
        paired = (len(starts) == len(results) == 1 and
                  starts[0].get("label") == results[0].get("label") and
                  results[0].get("screenshot") == str(screen) and
                  results[0].get("sha256") == digest(screen))
        return recovery.Observation(name, decoder(screen), program_sha, str(screen),
                                    digest(screen), time.time(), paired, paired)

    def observe(self, name: str):
        if name == "GDNEXT":
            return self._capture(name, v7.PACKAGE / "GDNEXT.py",
                                 original.GDNEXT_PROGRAM, decode_status)
        if name == f"GDBK{self.index:02d}":
            return self._capture(name, self.package["probe"],
                                 self.package["probe_sha256"], decode_block)
        raise RuntimeError("unknown stage probe")

    def writer(self):
        raise RuntimeError("physical continuation writer remains disabled")


def _fresh(row, name: str, expected: int, program: str, evidence: Path,
           *, now: float, after: float = 0) -> None:
    if not 0 <= now - row.captured_at <= MAX_PROBE_AGE:
        raise RuntimeError(f"fresh {name} probe is stale")
    _historical_observation(asdict(row), name, expected, program, evidence, after=after)


def run_stage(index: int, output: Path, backend_factory, *, clock=time.time) -> dict:
    """Disposable-only stage protocol. No physical port or USB CLI is accepted."""
    if PHYSICAL_CONTINUATION_ENABLED:
        raise RuntimeError("offline runner refuses an enabled physical flag")
    if (not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
            output.resolve().is_relative_to(original.BASE.resolve()) or
            output.exists()):
        raise RuntimeError("stage output must be a new disposable .build directory")
    parent = reviewed_parent(index)
    package = artifacts(index)
    pinned_original = original.verify_static()
    output.mkdir(parents=True, exist_ok=False)
    evidence = output / "evidence"
    evidence.mkdir()
    recovery.sync_directory(output)
    backend = backend_factory(evidence, index, package)
    if (getattr(backend, "port", None) not in (None, "GUEST-ONLY") or
            backend.identity_sha256() != parent["device_identity_sha256"] or
            backend.ram_python_names()):
        raise RuntimeError("guest identity, port, or RAM boundary differs")
    try:
        if backend.backup_count() != 13:
            raise RuntimeError("13 visible Archive exports differ before stage")
        observations = []
        for name, expected, sha in (("GDNEXT", index + 64, original.GDNEXT_PROGRAM),
                                    (f"GDBK{index:02d}", 42, package["probe_sha256"])):
            value = backend.observe(name)
            _fresh(value, name, expected, sha, evidence, now=clock())
            observations.append(value)
            if backend.ram_python_names() != [name]:
                raise RuntimeError("probe RAM name differs")
            backend.cleanup(name)
            if backend.ram_python_names():
                raise RuntimeError("probe RAM cleanup did not finish")
        if observations[1].captured_at < observations[0].captured_at:
            raise RuntimeError("block probe predates status probe")
        if (backend.backup_count() != 13 or
                backend.identity_sha256() != parent["device_identity_sha256"]):
            raise RuntimeError("backup or identity changed before writer")
        for value, name, expected, sha in zip(
                observations, ("GDNEXT", f"GDBK{index:02d}"), (index + 64, 42),
                (original.GDNEXT_PROGRAM, package["probe_sha256"])):
            _fresh(value, name, expected, sha, evidence, now=clock())
        checked_transport_events(evidence / "events.jsonl", [asdict(x) for x in observations])
        if (reviewed_parent(index)["sha256"] != parent["sha256"] or
                original.verify_static() != pinned_original or backend.ram_python_names()):
            raise RuntimeError("preceding certificate or original evidence changed")
        payload = {"kind": "v7_data_after_GD12_one_use_v1", "stage": index,
                   "parent_certificate_sha256": parent["sha256"],
                   "device_identity_sha256": parent["device_identity_sha256"],
                   "package_sha256": parent["package_sha256"],
                   "probe_sha256": package["probe_sha256"],
                   "writer_sha256": package["writer_sha256"],
                   "preflight": [asdict(x) for x in observations],
                   "archive_exports": 13}
        marker = evidence / "stage-marker.json"
        claim = output / "claim.json"
        recovery.create_once(marker, payload)
        recovery.create_once(claim, {**payload, "evidence_marker_sha256": digest(marker)})
        started = clock()
        result = backend.writer()
        _fresh(result, f"GD{index:02d}", 42, package["writer_sha256"],
               evidence, now=clock(), after=started)
        if backend.ram_python_names() != [f"GD{index:02d}"]:
            raise RuntimeError("writer RAM name differs")
        backend.cleanup(f"GD{index:02d}")
        if backend.ram_python_names():
            raise RuntimeError("writer RAM cleanup did not finish")
        post = backend.observe("GDNEXT")
        _fresh(post, "GDNEXT", index + 65, original.GDNEXT_PROGRAM,
               evidence, now=clock(), after=started)
        if backend.ram_python_names() != ["GDNEXT"]:
            raise RuntimeError("postflight RAM name differs")
        backend.cleanup("GDNEXT")
        if (backend.ram_python_names() or backend.backup_count() != 13 or
                backend.identity_sha256() != parent["device_identity_sha256"] or
                reviewed_parent(index)["sha256"] != parent["sha256"] or
                original.verify_static() != pinned_original):
            raise RuntimeError("postflight backup or parent evidence differs")
        checked_transport_events(evidence / "events.jsonl",
                                 [asdict(x) for x in [*observations, result, post]])
        boundary = {**payload, "kind": "v7_data_after_GD12_boundary_v1",
                    "evidence_marker_sha256": digest(marker),
                    "claim_sha256": digest(claim),
                    "writer_started_at": started,
                    "writer_result": asdict(result), "postflight": asdict(post),
                    "GDNEXT": index + 65}
        recovery.create_once(output / "boundary.json", boundary)
        return boundary
    finally:
        if original.verify_static() != pinned_original or \
                digest(parent["certificate"]) != parent["sha256"]:
            raise RuntimeError("original or predecessor certificate changed")


if __name__ == "__main__":
    print(json.dumps({"physical_continuation_enabled": PHYSICAL_CONTINUATION_ENABLED,
                      "reviewed_parent_for_GD13": reviewed_parent(13)["sha256"],
                      "reviewed_parent_for_GD14": reviewed_parent(14)["sha256"],
                      "reviewed_parent_for_GD15": reviewed_parent(15)["sha256"],
                      "reviewed_parent_for_GD16": reviewed_parent(16)["sha256"],
                      "reviewed_parent_for_GD17": reviewed_parent(17)["sha256"],
                      "reviewed_parent_for_GD18": reviewed_parent(18)["sha256"],
                      "reviewed_parent_for_GD19": reviewed_parent(19)["sha256"],
                      "reviewed_parent_for_GD20": reviewed_parent(20)["sha256"],
                      "reviewed_parent_for_GD21": reviewed_parent(21)["sha256"],
                      "reviewed_parent_for_GD22": reviewed_parent(22)["sha256"],
                      "reviewed_parent_for_GD23": reviewed_parent(23)["sha256"],
                      "next_unreviewed_stage": 24,
                      "scope": "read-only offline status; no physical port or writer CLI"},
                     indent=2))
