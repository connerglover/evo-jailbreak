"""Audit the fixed app records and launcher bounds in Evo OS 7.1.0.4421.

This reads the supplied firmware only. It does not patch a bundle or contact a
calculator. Addresses are nonsecure flash VMAs from this exact OS build.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import zipfile


ROOT = Path(__file__).resolve().parents[1]
BUNDLE_SHA256 = "86fe1b026bbea4538511f6b3241b19c77361dfb95259d0105c941a2459953a96"
PACKAGE_TO_VMA = 0x280000
OS_PACKAGE_START = 0x100000
OS_VMA_START = 0x380000
APP_RECORD_LIST_VMA = 0x613306
UNSIGNED_APP_MESSAGE_VMA = 0x56E4FD
UNSIGNED_APP_ENTRY_VMA = 0x56E4F2
UNSIGNED_APP_TABLE_SLOT_VMA = 0x518148
APP_RECORDS = (
    (0x00672BF4, 0xB1, "Conics"),
    (0x006278E0, 0xB2, "EasyData"),
    (0x0064264C, 0xB3, "Inequalz"),
    (0x0061A718, 0xB4, "PolyRoot"),
    (0x00621040, 0xB5, "SysSolve"),
    (0x00647E6C, 0xB6, "Python"),
    (0x0063F808, 0xB7, "Transfrm"),
    (0x00674390, 0xB8, "SmartPad"),
)
# Each checked routine compares the launcher index to 8 before table access.
BOUNDED_LOOKUPS = (0x0039F546, 0x003A2EE2, 0x0044B670)
TABLE_LITERALS = (0x0038289C, 0x0039F570, 0x003A2F18, 0x0044B68C)
# `cmp.w sb, #9; beq done` bounds the Apps enumerator to indices 0-8.
APP_ENUMERATOR_BOUND_VMA = 0x003827A0
APP_ENUMERATOR_BOUND_BYTES = bytes.fromhex("b9 f1 09 0f 6a d0")


def word(data: bytes, address: int) -> int:
    offset = address - PACKAGE_TO_VMA
    if not 0 <= offset <= len(data) - 4:
        raise ValueError(f"VMA outside package: {address:#x}")
    return struct.unpack_from("<I", data, offset)[0]


def audit(bundle: Path) -> dict:
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
    if digest != BUNDLE_SHA256:
        raise ValueError(f"wrong firmware SHA-256: {digest}")
    with zipfile.ZipFile(bundle) as archive:
        package = archive.read("TI84Evo_Package.84pk2")
    if word(package, OS_VMA_START) != 0x96F3B83D:
        raise ValueError("OS MCUboot header missing")

    records = []
    for index, (expected_ptr, expected_id, expected_name) in enumerate(APP_RECORDS, 1):
        ptr = word(package, APP_RECORD_LIST_VMA + 4 * (index - 1))
        if ptr != expected_ptr:
            raise ValueError(f"record {index} changed: {ptr:#x}")
        app_id = word(package, ptr)
        name_ptr = word(package, ptr + 4)
        name_start = name_ptr - PACKAGE_TO_VMA
        name_end = package.find(b"\0", name_start, name_start + 32)
        if name_end < 0:
            raise ValueError(f"record {index} has no terminated name")
        name = package[name_start:name_end].decode("ascii")
        if (app_id, name) != (expected_id, expected_name):
            raise ValueError(f"record {index} identity changed: {app_id:#x} {name!r}")
        image_start = ptr - 0x40
        image_header = image_start - PACKAGE_TO_VMA
        if word(package, image_start) != 0x96F3B83D:
            raise ValueError(f"record {index} has no MCUboot image header")
        header_size, protected_size, body_size = struct.unpack_from(
            "<HHI", package, image_header + 8)
        if header_size != 0x40 or not 0 < body_size < len(package):
            raise ValueError(f"record {index} image size changed")
        digest_start = image_header + header_size + body_size + protected_size
        if (digest_start + 464 > len(package) or
                struct.unpack_from("<HHHH", package, digest_start) !=
                (0x6907, 0x1D0, 0x10, 32) or
                struct.unpack_from("<HH", package, digest_start + 76) !=
                (0x23, 384) or
                hashlib.sha256(package[image_header:digest_start]).digest() !=
                package[digest_start + 8:digest_start + 40]):
            raise ValueError(f"record {index} image digest or TLV changed")
        records.append({"index": index, "id": f"0x{app_id:02x}",
                        "name": name, "record": f"0x{ptr:08x}",
                        "image_start": f"0x{image_start:08x}",
                        "body_bytes": body_size,
                        "signature_tlv_present": True,
                        "bytes_through_sha256_tlv":
                        header_size + body_size + protected_size + 40})

    for address in BOUNDED_LOOKUPS:
        # Thumb `cmp r0, #8` = 08 28. These are the entry, exit, and validity
        # paths identified by the existing launcher trace, not a whole-code scan.
        if package[address - PACKAGE_TO_VMA:address - PACKAGE_TO_VMA + 2] != b"\x08\x28":
            raise ValueError(f"launcher bound changed at {address:#x}")
    for address in TABLE_LITERALS:
        if word(package, address) != 0x200A75C0:
            raise ValueError(f"launcher table literal changed at {address:#x}")
    if (package[APP_ENUMERATOR_BOUND_VMA - PACKAGE_TO_VMA:
                APP_ENUMERATOR_BOUND_VMA - PACKAGE_TO_VMA + len(APP_ENUMERATOR_BOUND_BYTES)]
            != APP_ENUMERATOR_BOUND_BYTES):
        raise ValueError("Apps enumerator nine-index bound changed")
    message = b"This application is not properly signed to run on this calculator."
    if package[UNSIGNED_APP_MESSAGE_VMA - PACKAGE_TO_VMA:
               UNSIGNED_APP_MESSAGE_VMA - PACKAGE_TO_VMA + len(message)] != message:
        raise ValueError("unsigned-application firmware message changed")
    if word(package, UNSIGNED_APP_TABLE_SLOT_VMA) != UNSIGNED_APP_ENTRY_VMA:
        raise ValueError("unsigned-application message table entry changed")
    if package[UNSIGNED_APP_ENTRY_VMA - PACKAGE_TO_VMA:
               UNSIGNED_APP_MESSAGE_VMA - PACKAGE_TO_VMA] != b"VALIDATION\x0b":
        raise ValueError("unsigned-application message title changed")

    return {
        "bundle_sha256": digest,
        "os_version": "7.1.0.4421",
        "firmware_record_list": f"0x{APP_RECORD_LIST_VMA:08x}",
        "ram_launcher_table": "0x200a75c0",
        "unsigned_app_message_vma": f"0x{UNSIGNED_APP_MESSAGE_VMA:08x}",
        "unsigned_app_table_slot_vma": f"0x{UNSIGNED_APP_TABLE_SLOT_VMA:08x}",
        "bounded_lookup_addresses": [f"0x{a:08x}" for a in BOUNDED_LOOKUPS],
        "apps_enumerator_nine_index_bound": f"0x{APP_ENUMERATOR_BOUND_VMA:08x}",
        "launcher_table_literal_addresses": [f"0x{a:08x}" for a in TABLE_LITERALS],
        "records": records,
        "scope": "static firmware audit; does not prove a flash installation route",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info" / "os-archives" /
                        "TI84Evo_Bundle_7.1.0.4421.84b2")
    args = parser.parse_args()
    print(json.dumps(audit(args.bundle), indent=2))


if __name__ == "__main__":
    main()
