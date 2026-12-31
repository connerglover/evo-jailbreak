"""Exercise a portable v7 ZIP at the desktop controller's read-only gate.

This is an offline/fake-USB control. It cannot open a port or run a writer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile

from audit_launcher_registry import ROOT
from preflight_resident_v6_usb import BASELINE_INDEX, baseline, identity, parse_info
import run_resident_v7_usb as installer
from run_v7_portable_usb import EXPECTED_GCRES, package
from usb_client import load_client


INFO = """  bsp-version: 7.1.0
  id: 123456789
  pkg-version: 7.1.0.4421
  product: 23-42
  total-flash: 16777216
  total-ram: 1048576
"""
STAGE_DIR = Path(".build/resident-distinct-postgc-candidate-v7")
WRAPPER_DIR = Path(".build/resident-bundle-usb-v7")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def refused(call, phrase: str) -> None:
    try:
        call()
    except RuntimeError as exc:
        if phrase not in str(exc):
            raise RuntimeError(f"refused for an unexpected reason: {exc}") from exc
    else:
        raise RuntimeError(f"expected refusal containing {phrase!r}")


def extracted_metadata(zip_path: Path, destination: Path) -> tuple[dict, dict]:
    """Verify the whole ZIP and canonical payload index before extracting."""
    verified = package(zip_path)
    destination.mkdir()
    with zipfile.ZipFile(zip_path) as archive:
        index = json.loads(archive.read("resident-v7-local-index.json"))
        files = index["files"]
        if len(files) != verified["payload_files"]:
            raise RuntimeError("portable payload index count differs")
        for name, expected in files.items():
            # package() has already checked the complete pinned name set and
            # each member hash; enforce the destination boundary again here.
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or not name.startswith(
                    (STAGE_DIR.as_posix() + "/", WRAPPER_DIR.as_posix() + "/")):
                raise RuntimeError(f"unsafe portable member: {name}")
            data = archive.read(name)
            if digest(data) != expected:
                raise RuntimeError(f"portable index differs: {name}")
            target = destination / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            if digest(target.read_bytes()) != expected:
                raise RuntimeError(f"extracted portable member differs: {name}")
    stage = json.loads((destination / STAGE_DIR / "manifest.json").read_text())
    wrappers = json.loads((destination / WRAPPER_DIR / "manifest.json").read_text())
    by_index = {row["index"]: row for row in stage["stages"]}
    indices = [row["index"] for row in stage["stages"]]
    if (len(by_index) != 41 or indices != sorted(by_index) or
            len(wrappers["records"]) != 5 or
            wrappers["source_hook_data_sha256"] != stage["target_data_sha256"] or
            wrappers["source_hook_header_sha256"] != stage["target_header_sha256"]):
        raise RuntimeError("extracted stage and wrapper manifests differ")
    metadata = {"stages": stage, "wrappers": wrappers, "indices": indices,
                "by_index": by_index, "client": load_client()}
    return verified, metadata


class FakeUsb:
    """Supply saved exports to the real Controller gate; reject every write."""

    def __init__(self, exports: dict[str, bytes], journal_dir: Path):
        self.info_text = INFO
        self.gcres_lines = EXPECTED_GCRES
        self.exports = exports
        self.journal_dir = journal_dir
        self.saved = baseline(BASELINE_INDEX, load_client())
        self.calls: list[str] = []
        self.records: list[dict] = []

    def info(self) -> str:
        self.calls.append("info")
        return self.info_text

    def gdnext(self) -> int:
        self.calls.append("gdnext")
        return 64

    def gcres(self) -> tuple[str, ...]:
        self.calls.append("gcres")
        return self.gcres_lines

    def call(self, *args: str) -> str:
        self.calls.append(args[0])
        if args == ("--get-info",):
            return self.info_text
        if args == ("--list-files",):
            return "\n".join(f"{name} type= {item['type']} size= {item['size']} ARC"
                             for name, item in self.saved.items())
        if len(args) == 4 and args[0] == "--get-file":
            name, kind, target = args[1:]
            if name not in self.saved or int(kind) != self.saved[name]["type"]:
                raise RuntimeError("fake export requested an unknown variable")
            Path(target).write_bytes(self.exports[name])
            return ""
        raise RuntimeError(f"offline fake rejected USB command: {args[0]}")

    def record(self, row: dict) -> None:
        self.records.append(row)

    def verify_visible_backup(self, extra: tuple[str, ...], manifest: dict) -> bool:
        if extra or tuple(manifest["transfer_order"]) != installer.ORDER:
            raise RuntimeError("offline fake wrapper prefix differs")
        # Execute the desktop adapter's actual directory, export, checksum,
        # and second-read backup gate using a synthetic read-only transport.
        return installer.DesktopUsb.verify_visible_backup(self, extra, manifest)

    def stage(self, *_):
        raise RuntimeError("offline fake cannot run a stage writer")

    def transfer_wrapper(self, *_):
        raise RuntimeError("offline fake cannot transfer a wrapper")


def exercise(zip_path: Path, output: Path) -> dict:
    if output.exists():
        raise RuntimeError("offline evidence directory already exists")
    output.mkdir(parents=True)
    verified, metadata = extracted_metadata(zip_path, output / "package")
    tampered_zip = output / "changed-index.zip"
    with zipfile.ZipFile(zip_path) as source, zipfile.ZipFile(
            tampered_zip, "w", compression=zipfile.ZIP_DEFLATED) as changed:
        for name in source.namelist():
            data = source.read(name)
            if name == "resident-v7-local-index.json":
                index = json.loads(data)
                first = next(iter(index["files"]))
                index["files"][first] = "0" * 64
                data = json.dumps(index).encode()
            changed.writestr(name, data)
    refused(lambda: extracted_metadata(tampered_zip, output / "bad-package"),
            "artifact differs")
    if (output / "bad-package").exists():
        raise RuntimeError("changed ZIP index reached extraction")
    saved = baseline(BASELINE_INDEX, load_client())
    exports = {name: (BASELINE_INDEX.parent / row["filename"]).read_bytes()
               for name, row in saved.items()}
    expected_identity = digest(json.dumps(identity(parse_info(INFO)), sort_keys=True).encode())
    fake = FakeUsb(exports, output)
    journal = installer.Journal(output / "fake-controller.jsonl")
    controller = installer.Controller(fake, journal, metadata,
                                      expected_identity=expected_identity,
                                      package_sha256=verified["zip_sha256"])
    if controller.gate(fresh=True) != 64:
        raise RuntimeError("portable controller did not stop at GDNEXT 64")
    if (fake.calls != ["info", "gdnext", "gcres", "--get-info", "--list-files",
                       *(["--get-file"] * len(exports)), "--list-files", "--get-info"] or
            not journal.has("visible_backup_checked") or
            journal.events()[0].get("package_sha256") != verified["zip_sha256"] or
            len(fake.records) != 1 or fake.records[0]["event"] != "v7_visible_backup_verified"):
        raise RuntimeError("controller did not require the visible export backup")
    refused(lambda: journal.bind(expected_identity, installer.ZIP_SHA256),
            "another package")

    changed = dict(exports)
    first = next(iter(changed))
    changed[first] = changed[first][:-1] + bytes((changed[first][-1] ^ 1,))
    bad_backup = FakeUsb(changed, output)
    refused(lambda: installer.Controller(
        bad_backup, installer.Journal(output / "bad-backup.jsonl"), metadata,
        expected_identity=expected_identity,
        package_sha256=verified["zip_sha256"]).gate(fresh=True), "backup")
    if "--get-file" not in bad_backup.calls or "--list-files" not in bad_backup.calls:
        raise RuntimeError("backup refusal did not reach the export check")

    bad_layout = FakeUsb(exports, output)
    bad_layout.gcres_lines = (EXPECTED_GCRES[0], "GCSPACE 16517352 0", EXPECTED_GCRES[2])
    refused(lambda: installer.Controller(
        bad_layout, installer.Journal(output / "bad-layout.jsonl"), metadata,
        expected_identity=expected_identity,
        package_sha256=verified["zip_sha256"]).gate(fresh=True), "layout")
    if "--get-file" in bad_layout.calls:
        raise RuntimeError("changed layout reached the backup gate")

    bad_identity = FakeUsb(exports, output)
    bad_identity.info_text = INFO.replace("123456789", "123456788")
    refused(lambda: installer.Controller(
        bad_identity, installer.Journal(output / "bad-identity.jsonl"), metadata,
        expected_identity=expected_identity,
        package_sha256=verified["zip_sha256"]).gate(fresh=True), "identity")
    if bad_identity.calls != ["info"]:
        raise RuntimeError("wrong identity reached an Archive operation")
    summary = {"zip_sha256": verified["zip_sha256"],
               "journal_package_sha256": journal.events()[0]["package_sha256"],
               "payload_files": verified["payload_files"],
               "stage_count": len(metadata["indices"]),
               "wrapper_count": len(metadata["wrappers"]["records"]),
               "saved_archive_exports": len(exports),
               "fake_usb_export_calls": fake.calls.count("--get-file"),
               "changed_zip_index_refused_before_extraction": True,
               "controller_gate": "GDNEXT 64",
               "wrong_identity_layout_backup_refused": True,
               "different_package_resume_refused": True,
               "writer_calls": 0,
               "scope": "portable extraction and desktop-controller fake preflight; no USB"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--output", type=Path,
                        help="new offline evidence directory (defaults to a unique .build path)")
    args = parser.parse_args()
    output = args.output or Path(tempfile.mkdtemp(prefix="v7-bridge-", dir=ROOT / ".build")) / "evidence"
    print(json.dumps(exercise(args.zip.resolve(), output.resolve()), indent=2))


if __name__ == "__main__":
    main()
