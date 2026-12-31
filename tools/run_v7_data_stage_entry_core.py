"""Stage-indexed one-use physical entry core for reviewed v7 data blocks.

No stage is enabled here. A separate stage wrapper must pin exact source,
predecessor, artifact, and guest-validator hashes before this can be armed.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import time

from audit_launcher_registry import ROOT
from validate_gd12_recovery_parent import checked_transport_events
import run_gd11_recovery_candidate as original
import run_gd11_recovery_physical_candidate as recovery
import run_v7_after_gd12_offline as offline


BOUNDARY_KIND = "v7_data_after_GD12_boundary_v1"
CLAIM_KIND = "v7_data_after_GD12_one_use_v1"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


@dataclass(frozen=True)
class StageConfig:
    stage: int
    parent_sha256: str
    core_sha256: str
    controller_sha256: str
    offline_validator: Path
    offline_validator_sha256: str
    guest_validator: Path
    guest_validator_sha256: str
    physical_entry_enabled: bool = False
    physical_writer_enabled: bool = False

    @property
    def output(self) -> Path:
        return offline.stage_output(self.stage)

    @property
    def entry_lock(self) -> Path:
        return original.BASE / (f"GD{self.stage:02d}-after-GD{self.stage-1:02d}-"
                                "one-use-entry-lock.json")

    @property
    def token(self) -> str:
        return (f"GD{self.stage:02d}-AFTER-GD{self.stage-1:02d}-ONE-USE-" +
                self.controller_sha256[:16] + "-" +
                self.offline_validator_sha256[:16] + "-" +
                self.guest_validator_sha256[:16] + "-" + self.core_sha256[:16])


def checked_program_pins(config: StageConfig) -> None:
    if (source_digest(Path(__file__)) != config.core_sha256 or
            source_digest(ROOT / "tools/run_v7_after_gd12_offline.py") !=
            config.controller_sha256 or
            source_digest(config.offline_validator) != config.offline_validator_sha256 or
            source_digest(config.guest_validator) != config.guest_validator_sha256):
        raise RuntimeError("reviewed stage entry source pin differs")


def parent_package(config: StageConfig) -> tuple[dict, dict]:
    if not 15 <= config.stage <= 47:
        raise RuntimeError("stage entry supports GD15 through GD47 only")
    parent = offline.reviewed_parent(config.stage)
    package = offline.artifacts(config.stage)
    if (parent["sha256"] != config.parent_sha256 or
            digest(parent["certificate"]) != config.parent_sha256 or
            package["index"] != config.stage):
        raise RuntimeError("reviewed stage parent or artifact differs")
    return parent, package


def verify_gate(config: StageConfig) -> tuple[dict, dict]:
    checked_program_pins(config)
    parent, package = parent_package(config)
    if config.output.exists() or config.entry_lock.exists():
        raise RuntimeError("fixed stage one-use output or entry lock already exists")
    return parent, package


class PhysicalBackend(offline.StageBackend):
    """Concrete stage adapter; a wrapper's two flags gate its writer."""

    def __init__(self, port: str, evidence: Path, config: StageConfig):
        self.config = config
        super().__init__(port, evidence, config.stage, offline.artifacts(config.stage))

    def writer(self):
        name = f"GD{self.config.stage:02d}"
        if not self.config.physical_entry_enabled or not self.config.physical_writer_enabled:
            raise RuntimeError(f"physical {name} writer remains disabled")
        if (self.port != "COM4" or self.index != self.config.stage or
                digest(self.package["writer"]) != self.package["writer_sha256"]):
            raise RuntimeError(f"{name} port, stage, or writer artifact differs")
        return self._capture(name, self.package["writer"],
                             self.package["writer_sha256"], offline.native_result)


def run_injected(config: StageConfig, backend, *, output: Path,
                 testing_guest: bool, entry_claimed: bool, clock=time.time) -> dict:
    if not entry_claimed:
        raise RuntimeError("stage requires an exclusive one-use entry claim")
    evidence = output / "evidence"
    if testing_guest:
        if (not isinstance(backend, offline.StageBackend) or
                getattr(backend, "port", None) != "GUEST-ONLY" or
                not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
                output.resolve().is_relative_to(original.BASE.resolve()) or
                output == config.output or not evidence.is_dir() or
                {path.name for path in evidence.iterdir()} != {"working.flash"}):
            raise RuntimeError("guest stage entry path or backend differs")
    elif (not config.physical_entry_enabled or not config.physical_writer_enabled or
          type(backend) is not PhysicalBackend or backend.port != "COM4" or
          backend.config != config or output != config.output or
          not evidence.is_dir() or any(evidence.iterdir()) or
          not config.entry_lock.is_file()):
        raise RuntimeError("physical stage entry or writer remains disabled")
    checked_program_pins(config)
    parent, package = parent_package(config)
    original_pin = original.verify_static()
    claim, marker, boundary = output / "claim.json", evidence / "stage-marker.json", output / "boundary.json"
    if claim.exists() or marker.exists() or boundary.exists():
        raise RuntimeError("stage claim, marker, or boundary exists; never replay")
    if backend.identity_sha256() != parent["device_identity_sha256"] or backend.ram_python_names():
        raise RuntimeError("stage identity or RAM Python boundary differs")
    name = f"GD{config.stage:02d}"
    block_name = f"GDBK{config.stage:02d}"
    try:
        if backend.backup_count() != 13:
            raise RuntimeError("13 visible Archive exports differ before stage")
        observations = []
        for probe_name, expected, program in (
                ("GDNEXT", config.stage + 64, original.GDNEXT_PROGRAM),
                (block_name, 42, package["probe_sha256"])):
            value = backend.observe(probe_name)
            offline._fresh(value, probe_name, expected, program, evidence, now=clock())
            observations.append(value)
            if backend.ram_python_names() != [probe_name]:
                raise RuntimeError("probe RAM boundary differs")
            backend.cleanup(probe_name)
            if backend.ram_python_names():
                raise RuntimeError("probe RAM cleanup did not finish")
        if observations[1].captured_at < observations[0].captured_at:
            raise RuntimeError("block probe predates status probe")
        if backend.backup_count() != 13 or backend.identity_sha256() != parent["device_identity_sha256"]:
            raise RuntimeError("backup or identity changed before writer")
        for value, probe_name, expected, program in zip(
                observations, ("GDNEXT", block_name), (config.stage + 64, 42),
                (original.GDNEXT_PROGRAM, package["probe_sha256"])):
            offline._fresh(value, probe_name, expected, program, evidence, now=clock())
        checked_transport_events(evidence / "events.jsonl", [asdict(x) for x in observations])
        checked_program_pins(config)
        if (backend.ram_python_names() or parent_package(config)[0]["sha256"] !=
                parent["sha256"] or original.verify_static() != original_pin):
            raise RuntimeError("predecessor or original evidence changed before writer")
        payload = {"kind": CLAIM_KIND, "stage": config.stage,
                   "parent_certificate_sha256": parent["sha256"],
                   "device_identity_sha256": parent["device_identity_sha256"],
                   "package_sha256": parent["package_sha256"],
                   "probe_sha256": package["probe_sha256"],
                   "writer_sha256": package["writer_sha256"],
                   "preflight": [asdict(x) for x in observations], "archive_exports": 13}
        recovery.create_once(marker, payload)
        recovery.create_once(claim, {**payload, "evidence_marker_sha256": digest(marker)})
        started = clock()
        result = backend.writer()
        offline._fresh(result, name, 42, package["writer_sha256"],
                       evidence, now=clock(), after=started)
        if backend.ram_python_names() != [name]:
            raise RuntimeError("writer RAM boundary differs")
        backend.cleanup(name)
        if backend.ram_python_names():
            raise RuntimeError("writer RAM cleanup did not finish")
        post = backend.observe("GDNEXT")
        offline._fresh(post, "GDNEXT", config.stage + 65, original.GDNEXT_PROGRAM,
                       evidence, now=clock(), after=started)
        if backend.ram_python_names() != ["GDNEXT"]:
            raise RuntimeError("postflight RAM boundary differs")
        backend.cleanup("GDNEXT")
        if (backend.ram_python_names() or backend.backup_count() != 13 or
                backend.identity_sha256() != parent["device_identity_sha256"] or
                parent_package(config)[0]["sha256"] != parent["sha256"] or
                original.verify_static() != original_pin):
            raise RuntimeError("postflight backup, identity, or parent differs")
        checked_transport_events(evidence / "events.jsonl",
                                 [asdict(x) for x in [*observations, result, post]])
        checked_program_pins(config)
        completed = {**payload, "kind": BOUNDARY_KIND,
                     "evidence_marker_sha256": digest(marker), "claim_sha256": digest(claim),
                     "writer_started_at": started, "writer_result": asdict(result),
                     "postflight": asdict(post), "GDNEXT": config.stage + 65}
        recovery.create_once(boundary, completed)
        return completed
    finally:
        if (original.verify_static() != original_pin or
                digest(parent["certificate"]) != config.parent_sha256):
            raise RuntimeError("original or predecessor evidence changed during stage")


def enter_once(config: StageConfig, *, port: str, arm_token: str,
               output: Path, backend_factory, testing_guest: bool = False) -> dict:
    if not port or arm_token != config.token:
        raise RuntimeError("exact reviewed stage arm token and port required")
    if testing_guest:
        if (port != "GUEST-NO-PORT" or backend_factory is PhysicalBackend or
                output.resolve().is_relative_to(original.BASE.resolve()) or
                not output.resolve().is_relative_to((ROOT / ".build").resolve()) or
                output == config.output):
            raise RuntimeError("test entry needs a disposable guest backend")
    elif (not config.physical_entry_enabled or not config.physical_writer_enabled or
          port != "COM4" or output != config.output or backend_factory is not PhysicalBackend):
        raise RuntimeError("physical stage entry and writer remain disabled")
    verify_gate(config)
    if output.exists():
        raise RuntimeError("stage output already exists; never replay")
    if not testing_guest:
        recovery.create_once(config.entry_lock, {"kind": "v7_data_stage_one_use_entry_lock_v1",
                                                 "stage": config.stage,
                                                 "parent_sha256": config.parent_sha256,
                                                 "core_sha256": config.core_sha256})
    output.mkdir(parents=True, exist_ok=False)
    recovery.sync_directory(output.parent)
    evidence = output / "evidence"
    evidence.mkdir()
    recovery.sync_directory(output)
    backend = backend_factory(port, evidence, config)
    return run_injected(config, backend, output=output,
                        testing_guest=testing_guest, entry_claimed=True)


def main(config: StageConfig, argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port")
    parser.add_argument("--arm-token")
    args = parser.parse_args(argv)
    if args.port is None and args.arm_token is None:
        print(json.dumps({"stage": config.stage,
                          "physical_entry_enabled": config.physical_entry_enabled,
                          "physical_writer_enabled": config.physical_writer_enabled,
                          "parent_sha256": config.parent_sha256,
                          "fixed_output_exists": config.output.exists(),
                          "fixed_entry_lock_exists": config.entry_lock.exists(),
                          "scope": "read-only status; no port opened"}, indent=2))
        return
    if not config.physical_entry_enabled or not config.physical_writer_enabled:
        parser.error("physical stage entry and writer remain disabled")
    if args.port is None or args.arm_token is None:
        parser.error("stage needs exact token and port")
    result = enter_once(config, port=args.port, arm_token=args.arm_token,
                        output=config.output, backend_factory=PhysicalBackend)
    print(json.dumps(result, indent=2))
