"""Build a source-generated, emulator-only resident recovery candidate.

The candidate contains a patched GCFIXD data image, guarded EVSA source and
wrapper, and the four existing wrappers in checkpoint-first order. It does
not enable a hardware installer or write any calculator flash.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from probe_resident_full_module_gate import (
    COMPLETE, ORDER, PACKAGE, SOURCE, build_guarded, digest, record,
)


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    audit(bundle)
    source = SOURCE.read_bytes()
    reference = COMPLETE.read_bytes()
    package = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    output = Path(tempfile.mkdtemp(prefix="resident-full-gate-candidate-",
                                   dir=ROOT / ".build"))
    patched, guarded, details = build_guarded(output, source, package, reference)
    old = record(patched, "GCFIXD")
    hook_data = patched[16 + old.data:16 + old.header]
    hook_header = patched[16 + old.header:16 + old.header + 44]
    if (len(hook_data) != 12288 or
        hook_data[:8192] != source[16 + old.data:16 + old.data + 8192] or
        hook_header != source[16 + old.header:16 + old.header + 44]):
        raise RuntimeError("source-generated hook changed its boot prefix or header")
    (output / "GCFIXD.data.bin").write_bytes(hook_data)
    (output / "GCFIXD.header.bin").write_bytes(hook_header)
    indexed = {item["name"]: item for item in package["records"]}
    wrappers = []
    for name in ORDER:
        target = output / f"{name}.8py2"
        if name == "EVSA":
            if target != guarded:
                raise RuntimeError("guarded EVSA path changed")
        else:
            item = indexed[name]
            original = Path(item["wrapper"])
            if digest(original.read_bytes()) != item["wrapper_sha256"]:
                raise RuntimeError(f"{name} original wrapper changed")
            shutil.copyfile(original, target)
        wrappers.append({"name": name, "file": target.name,
                         "sha256": digest(target.read_bytes())})
    result = {"scope": "emulator-only candidate; no hardware mode",
              "transfer_order": list(ORDER), "wrappers": wrappers,
              "hook_data_sha256": digest(hook_data),
              "hook_header_sha256": digest(hook_header),
              "source_flash_sha256": digest(source),
              "patched_flash_sha256": digest(patched),
              "guarded_evsa_payload_bytes": details["gated_payload_bytes"],
              "runner_bytes": details["runner_bytes"],
              "GCFIXC_data_sha256": digest((ROOT / ".build/resident-distinct-postgc-candidate-v3/bundle/GCFIXC.data.bin").read_bytes()),
              "candidate_dir": str(output)}
    (output / "candidate.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
