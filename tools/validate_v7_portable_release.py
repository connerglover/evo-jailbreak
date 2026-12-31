"""Exercise v7 portable release from explicit disposable emulator seed paths."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile
import zipfile

from audit_launcher_registry import ROOT
from build_v7_portable_release import EXPECTED, build, file_hash, load_seeds
from materialize_resident_v7 import verify_zip


PATHS = {
    "source": ".build/resident-gc-final-gc-8sz93dfm/working.flash",
    "donor": ".build/two-stage-gc-restart-ezbusdwh/compacted.flash",
    "v6_d": ".build/guest-resident-upgrade-jgpf0kie/working.flash",
    "v6_c": ".build/guest-resident-bundle-lkv9gkad/working.flash",
    "v6_zip": ".build/evo-sdk-release-v6-candidate.zip",
    "v6_wrapper_manifest": ".build/resident-bundle-usb-v6/manifest.json",
    "v6_EVSA": ".build/resident-bundle-usb-v6/EVSA.8py2",
    "v6_EVSB": ".build/resident-bundle-usb-v6/EVSB.8py2",
    "v6_EVSC": ".build/resident-bundle-usb-v6/EVSC.8py2",
    "v6_EVSD": ".build/resident-bundle-usb-v6/EVSD.8py2",
    "v6_EVCKPA": ".build/resident-bundle-usb-v6/EVCKPA.8py2",
    "v7_d": ".build/guest-resident-upgrade-kaawjczu/working.flash",
    "v7_c": ".build/resident-v7-wrappers-zttau9r0/working.flash",
}


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="v7-portable-check-", dir=ROOT / ".build"))
    manifest = output / "inputs.json"
    preserved_zip = output / "preserved-v6.zip"
    preserved_evsa = output / "preserved-EVSA.8py2"
    shutil.copyfile(ROOT / PATHS["v6_zip"], preserved_zip)
    shutil.copyfile(ROOT / PATHS["v6_EVSA"], preserved_evsa)
    paths = {name: str(ROOT / path) for name, path in PATHS.items()}
    paths["v6_zip"] = str(preserved_zip)
    paths["v6_EVSA"] = str(preserved_evsa)
    manifest.write_text(json.dumps({"format": "evo-v7-preserved-inputs-v1",
                                    "inputs": {name: {"path": paths[name],
                                                      "sha256": expected}
                                               for name, expected in EXPECTED.items()}},
                                   indent=2) + "\n", encoding="utf-8")
    load_seeds(manifest)
    tampered = output / "changed-inputs.json"
    changed = json.loads(manifest.read_text(encoding="utf-8"))
    changed["inputs"]["v6_EVSA"]["sha256"] = "0" * 64
    tampered.write_text(json.dumps(changed), encoding="utf-8")
    try:
        load_seeds(tampered)
    except RuntimeError as exc:
        if "v6_EVSA" not in str(exc):
            raise RuntimeError("tampered wrapper refused at wrong input") from exc
    else:
        raise RuntimeError("tampered wrapper declaration was accepted")
    first = build(manifest, output / "first")
    second = build(manifest, output / "second")
    if first["zip_sha256"] != second["zip_sha256"]:
        raise RuntimeError("portable ZIP changed across independent output roots")
    package = output / "first/evo-sdk-release-v7-portable.zip"
    canonical = ROOT / ".build/evo-sdk-release-v7-candidate.zip"
    with zipfile.ZipFile(package) as portable, zipfile.ZipFile(canonical) as prior:
        if (set(portable.namelist()) != set(prior.namelist()) or
                any(portable.read(name) != prior.read(name)
                    for name in portable.namelist()
                    if name != "resident-v7-local-index.json")):
            raise RuntimeError("portable package payload differs from canonical v7")
    with zipfile.ZipFile(package) as original, zipfile.ZipFile(
            output / "changed.zip", "w", compression=zipfile.ZIP_DEFLATED) as changed_zip:
        target = ".build/resident-distinct-postgc-candidate-v7/stage-00-data.py"
        for name in original.namelist():
            data = original.read(name)
            if name == target:
                data = data[:-1] + bytes((data[-1] ^ 1,))
            changed_zip.writestr(name, data)
    try:
        verify_zip(output / "changed.zip")
    except RuntimeError as exc:
        if "artifact differs" not in str(exc):
            raise RuntimeError("corrupt ZIP refused at unexpected gate") from exc
    else:
        raise RuntimeError("corrupt portable ZIP was accepted")
    # A relocated extraction should need no source build directory.
    relocated = output / "relocated"
    with zipfile.ZipFile(package) as original:
        original.extractall(relocated)
    copied = relocated / ".build/resident-distinct-postgc-candidate-v7/stage-00-data.py"
    if file_hash(copied) != "72d9122aea12b782f91d48b0962650aad35b2578513cc4f55c7594ef5a0faf38":
        raise RuntimeError("relocated stage differs")
    summary = {"zip_sha256": first["zip_sha256"],
               "independent_roots_match": True,
               "altered_input_refused": True,
               "altered_zip_refused": True,
               "all_63_payload_files_match_canonical": True,
               "relocated_stage_present": copied.is_file(),
               "package_files": first["package_files"],
               "scope": "disposable emulator fixture; no physical USB",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
