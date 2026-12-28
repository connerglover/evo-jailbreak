"""Build an emulator-only Archive hub with two complete unsigned child images.

The hub occupies the one free OS launcher slot. Its child images are embedded
inside the same archived holder and are called by the hub, not independently
registered with the OS App table. Hardware behavior is unverified.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_launcher_registry import ROOT
from build_layout_app_installer import build_installer, parse_layout
from build_unsigned_app_image import build_image


HOLDER_SIZE = 4096
CHILD1_OFFSET = 1536
CHILD2_OFFSET = 2816


def build_hub(line: str, bundle: Path, output: Path) -> dict:
    _, header = parse_layout(line)
    holder_start = header - HOLDER_SIZE
    scratch = output.parent / (output.stem + "-sources")
    scratch.mkdir(parents=True, exist_ok=True)
    child_specs = (
        (CHILD1_OFFSET, ROOT / "payload/evo_color_app.c", "EvoColor", 0xBA),
        (CHILD2_OFFSET, ROOT / "payload/evo_two_app.c", "EvoTwo", 0xBB),
    )
    children = []
    embedded = []
    for offset, source, name, app_id in child_specs:
        image, image_manifest = build_image(source, scratch / name,
                                            holder_start + offset,
                                            name=name, app_id=app_id)
        if image_manifest["signature_tlv_present"]:
            raise RuntimeError(f"{name} unexpectedly contains a signature")
        children.append(image_manifest)
        embedded.append((offset, image))
    hub_template = (ROOT / "payload/evo_app_hub.c.in").read_text(encoding="utf-8")
    hub_source = scratch / "evo_app_hub.c"
    hub_source.write_text(
        hub_template.replace("@CHILD1_CALLBACK@", children[0]["callback_vma"])
                    .replace("@CHILD2_CALLBACK@", children[1]["callback_vma"]),
        encoding="utf-8")
    manifest = build_installer(line, bundle, output, source=hub_source,
                               name="EvoHub", holder_size=HOLDER_SIZE,
                               embedded_images=tuple(embedded))
    manifest["child_images"] = children
    manifest["scope"] = "experimental two-child Archive hub; emulator validation only"
    output.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n",
                                           encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, default=ROOT /
                        "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    args = parser.parse_args()
    print(json.dumps(build_hub(args.layout, args.bundle.resolve(),
                               args.output.resolve()), indent=2))


if __name__ == "__main__":
    main()
