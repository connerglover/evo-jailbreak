"""Host-patch an emulator GCFIXD runner with an EVSA all-module gate.

EVCKPA may be durable before the four grouped modules are transferred. EVSA
is transferred last; its native payload validates B-D and the staging span
before it performs the first flash data write. This never targets hardware.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_segmented_app_installer import fnv1a
from package_resident_bundle_transfer import archived_wrapper
from usb_client import load_client
from validate_guest_grouped_bundle import build_runner


SOURCE = ROOT / ".build/guest-resident-upgrade-ta8aqbsi/working.flash"
PACKAGE = ROOT / ".build/resident-bundle-usb-v3"
BUNDLE = ROOT / ".build/resident-distinct-postgc-candidate-v3/bundle"
COMPLETE = ROOT / ".build/resident-bundle-wrappers-4yeuj4cb/working.flash"
ORDER = ("EVCKPA", "EVSB", "EVSC", "EVSD", "EVSA")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def record(image: bytes, name: str):
    found = [e for e in entries(image) if e.name == name and e.status == 255]
    if len(found) != 1:
        raise RuntimeError(f"expected one active {name}")
    return found[0]


def words(name: str) -> tuple[int, int, int, int]:
    tokens = [0xe800 + ord(ch) - ord("A") for ch in name]
    return struct.unpack("<4I", struct.pack("<8H", *(tokens + [0] * (8 - len(tokens)))))


def preflight_source(package: dict, reference: bytes, expected_data: bytes) -> str:
    guard = ["    /* Require the entire grouped package before stage zero writes. */",
             "    uint32_t ready = 0u, probe = 0x00ffffd4u, free_probe = 0u;",
             "    for (uint32_t n = 0u; n < 64u; ++n) {",
             "        volatile const uint32_t *header =",
             "            (volatile const uint32_t *)(uintptr_t)probe;",
             "        if (header[0] == 0xffffffffu) { free_probe = probe; break; }",
             "        uint32_t length = header[4], padded = (length + 3u) & ~3u;",
             "        uint32_t status = *(volatile const uint8_t *)(uintptr_t)(probe + 4u);",
             "        if (header[0] != 0x23455432u || !length ||",
             "                probe < 0x0068002cu || padded > probe - 0x0068002cu ||",
             "                (status != 0u && status != 255u)) return TAG(53);"]
    indexed = {item["name"]: item for item in package["records"]}
    for bit, name in enumerate(("EVSB", "EVSC", "EVSD")):
        entry = record(reference, name)
        item = indexed[name]
        full = reference[16 + entry.data:16 + entry.header + 44]
        if (entry.length != item["archive_length"] or
                digest(reference[16 + entry.data:16 + entry.data + entry.length]) !=
                item["archive_data_sha256"] or
                digest(reference[16 + entry.header:16 + entry.header + 44]) !=
                item["archive_header_sha256"]):
            raise RuntimeError(f"{name} reference differs from package")
        a, b, c, d = words(name)
        guard.extend((
            f"        if (header[6] == 8u && header[7] == 0x{a:08x}u &&",
            f"                header[8] == 0x{b:08x}u && header[9] == 0x{c:08x}u &&",
            f"                header[10] == 0x{d:08x}u) {{",
            f"            if (status != 255u || header[3] != 17u ||",
            f"                    length != {entry.length}u || (ready & {1 << bit}u) ||",
            f"                    fnv(probe - padded, padded + 44u) != 0x{fnv1a(full):08x}u)",
            "                return TAG(53);",
            f"            ready |= {1 << bit}u;",
            "        }"))
    hashes = [fnv1a(expected_data[block * 256:(block + 1) * 256])
              for block in range(24)]
    guard.extend((
        "        probe -= padded + 44u;",
        "    }",
        "    if (ready != 7u || !free_probe ||",
        "            free_probe < 0x00680000u + NEW_LENGTH + 44u) return TAG(53);",
        "    const uint32_t *expected_block;",
        "    __asm volatile(\"adr %0, 1f\\n\\tb 2f\\n\\t.balign 4\\n1:\\n\"",
        *[f'                   ".word 0x{value:08x}\\n"' for value in hashes],
        '                   "2:\\n" : "=r"(expected_block));'))
    erased = fnv1a(b"\xff" * 256)
    guard.extend((
        "    uint32_t contiguous = 1u, stage_target = free_probe - NEW_LENGTH;",
        "    for (uint32_t block = 0u; block < 24u; ++block) {",
        "        uint32_t value = fnv(stage_target + block * 256u, 256u);",
        "        if (contiguous && value == expected_block[block]) continue;",
        "        if (contiguous && block < 6u) {",
        "            uint32_t compatible = 1u;",
        "            for (uint32_t word = 0u; word < 64u; ++word) {",
        "                uint32_t prior = *(volatile const uint32_t *)(uintptr_t)",
        "                    (stage_target + block * 256u + word * 4u);",
        "                uint32_t expected = wanted[block * 64u + word];",
        "                if ((prior & expected) != expected) compatible = 0u;",
        "            }",
        "            if (compatible) { contiguous = 0u; continue; }",
        "        }",
        f"        if (value == 0x{erased:08x}u) contiguous = 0u;",
        "        else return TAG(54);",
        "    }",
        "    for (uint32_t at = free_probe; at < free_probe + 44u; ++at)",
        "        if (*(volatile const uint8_t *)(uintptr_t)at != 255u)",
        "            return TAG(54);"))
    return "\n".join(guard) + "\n"


def build_guarded(output: Path, source: bytes, package: dict,
                  reference: bytes) -> tuple[bytes, Path, dict]:
    original_bundle = json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    expected_data = (BUNDLE / "GCFIXC.data.bin").read_bytes()
    expected_header = (BUNDLE / "GCFIXC.header.bin").read_bytes()
    if len(expected_data) != 6144 or len(expected_header) != 44:
        raise RuntimeError("GCFIXC reference record changed")
    c_source = (BUNDLE / "EVSA.c").read_text(encoding="utf-8")
    marker = "    uint32_t cursor = 0x00ffffd4u;"
    if c_source.count(marker) != 1:
        raise RuntimeError("EVSA insertion point changed")
    c_source = c_source.replace(marker,
                                preflight_source(package, reference, expected_data) + marker)
    c_file = output / "EVSA-gated.c"
    c_file.write_text(c_source, encoding="utf-8")
    native, _ = compile_payload(c_file, output / "EVSA-native")
    if len(native) > 4000 or len(native) % 4:
        raise RuntimeError(f"gated EVSA native size {len(native)} exceeds decoder buffer")
    py_source = (b"# Emulator-only grouped stage.\r\nPAYLOAD = " +
                 bytes_literal(native).encode("ascii") + b"\r\n")
    program = output / "EVSA.py"
    program.write_bytes(py_source)
    client = load_client()
    wrapper = output / "EVSA.8py2"
    wrapper.write_bytes(archived_wrapper(client, "EVSA", py_source))
    upgraded = dict(original_bundle)
    upgraded["modules"] = [dict(item) for item in original_bundle["modules"]]
    first = upgraded["modules"][0]
    first.update({"file": str(program), "program_sha256": digest(py_source),
                  "record_length": 25 + 4 + len(py_source) + 1,
                  "payload_bytes": len(native),
                  "payload_fnv": f"0x{fnv1a(native):08x}"})
    (output / "runner").mkdir()
    runner = build_runner(output / "runner", upgraded, expected_data,
                          expected_header, old_name="GCFIXD")
    hook = record(source, "GCFIXD")
    current = source[16 + hook.data + 8192:16 + hook.data + 8192 + len(runner)]
    if len(runner) != len(current) or len(runner) != 2720:
        raise RuntimeError("boot copy length cannot hold gated runner")
    patched = bytearray(source)
    patched[16 + hook.data + 8192:16 + hook.data + 8192 + len(runner)] = runner
    if (patched[16 + hook.data:16 + hook.data + 8192] !=
            source[16 + hook.data:16 + hook.data + 8192] or
            patched[16 + 0x380000:16 + 0x680000] !=
            source[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("host fixture patch changed guarded prefix or signed images")
    (output / "patched.flash").write_bytes(patched)
    (output / "bundle-manifest.json").write_text(
        json.dumps(upgraded, indent=2) + "\n", encoding="utf-8")
    return bytes(patched), wrapper, {"gated_payload_bytes": len(native),
                                     "runner_bytes": len(runner),
                                     "gated_evsa_record_length": first["record_length"],
                                     "patched_gcfixed_sha256": digest(patched)}


def main() -> None:
    audit(ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    source = SOURCE.read_bytes()
    reference = COMPLETE.read_bytes()
    package = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    output = Path(tempfile.mkdtemp(prefix="resident-full-gate-", dir=ROOT / ".build"))
    patched, wrapper, details = build_guarded(output, source, package, reference)
    result = {**details, "gated_wrapper_sha256": digest(wrapper.read_bytes()),
              "scope": "host-patched disposable emulator fixture; no hardware package",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
