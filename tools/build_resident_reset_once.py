"""Build an emulator-only, one-use Reset RAM request with an Archive marker.

EVRST is an archived Python comment with a final ASCII 1. The request clears
that byte's low bit to ASCII 0 before asking the OS for Reset RAM. The marker
record remains active so its consumed state survives Archive compaction.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from archive_checkpoint_scan import entries
from archive_python_record import encode
from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from build_resident_reset_request import build as build_guarded
from build_segmented_app_installer import fnv1a


NAME = "EVRST"
SOURCE = b"# EVRST reset once 1   \n"
TRANSFER_SOURCE = SOURCE.replace(b"\n", b"\r\n")
NEEDLE = b"# EVRST reset once 1"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def build(output: Path, fixture: Path, package: Path) -> dict:
    image = fixture.read_bytes()
    found = [item for item in entries(image)
             if item.name == NAME and item.status == 255]
    if len(found) != 1:
        raise RuntimeError("one active EVRST marker record required")
    item = found[0]
    data = image[16 + item.data:16 + item.header]
    header = image[16 + item.header:16 + item.header + 44]
    expected_data, expected_header = encode(NAME, SOURCE)
    if (data != expected_data or header != expected_header or
            data.count(NEEDLE) != 1):
        raise RuntimeError("guest EVRST record differs from exact source")
    marker_offset = data.index(NEEDLE) + len(NEEDLE) - 1
    if data[marker_offset] != ord("1"):
        raise RuntimeError("EVRST marker byte differs")
    base = build_guarded(output, fixture, package)
    native_file = output.parent / "native/reset.c"
    source = native_file.read_text(encoding="utf-8")
    fnv_anchor = "uint32_t evo_entry(void *self, uint32_t nargs, uint32_t nkw) {"
    scan_anchor = "        cursor = start - 44u;"
    reset_anchor = "    ((void (*)(uint32_t))0x00118725u)(12u);"
    required_anchor = "if (!ended || hook_found != 1u || checkpoint_found != 1u) return TAG(48);"
    for anchor in (fnv_anchor, scan_anchor, reset_anchor, required_anchor):
        if source.count(anchor) != 1:
            raise RuntimeError(f"reset source anchor changed: {anchor}")
    marker_fnv = """static uint32_t fnv_marker(const volatile uint8_t *bytes,
                           uint32_t count, uint32_t offset) {
    uint32_t value = 0x811c9dc5u;
    for (uint32_t at = 0; at < count; ++at) {
        uint32_t byte = bytes[at];
        if (at == offset) {
            if (byte != '1' && byte != '0') return 0u;
            byte = '1';
        }
        value = (value ^ byte) * 0x01000193u;
    }
    return value;
}

"""
    source = source.replace(fnv_anchor, marker_fnv + fnv_anchor)
    source = source.replace("uint32_t hook_found = 0u, checkpoint_found = 0u, ended = 0u;",
        "uint32_t hook_found = 0u, checkpoint_found = 0u, marker_found = 0u, ended = 0u;\n"
        "    volatile uint8_t *marker = (volatile uint8_t *)0u;")
    marker_scan = f"""        if (status == 255u &&
                named((const volatile uint32_t *)(uintptr_t)(cursor + 28u),
                      0xe815e804u, 0xe812e811u, 0x0000e813u, 0u)) {{
            if (++marker_found != 1u || length != {len(data)}u ||
                    fnv_marker((const volatile uint8_t *)(uintptr_t)start,
                               length + 44u, {marker_offset}u) !=
                        0x{fnv1a(data + header):08x}u) return TAG(50);
            marker = (volatile uint8_t *)(uintptr_t)(start + {marker_offset}u);
        }}
"""
    source = source.replace(scan_anchor, marker_scan + scan_anchor)
    source = source.replace(required_anchor,
        "if (!ended || hook_found != 1u || checkpoint_found != 1u ||\n"
        "            marker_found != 1u) return TAG(48);")
    consume = """    if (*marker == '0') return TAG(49);
    if (*marker != '1') return TAG(50);
    uintptr_t word_addr = ((uintptr_t)marker) & ~(uintptr_t)3u;
    uint32_t before = *(const volatile uint32_t *)word_addr;
    uint32_t bit = 1u << ((((uintptr_t)marker) & 3u) * 8u);
    uint32_t after = before & ~bit;
    if (after == before ||
            !((uint32_t (*)(uintptr_t, const uint32_t *, uint32_t))0x001038a9u)
                (word_addr, &after, 4u) ||
            *(const volatile uint32_t *)word_addr != after) return TAG(51);
"""
    source = source.replace(reset_anchor, consume + reset_anchor)
    native_file = output.parent / "native/reset-once.c"
    native_file.write_text(source, encoding="utf-8")
    payload, _ = compile_payload(native_file, output.parent / "native/reset-once")
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    output.write_text("# Emulator-only EVRST one-use Reset RAM request.\n" +
                      loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                      encoding="utf-8")
    return {**base, "program_sha256": digest(output.read_bytes()),
            "marker_name": NAME, "marker_offset": marker_offset,
            "marker_record_length": len(data),
            "marker_original_fnv": f"0x{fnv1a(data + header):08x}",
            "scope": "emulator-only one-use reset; no physical package"}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.fixture, args.package), indent=2))
