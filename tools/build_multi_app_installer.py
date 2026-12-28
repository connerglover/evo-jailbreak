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
from relocate_stock_smartpad import build_image as relocate_smartpad


HOLDER_SIZE = 4096
CHILD1_OFFSET = 1536
CHILD2_OFFSET = 2816


def build_hub(line: str, bundle: Path, output: Path, *,
              stock_smartpad_child: bool = False) -> dict:
    _, header = parse_layout(line)
    holder_start = header - HOLDER_SIZE
    scratch = output.parent / (output.stem + "-sources")
    scratch.mkdir(parents=True, exist_ok=True)
    children = []
    embedded = []
    color, color_manifest = build_image(ROOT / "payload/evo_color_app.c",
                                        scratch / "EvoColor",
                                        holder_start + CHILD1_OFFSET,
                                        name="EvoColor", app_id=0xBA)
    children.append(color_manifest)
    embedded.append((CHILD1_OFFSET, color))
    if stock_smartpad_child:
        second, second_manifest = relocate_smartpad(bundle, holder_start + CHILD2_OFFSET)
    else:
        second, second_manifest = build_image(ROOT / "payload/evo_two_app.c",
                                              scratch / "EvoTwo",
                                              holder_start + CHILD2_OFFSET,
                                              name="EvoTwo", app_id=0xBB)
    children.append(second_manifest)
    embedded.append((CHILD2_OFFSET, second))
    for image_manifest in children:
        if image_manifest["signature_tlv_present"]:
            raise RuntimeError("child unexpectedly contains a signature")
    hub_template = (ROOT / "payload/evo_app_hub.c.in").read_text(encoding="utf-8")
    hub_source = scratch / "evo_app_hub.c"
    hub_source.write_text(
        hub_template.replace("@CHILD1_CALLBACK@", children[0]["callback_vma"])
                    .replace("@CHILD2_CALLBACK@", children[1]["callback_vma"]),
        encoding="utf-8")
    manifest = build_installer(line, bundle, output, source=hub_source,
                               name="EvoHub", holder_size=HOLDER_SIZE,
                               embedded_images=tuple(embedded),
                               dynamic_archive_count=True)
    manifest["child_images"] = children
    manifest["scope"] = "experimental two-child Archive hub; emulator validation only"
    output.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n",
                                           encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--stock-smartpad-child", action="store_true",
                        help="use relocated signature-free SmartPad as the Down child")
    parser.add_argument("--bundle", type=Path, default=ROOT /
                        "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    args = parser.parse_args()
    print(json.dumps(build_hub(args.layout, args.bundle.resolve(),
                               args.output.resolve(),
                               stock_smartpad_child=args.stock_smartpad_child), indent=2))


if __name__ == "__main__":
    main()
