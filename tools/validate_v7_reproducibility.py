"""Rebuild the v6 -> v7 source chain from the pinned local seed fixtures.

This is an offline reproducibility check. It never opens a calculator port or
changes the pinned seed files. It does not create the guest flash fixtures.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from build_resident_v7 import (
    V6_C_SHA256, V6_D_SHA256, V6_PACKAGE_SHA256,
    build as build_v7, verify as verify_v7,
)
from rebuild_resident_v6 import (
    DONOR_SHA256, SOURCE_SHA256,
    build as build_v6, verify as verify_v6,
)


V6_WRAPPERS = ROOT / ".build/resident-bundle-usb-v6"
SEEDS = {
    "source": (ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash",
               SOURCE_SHA256),
    "donor": (ROOT / ".build/two-stage-gc-restart-ezbusdwh/compacted.flash",
              DONOR_SHA256),
    "v6_installed_d": (ROOT / ".build/guest-resident-upgrade-jgpf0kie/working.flash",
                       V6_D_SHA256),
    "v6_installed_c": (ROOT / ".build/guest-resident-bundle-lkv9gkad/working.flash",
                       V6_C_SHA256),
    "v6_package": (ROOT / ".build/evo-sdk-release-v6-candidate.zip",
                   V6_PACKAGE_SHA256),
    "v6_wrapper_manifest": (V6_WRAPPERS / "manifest.json",
                            "fcf7411f26a302bc03ee58f2c54d5959ee2b4716f4b7b84a2259c08058020fda"),
    "v6_EVSA": (V6_WRAPPERS / "EVSA.8py2",
                 "a6449408236ba194a3128ea51d846ae42dcec667539fd9c03ce3937f9da5ecd7"),
    "v6_EVSB": (V6_WRAPPERS / "EVSB.8py2",
                 "f3433a89fb6ca76a78bb9df33e18f1fe5b8be84ca51814c421ce9b3b4ada0ef2"),
    "v6_EVSC": (V6_WRAPPERS / "EVSC.8py2",
                 "40d610ee940be6a1df84f0ff5cff4e9aa17ead6b455167ef0bd94fb3c892692c"),
    "v6_EVSD": (V6_WRAPPERS / "EVSD.8py2",
                 "ac402d17fa6ce4e881c934ff9bc7fae36a56f85cdee3ffbf5831359be3a75349"),
    "v6_EVCKPA": (V6_WRAPPERS / "EVCKPA.8py2",
                   "78ed805e627972acdcf9cf0041cbb4fbe6bea94ccb2a1a3f7c543f867a3efb91"),
}
V6_REFERENCE = ROOT / ".build/resident-v6-eager-candidate-retryall/v6-index.json"
V7_REFERENCE = ROOT / ".build/resident-v7-source-a/v7-index.json"


def file_hash(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def checked_seeds() -> dict[str, str]:
    verified = {}
    for name, (path, expected) in SEEDS.items():
        if not path.is_file() or file_hash(path) != expected:
            raise RuntimeError(f"missing or changed local v7 seed: {name}")
        verified[name] = expected
    for name, path in (("v6 index", V6_REFERENCE), ("v7 index", V7_REFERENCE)):
        if not path.is_file():
            raise RuntimeError(f"missing pinned {name} for comparison")
    return verified


def main() -> None:
    seeds = checked_seeds()
    output = Path(tempfile.mkdtemp(prefix="v7-source-repro-", dir=ROOT / ".build"))
    v6_dir, v7_dir = output / "v6", output / "v7"
    build_v6(SEEDS["source"][0], SEEDS["donor"][0], v6_dir)
    verify_v6(v6_dir)
    v6_ref = json.loads(V6_REFERENCE.read_text(encoding="utf-8"))
    v6_new = json.loads((v6_dir / "v6-index.json").read_text(encoding="utf-8"))
    if v6_new != v6_ref:
        raise RuntimeError("fresh v6 source index differs from pinned reference")
    build_v7(v6_dir, SEEDS["source"][0], SEEDS["v6_installed_d"][0],
             SEEDS["v6_installed_c"][0], V6_WRAPPERS, v7_dir)
    verify_v7(v7_dir)
    v7_ref = json.loads(V7_REFERENCE.read_text(encoding="utf-8"))
    v7_new = json.loads((v7_dir / "v7-index.json").read_text(encoding="utf-8"))
    if v7_new != v7_ref:
        raise RuntimeError("fresh v7 source index differs from pinned reference")
    # The source hash guard runs before either builder creates output. Check a
    # one-byte changed source without invoking the native compiler again.
    tampered = output / "tampered.flash"
    raw = bytearray(SEEDS["source"][0].read_bytes())
    raw[-1] ^= 1
    tampered.write_bytes(raw)
    try:
        build_v6(tampered, SEEDS["donor"][0], output / "tampered-v6")
    except RuntimeError as exc:
        if "input flash differs" not in str(exc):
            raise RuntimeError("changed source refused for an unexpected reason") from exc
    else:
        raise RuntimeError("changed source was accepted")
    for name, (path, expected) in SEEDS.items():
        if file_hash(path) != expected:
            raise RuntimeError(f"rebuild changed seed: {name}")
    result = {
        "seed_sha256": seeds,
        "v6_index_sha256": file_hash(v6_dir / "v6-index.json"),
        "v7_index_sha256": file_hash(v7_dir / "v7-index.json"),
        "v6_artifacts": len(v6_new["artifacts"]),
        "v7_artifacts": len(v7_new["artifacts"]),
        "changed_source_refused": True,
        "seed_files_unchanged": True,
        "guest_fixtures_regenerated": False,
        "scope": "offline source replay from pinned ignored fixtures; no USB",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                        encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
