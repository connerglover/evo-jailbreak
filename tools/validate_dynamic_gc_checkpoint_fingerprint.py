"""Check legacy and package-derived checkpoint guards in compiled GC stages."""

from __future__ import annotations

from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_dynamic_gc_finalize import build as build_finalizer
from build_dynamic_gc_stage import build as build_stage
from build_segmented_app_installer import fnv1a
from install_checkpoint import record


def fingerprint(manifest: bytes) -> str:
    data, header = record("EVCKPA", manifest, 7, 23)
    return f"0x{fnv1a(data + header):08x}u"


def main() -> None:
    custom = bytes.fromhex("10" * 32)
    if fingerprint(FIXTURE_MANIFEST) != "0xa005e482u" or \
            fingerprint(custom) == fingerprint(FIXTURE_MANIFEST):
        raise RuntimeError("legacy checkpoint fingerprint changed")
    with tempfile.TemporaryDirectory(prefix="gc-check-fnv-", dir=ROOT / ".build") as tmp:
        output = Path(tmp)
        for label, manifest in (("legacy", FIXTURE_MANIFEST), ("custom", custom)):
            stage = output / f"{label}-stage.py"
            final = output / f"{label}-final.py"
            build_stage(stage, checkpoint_manifest=manifest, module_only=True)
            build_finalizer(final, checkpoint_manifest=manifest, module_only=True)
            wanted = fingerprint(manifest)
            stage_source = stage.with_suffix(".c").read_text(encoding="utf-8")
            final_source = final.with_suffix(".c").read_text(encoding="utf-8")
            if (f"#define CHECKPOINT_RECORD_FNV {wanted}" not in stage_source or
                    f"#define CHECKPOINT_FNV {wanted}" not in final_source):
                raise RuntimeError(f"{label} stage or finalizer used wrong checkpoint guard")
        print("CHECKFNV", fingerprint(FIXTURE_MANIFEST), fingerprint(custom))


if __name__ == "__main__":
    main()
