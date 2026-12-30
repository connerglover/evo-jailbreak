"""Reject changed package inputs and transfer artifacts before guest writes."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

import dynamic_gc_package_manifest as package
from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build_checkpoint_append_probe import FIXTURE_MANIFEST


def refused(call) -> None:
    try:
        call()
    except ValueError:
        return
    raise RuntimeError("changed package was accepted")


def main() -> None:
    source = (ROOT / ".build/gc-fix14-tcng4mv1/working.flash").read_bytes()
    if package.manifest_digest(source) == FIXTURE_MANIFEST:
        raise RuntimeError("package manifest still equals the fixed fixture marker")
    original_root, original_paths = package.ROOT, package.SOURCE_PATHS
    try:
        with tempfile.TemporaryDirectory(prefix="gc-package-", dir=ROOT / ".build") as tmp:
            base = Path(tmp)
            package.ROOT = base
            package.SOURCE_PATHS = ("source.txt",)
            (base / "source.txt").write_bytes(b"version one\n")
            modules = {name: base / f"{name}.py" for name in package.STAGE_NAMES}
            for name, path in modules.items():
                path.write_bytes((name + "\n").encode("ascii"))
            index_file = base / "package-manifest.json"
            index = package.write_index(index_file, source, modules)
            if (package.manifest_digest(source).hex() != index["manifest_sha256"] or
                    package.verify_index(index_file, source, modules) != index):
                raise RuntimeError("valid package index did not round-trip")
            modules["DYFIN"].write_bytes(b"changed\n")
            refused(lambda: package.verify_index(index_file, source, modules))
            modules["DYFIN"].write_bytes(b"DYFIN\n")
            (base / "source.txt").write_bytes(b"version two\n")
            refused(lambda: package.verify_index(index_file, source, modules))
            (base / "source.txt").write_bytes(b"version one\n")
            old = next(item for item in entries(source)
                       if item.name == "GCFIXB" and item.status == 255)
            changed_old = bytearray(source)
            changed_old[16 + old.data + 48] ^= 1
            refused(lambda: package.verify_index(index_file, changed_old, modules))
            altered = json.loads(index_file.read_text(encoding="utf-8"))
            del altered["artifacts_sha256"]["DYCKP"]
            index_file.write_text(json.dumps(altered), encoding="utf-8")
            refused(lambda: package.verify_index(index_file, source, modules))
            print("PACKAGE", len(index["artifacts_sha256"]),
                  index["manifest_sha256"], "4 refusals")
    finally:
        package.ROOT, package.SOURCE_PATHS = original_root, original_paths


if __name__ == "__main__":
    main()
