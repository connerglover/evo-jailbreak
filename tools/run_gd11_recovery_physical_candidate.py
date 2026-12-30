"""Disabled GD11 recovery controller candidate. Never opens a physical port.

The fixed claim is in the original ambiguous GD11 evidence directory. An
injected backend can exercise the protocol offline; no CLI exposes a writer.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from typing import Protocol

from PIL import Image
from resident_block_ocr import decode_block
from resident_status_ocr import decode as decode_status
from usb_client import ensure_client, serial_python
import run_gd11_recovery_candidate as offline
import run_resident_v7_usb as v7


PHYSICAL_WRITER_ENABLED = False
CLAIM = offline.ORIGINAL / "GD11-recovery-one-use-claim.json"
CERTIFICATE = offline.ORIGINAL / "GD11-recovery-boundary.json"
RECOVERY_OUTPUT = offline.BASE / "v7-gd11-distinct-recovery-2026-12-30-a"
EVIDENCE_MARKER_NAME = "GD11-recovery-evidence-claim.json"
MAX_PROBE_AGE = 300
PROBE_PATHS = {"GDNEXT": v7.PACKAGE / "GDNEXT.py",
               "GDBK11": v7.ROOT / ".build/v7-next-block-probe-11/GDBK11.py"}
PROBE_HASHES = {"GDNEXT": offline.GDNEXT_PROGRAM,
                "GDBK11": offline.GDBK11_PROGRAM}
DECODERS = {"GDNEXT": decode_status, "GDBK11": decode_block}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sync_directory(path: Path) -> None:
    """Flush the containing directory; fail closed if the OS cannot do so."""
    if os.name == "nt":
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32,
                                       ctypes.c_uint32, ctypes.c_void_p,
                                       ctypes.c_uint32, ctypes.c_uint32,
                                       ctypes.c_void_p]
        kernel.CreateFileW.restype = ctypes.c_void_p
        handle = kernel.CreateFileW(str(path), 0x40000000, 7, None, 3,
                                    0x02000000, None)
        if handle == ctypes.c_void_p(-1).value:
            raise OSError(ctypes.get_last_error(), "cannot open claim directory")
        try:
            if not kernel.FlushFileBuffers(ctypes.c_void_p(handle)):
                raise OSError(ctypes.get_last_error(), "cannot flush claim directory")
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
    else:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def create_once(path: Path, value: dict) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    sync_directory(path.parent)


@dataclass(frozen=True)
class Observation:
    name: str
    value: int
    program_sha256: str
    screen: str
    screen_sha256: str
    captured_at: float
    before_run: bool
    result_captured: bool


class Backend(Protocol):
    def identity_sha256(self) -> str: ...
    def backup_count(self) -> int: ...
    def ram_python_names(self) -> list[str]: ...
    def observe(self, name: str) -> Observation: ...
    def cleanup(self, name: str) -> None: ...
    def writer(self, program: Path) -> Observation: ...


class PhysicalBackend(v7.DesktopUsb):
    """Future adapter. Constructor and writer are unreachable from this CLI."""

    read_only_get_file_timeout_seconds = 90

    def call(self, *args: str) -> str:
        if not args or args[0] != "--screenshot":
            return super().call(*args)
        # The earlier selected-screen capture timed out at 30 seconds. This
        # adapter alone permits 90 seconds; no write or retry semantics change.
        env = os.environ.copy()
        env["EVO_USB_SERIAL"] = self.port
        result = subprocess.run([serial_python(), str(ensure_client()), *args],
                                capture_output=True, text=True, env=env, timeout=90)
        if result.returncode:
            raise RuntimeError(f"USB screenshot failed: {result.stderr.strip()}")
        return result.stdout

    def screenshot(self, path: Path) -> Image.Image:
        if digest(v7.FILE_MANAGER_REFERENCE.read_bytes()) != v7.REFERENCE_SHA256["file_manager"]:
            raise RuntimeError("File Manager screenshot reference differs")
        path.unlink(missing_ok=True)
        self.call("--screenshot", str(path))  # One call; timeout propagates.
        if not path.is_file():
            raise RuntimeError("USB screenshot missing after success")
        with Image.open(path) as source:
            return source.convert("RGB")

    def identity_sha256(self) -> str:
        return v7.checked_identity(self.info(), offline.IDENTITY)

    def backup_count(self) -> int:
        return 13 if self.verify_visible_backup((), v7.package()["wrappers"]) else 0

    def _capture(self, name: str, program: Path, decoder) -> Observation:
        if digest(program.read_bytes()) != (PROBE_HASHES.get(name) if name in
                                            PROBE_HASHES else offline.PINNED["GDR11v2"][1]):
            raise RuntimeError("program differs from pinned recovery package")
        before_count = len(self.journal.read_text(encoding="utf-8").splitlines()) if self.journal.exists() else 0
        screen = self.run_program(program, name, f"gd11-recovery-{name.lower()}")
        rows = [json.loads(line) for line in self.journal.read_text(encoding="utf-8").splitlines()][before_count:]
        before = [r for r in rows if r.get("event") == "before_run"]
        captured = [r for r in rows if r.get("event") == "result_captured"]
        paired = (len(before) == len(captured) == 1 and
                  before[0].get("label") == captured[0].get("label") and
                  captured[0].get("screenshot") == str(screen) and
                  captured[0].get("sha256") == digest(screen.read_bytes()))
        return Observation(name, decoder(screen), digest(program.read_bytes()),
                           str(screen), digest(screen.read_bytes()), time.time(),
                           paired, paired)

    def observe(self, name: str) -> Observation:
        if name not in PROBE_PATHS:
            raise RuntimeError("unknown GD11 recovery probe")
        return self._capture(name, PROBE_PATHS[name], DECODERS[name])

    def writer(self, program: Path) -> Observation:
        if not PHYSICAL_WRITER_ENABLED:
            raise RuntimeError("physical GD11 recovery writer disabled")
        return self._capture("GDR11", program, self._native42_value)

    def _native42_value(self, screen: Path) -> int:
        self.native42(screen)
        return 42


def checked(value: Observation, name: str, expected: int,
            directory: Path, *, now: float, after: float = 0) -> None:
    path = Path(value.screen)
    if (value.name != name or value.value != expected or
            value.program_sha256 != (PROBE_HASHES.get(name) if name in PROBE_HASHES
                                      else offline.PINNED["GDR11v2"][1]) or
            not value.before_run or not value.result_captured or
            not path.is_file() or path.resolve().parent != directory.resolve() or
            digest(path.read_bytes()) != value.screen_sha256 or
            not after <= value.captured_at <= now or
            now - value.captured_at > MAX_PROBE_AGE):
        raise RuntimeError(f"fresh {name}={expected} screenshot evidence differs")
    if name in DECODERS and DECODERS[name](path) != expected:
        raise RuntimeError(f"fresh {name} screenshot OCR differs")


def run_fake_or_reviewed_backend(backend: Backend, *, claim: Path = CLAIM,
                                 certificate: Path = CERTIFICATE,
                                 evidence_dir: Path = RECOVERY_OUTPUT,
                                 clock=time.time) -> dict:
    """Injected-backend protocol. Physical CLI never calls this function."""
    if ((claim != CLAIM or certificate != CERTIFICATE or
         evidence_dir != RECOVERY_OUTPUT) and
            (PHYSICAL_WRITER_ENABLED or isinstance(backend, PhysicalBackend) or
             claim.parent == offline.ORIGINAL or certificate.parent == offline.ORIGINAL or
             evidence_dir == offline.ORIGINAL)):
        raise RuntimeError("cannot redirect physical recovery evidence")
    if claim == CLAIM and not PHYSICAL_WRITER_ENABLED:
        raise RuntimeError("physical GD11 recovery claim and writer remain disabled")
    if isinstance(backend, PhysicalBackend) and backend.journal_dir.resolve() != RECOVERY_OUTPUT.resolve():
        raise RuntimeError("physical recovery screenshot directory differs")
    pins = offline.verify_static()
    evidence_marker = evidence_dir / EVIDENCE_MARKER_NAME
    if claim.exists() or certificate.exists() or evidence_marker.exists():
        raise RuntimeError("fixed GD11 recovery claim, evidence marker, or boundary exists; do not replay")
    if backend.identity_sha256() != offline.IDENTITY or backend.ram_python_names():
        raise RuntimeError("identity or RAM Python boundary differs")
    if backend.backup_count() != 13:
        raise RuntimeError("13 visible Archive exports differ before recovery")
    try:
        observations = []
        for name, expected in (("GDNEXT", 75), ("GDBK11", 42)):
            value = backend.observe(name)
            checked(value, name, expected, evidence_dir, now=clock())
            observations.append(value)
            if backend.ram_python_names() != [name]:
                raise RuntimeError("probe RAM name differs at cleanup boundary")
            backend.cleanup(name)
            if backend.ram_python_names():
                raise RuntimeError("probe RAM cleanup did not finish")
        if observations[1].captured_at < observations[0].captured_at:
            raise RuntimeError("GDBK11 predates GDNEXT")
        if backend.backup_count() != 13 or backend.identity_sha256() != offline.IDENTITY:
            raise RuntimeError("backup or identity changed before writer")
        for value, expected in zip(observations, (75, 42)):
            checked(value, value.name, expected, evidence_dir, now=clock())
        if backend.ram_python_names() or offline.verify_static() != pins:
            raise RuntimeError("RAM or original GD11 evidence changed before writer")
        payload = {"original_journal_sha256": pins["journal"],
                   "original_intent_sha256": pins["old_intent"],
                   "device_identity_sha256": offline.IDENTITY,
                   "package_sha256": v7.ZIP_SHA256,
                   "writer_sha256": pins["GDR11v2"],
                   "probes": [asdict(x) for x in observations]}
        create_once(evidence_marker, payload)
        create_once(claim, {**payload,
                            "evidence_marker_sha256": digest(evidence_marker.read_bytes())})
        writer_start = clock()
        result = backend.writer(offline.PINNED["GDR11v2"][0])
        checked(result, "GDR11", 42, evidence_dir, now=clock(), after=writer_start)
        if backend.ram_python_names() != ["GDR11"]:
            raise RuntimeError("writer RAM name differs at cleanup boundary")
        backend.cleanup("GDR11")
        if backend.ram_python_names():
            raise RuntimeError("writer RAM cleanup did not finish")
        post = backend.observe("GDNEXT")
        checked(post, "GDNEXT", 76, evidence_dir, now=clock(), after=writer_start)
        if backend.ram_python_names() != ["GDNEXT"]:
            raise RuntimeError("postflight RAM name differs at cleanup boundary")
        backend.cleanup("GDNEXT")
        if (backend.ram_python_names() or backend.backup_count() != 13 or
                backend.identity_sha256() != offline.IDENTITY or
                offline.verify_static() != pins):
            raise RuntimeError("GD11 recovery postflight evidence differs")
        boundary = {"kind": "distinct_GDR11_recovery_boundary_v1",
                    "original_journal_sha256": pins["journal"],
                    "original_intent_sha256": pins["old_intent"],
                    "recovery_claim_sha256": digest(claim.read_bytes()),
                    "recovery_evidence_marker_sha256": digest(evidence_marker.read_bytes()),
                    "recovery_evidence_dir": str(evidence_dir.resolve()),
                    "device_identity_sha256": offline.IDENTITY,
                    "package_sha256": v7.ZIP_SHA256,
                    "writer_sha256": pins["GDR11v2"],
                    "writer_started_at": writer_start,
                    "writer_result": asdict(result),
                    "postflight": asdict(post), "GDNEXT": 76,
                    "archive_exports": 13}
        create_once(certificate, boundary)
        return boundary
    finally:
        if offline.verify_static() != pins:
            raise RuntimeError("original ambiguous GD11 journal or intent changed")


if __name__ == "__main__":
    # No port option, phase option, or physical backend construction.
    print(json.dumps({"physical_writer_enabled": PHYSICAL_WRITER_ENABLED,
                      "original_evidence": offline.verify_static(),
                      "fixed_claim": str(CLAIM), "mode": "offline candidate only"}, indent=2))
