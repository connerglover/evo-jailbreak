"""Check Home icon RLE against pinned stock assets and an original example."""

from __future__ import annotations

import hashlib
import json
import zipfile

from audit_launcher_registry import ROOT, PACKAGE_TO_VMA, audit
from home_icon import decode, encode, example_icon


ASSETS = ((0x534252, 0x534446), (0x534446, 0x5346BA),
          (0x5346BA, 0x53487E), (0x53487E, 0x534AF2))


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    audit(bundle)
    with zipfile.ZipFile(bundle) as archive:
        package = archive.read("TI84Evo_Package.84pk2")
    for start, end in ASSETS:
        raw = package[start - PACKAGE_TO_VMA:end - PACKAGE_TO_VMA]
        palette, pixels = decode(raw)
        if encode(palette, pixels) != raw:
            raise RuntimeError(f"stock Home asset {start:#x} failed exact round trip")
    example = example_icon()
    palette, pixels = decode(example)
    if len(palette) != 3 or len(set(pixels)) != 3:
        raise RuntimeError("original example icon failed validation")
    print(json.dumps({"stock_assets_exact_round_trip": len(ASSETS),
                      "original_example_bytes": len(example),
                      "original_example_sha256": hashlib.sha256(example).hexdigest(),
                      "scope": "stock asset codec check; Home integration is checked by probe_stacked_original_app.py"},
                     indent=2))


if __name__ == "__main__":
    main()
