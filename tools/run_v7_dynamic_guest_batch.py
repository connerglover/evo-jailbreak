"""Guest-only GD18 onward batch with validated dynamic parent certificates.

The temporary parent map is scoped to this process and disposable .build
outputs. No physical transport, port option, or physical writer is exposed.
"""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

from audit_launcher_registry import ROOT
from build_resident_v7_block_probe import build as build_probe
from usb_client import load_client
from validate_archive_wrap import run
from validate_resident_v7_desktop_guest import PERSISTENT
from validate_v7_after_gd12_offline import GuestStageBackend
import run_gd11_recovery_physical_candidate as recovery
import run_v7_after_gd12_offline as offline
import run_resident_v7_usb as v7


PHYSICAL_BATCH_ENABLED = False
FIRST_STAGE = 18
LAST_STAGE = 47
INITIAL = ROOT / ".build/gd17-entry-guest-pw4brk2j/success"
INITIAL_BOUNDARY_SHA256 = "12da3e5029922d9094b5bee8844bb317fa0af59042cfc7f99b26f8fc2dbf2ae8"
INITIAL_FLASH_SHA256 = "28274b84159d28c74996c81b8ff4368f1b5bb5624fea705041bf622bd40f4174"
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def persistent_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()[PERSISTENT]).hexdigest()


def checked_root(root: Path) -> None:
    if (not root.resolve().is_relative_to((ROOT / ".build").resolve()) or
            root.resolve().is_relative_to(offline.original.BASE.resolve()) or
            root.resolve() == INITIAL.resolve()):
        raise RuntimeError("dynamic batch requires a separate disposable .build root")


def package_data(stage: int) -> dict:
    item = v7.package()["by_index"].get(stage)
    if not FIRST_STAGE <= stage <= LAST_STAGE or not item or \
            item.get("label") != "data" or item.get("bytes") != 256:
        raise RuntimeError(f"GD{stage:02d} has no packaged 256-byte data writer")
    return item


def ensure_probe(stage: int) -> None:
    folder = offline.probe_path(stage).parent
    if not folder.exists():
        build_probe(stage, folder)
    offline.artifacts(stage)


def usb_directory(flash: Path, output: Path):
    if output.exists():
        raise RuntimeError("Archive USB snapshot path already exists")
    output.mkdir(parents=True)
    client = load_client()
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(CLI), "run", str(BUNDLE),
        "--flash-file", str(flash), "--usb-get", "hh01/inf/res?name=directory",
        "--usb-out", str(directory))
    rows = client.cbor_loads(directory.read_bytes(), reject_duplicate_keys=True)["data"]
    selected = [row for row in rows if row.get("mem") is True]
    if len(selected) != 13:
        raise RuntimeError("guest USB directory does not contain 13 Archive variables")
    keys = [f"{client.directory_display_name(row)}:{row.get('type')}"
            for row in selected]
    if len(set(keys)) != 13:
        raise RuntimeError("guest USB directory has duplicate Archive variables")
    return client, selected, keys


def usb_exports(flash: Path, output: Path) -> dict[str, dict]:
    """Export all 13 archived guest variables through the emulator USB API."""
    client, selected, _ = usb_directory(flash, output)
    exports = {}
    for row in selected:
        name = client.directory_display_name(row)
        kind = row.get("type")
        if not isinstance(kind, int) or not name:
            raise RuntimeError("guest Archive directory row differs")
        key = f"{name}:{kind}"
        if key in exports:
            raise RuntimeError("duplicate guest Archive variable")
        file = output / f"{len(exports):02d}.cbor"
        run(output / f"{len(exports):02d}.txt", str(CLI), "run", str(BUNDLE),
            "--flash-file", str(flash), "--usb-get",
            "hh01/xfr/" + client.variable_resource_name(row), "--usb-out", str(file))
        raw = file.read_bytes()
        client.cbor_loads(raw, reject_duplicate_keys=True)
        exports[key] = {"file": file.name, "sha256": digest(file), "bytes": len(raw)}
    recovery.create_once(output / "manifest.json", exports)
    return exports


def checked_exports(output: Path, expected: dict[str, dict]) -> None:
    manifest = output / "manifest.json"
    if not manifest.is_file():
        raise RuntimeError("13-variable export manifest missing")
    observed = json.loads(manifest.read_text(encoding="utf-8"))
    if len(observed) != 13 or observed != expected:
        raise RuntimeError("13-variable Archive export set changed")
    for item in observed.values():
        file = output / item["file"]
        if (not file.is_file() or file.resolve().parent != output.resolve() or
                file.stat().st_size != item["bytes"] or digest(file) != item["sha256"]):
            raise RuntimeError("saved Archive USB export bytes differ")


class ExportGuestBackend(GuestStageBackend):
    def __init__(self, evidence: Path, stage: int, package: dict, source: Path,
                 expected_exports: dict[str, dict]):
        super().__init__(evidence, stage, package, source)
        self.expected_exports = expected_exports
        self.expected_source_sha256 = persistent_digest(source)
        self.export_checks = 0

    def backup_count(self) -> int:
        self.export_checks += 1
        if self.export_checks in (1, 2):
            folder = self.journal_dir / f"archive-precheck-{self.export_checks}"
            _, _, keys = usb_directory(self.flash, folder)
            if (set(keys) != set(self.expected_exports) or
                    persistent_digest(self.flash) != self.expected_source_sha256):
                raise RuntimeError("prewrite guest flash or 13-variable directory changed")
            recovery.create_once(folder / "manifest.json",
                                 {"source_sha256": self.expected_source_sha256,
                                  "directory_sha256": digest(folder / "directory.cbor"),
                                  "keys": sorted(keys)})
        elif self.export_checks == 3:
            folder = self.journal_dir / "archive-exports-3"
            observed = usb_exports(self.flash, folder)
            if observed != self.expected_exports:
                raise RuntimeError("13 guest USB Archive exports changed")
        else:
            raise RuntimeError("unexpected Archive backup gate count")
        return 13


@contextmanager
def dynamic_parents(root: Path, reviewed: dict[int, str]):
    original_paths = offline._boundary_paths

    def paths(previous: int):
        if previous == 17:
            folder = INITIAL
        elif FIRST_STAGE <= previous <= LAST_STAGE:
            folder = root / f"GD{previous:02d}"
        else:
            return original_paths(previous)
        return folder / "boundary.json", folder / "claim.json", folder / "evidence"

    with (patch.object(offline, "_boundary_paths", paths),
          patch.object(offline, "REVIEWED_PARENT_SHA256", reviewed)):
        yield


def checked_stage(stage: int, output: Path, source: Path, parent_sha256: str,
                  baseline: dict[str, dict], reviewed: dict[int, str]) -> tuple[str, Path]:
    certificate = output / "boundary.json"
    claim = output / "claim.json"
    marker = output / "evidence/stage-marker.json"
    flash = output / "evidence/working.flash"
    if not all(p.is_file() for p in (certificate, claim, marker, flash)):
        raise RuntimeError(f"GD{stage:02d} incomplete output; no automatic replay")
    boundary_sha = digest(certificate)
    reviewed[stage + 1] = boundary_sha
    checked = offline.reviewed_parent(stage + 1)
    if checked["sha256"] != boundary_sha:
        raise RuntimeError("dynamic certificate did not pass full OCR/event review")
    boundary = json.loads(certificate.read_text(encoding="utf-8"))
    if boundary.get("parent_certificate_sha256") != parent_sha256:
        raise RuntimeError("dynamic parent chain differs")
    for count in (1, 2):
        folder = output / "evidence" / f"archive-precheck-{count}"
        saved = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        if (saved != {"source_sha256": persistent_digest(source),
                      "directory_sha256": digest(folder / "directory.cbor"),
                      "keys": sorted(baseline)}):
            raise RuntimeError("saved prewrite Archive directory or flash differs")
    checked_exports(output / "evidence/archive-exports-3", baseline)
    item = package_data(stage)
    target = 16 + int(item["target_vma"], 16)
    wanted = (v7.PACKAGE / "GCFIXD.data.bin").read_bytes()[stage * 256:(stage + 1) * 256]
    before, after = source.read_bytes(), flash.read_bytes()
    if (len(before) != len(after) or before[target:target + 256] != b"\xff" * 256 or
            after[target:target + 256] != wanted or
            before[PERSISTENT.start:target] != after[PERSISTENT.start:target] or
            before[target + 256:PERSISTENT.stop] != after[target + 256:PERSISTENT.stop]):
        raise RuntimeError("guest persistent flash changed outside exact 256-byte target")
    return boundary_sha, flash


def run_batch(root: Path, through: int = 20, *, stop_after_claim: int | None = None) -> dict:
    if PHYSICAL_BATCH_ENABLED:
        raise RuntimeError("physical dynamic batch remains disabled")
    checked_root(root)
    if not FIRST_STAGE <= through <= LAST_STAGE:
        raise RuntimeError("batch range must be GD18 through GD47")
    initial_flash = INITIAL / "evidence/working.flash"
    if digest(INITIAL / "boundary.json") != INITIAL_BOUNDARY_SHA256 or \
            digest(initial_flash) != INITIAL_FLASH_SHA256:
        raise RuntimeError("pinned post-GD17 guest source differs")
    if not root.exists():
        root.mkdir(parents=True)
        recovery.sync_directory(root.parent)
        baseline_flash = root / "baseline.flash"
        shutil.copyfile(initial_flash, baseline_flash)
        baseline = usb_exports(baseline_flash, root / "baseline-exports")
        if digest(baseline_flash) != INITIAL_FLASH_SHA256:
            raise RuntimeError("baseline USB exports altered flash")
    if not (root / "baseline-exports/manifest.json").is_file():
        raise RuntimeError("batch baseline export is incomplete; no replay")
    baseline = json.loads((root / "baseline-exports/manifest.json").read_text())
    checked_exports(root / "baseline-exports", baseline)
    if digest(root / "baseline.flash") != INITIAL_FLASH_SHA256:
        raise RuntimeError("batch baseline flash changed")
    reviewed = dict(offline.REVIEWED_PARENT_SHA256)
    reviewed[FIRST_STAGE] = INITIAL_BOUNDARY_SHA256
    source, completed = initial_flash, []
    with dynamic_parents(root, reviewed):
        for stage in range(FIRST_STAGE, through + 1):
            package_data(stage)
            ensure_probe(stage)
            parent = offline.reviewed_parent(stage)
            parent_sha = parent["sha256"]
            output = root / f"GD{stage:02d}"
            intent = root / f"GD{stage:02d}-batch-claim.json"
            if intent.exists() or output.exists():
                if not intent.is_file() or not output.is_dir():
                    raise RuntimeError(f"GD{stage:02d} partial batch claim; no automatic replay")
                saved = json.loads(intent.read_text(encoding="utf-8"))
                if (saved.get("stage") != stage or
                        saved.get("parent_sha256") != parent_sha or
                        saved.get("source_sha256") != digest(source) or
                        saved.get("baseline_sha256") != digest(root / "baseline-exports/manifest.json")):
                    raise RuntimeError("saved batch intent differs; no automatic replay")
            else:
                recovery.create_once(intent, {"kind": "v7_dynamic_guest_one_use_stage_v1",
                                              "stage": stage, "parent_sha256": parent_sha,
                                              "source_sha256": digest(source),
                                              "baseline_sha256": digest(root / "baseline-exports/manifest.json")})
                if stop_after_claim == stage:
                    raise RuntimeError(f"GD{stage:02d} stopped after durable claim")

                def factory(evidence: Path, index: int, package: dict):
                    return ExportGuestBackend(evidence, index, package, source, baseline)

                offline.run_stage(stage, output, factory)
            boundary_sha, source = checked_stage(stage, output, source, parent_sha,
                                                 baseline, reviewed)
            completed.append({"stage": stage, "boundary_sha256": boundary_sha,
                              "flash_sha256": digest(source),
                              "prewrite_directory_checks": 2,
                              "postwrite_usb_exports": 13})
    return {"scope": "disposable emulator only; no physical port",
            "through": through, "completed": completed,
            "physical_batch_enabled": False, "root": str(root)}


if __name__ == "__main__":
    print(json.dumps({"physical_batch_enabled": False,
                      "scope": "import run_batch for disposable guest only",
                      "initial_boundary_sha256": INITIAL_BOUNDARY_SHA256}, indent=2))
