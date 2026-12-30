"""Measure a compact adjacent-AppVar GD dispatcher against the live 4 KiB hook.

This is an offline, hypothetical design. It does not transfer an AppVar,
patch flash, or invoke a native stage on a device or guest.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
from build import compile_payload
from build_segmented_app_installer import fnv1a
from validate_inplace_gd00_capacity import (
    SOURCE, SOURCE_SHA, STAGE, STAGE_SHA, digest, native_payload,
)


HOOK_SHA = "d559e2aee81a76f1b9f366069f1f8d65aacf7e9ee5dd962de4ba2a12b336b773"
HOOK_BUILD = ROOT / ".build/gc-home-fix15-status-build/record/hook/payload.bin"
RESUME_IN_HOOK = 0x18c
HOOK_CODE_OFFSET = 112


def erased_runs(data: bytes) -> list[tuple[int, int]]:
    result = []
    start = None
    for at, byte in enumerate(data + b"\0"):
        if byte == 255 and start is None:
            start = at
        elif byte != 255 and start is not None:
            result.append((start, at - start))
            start = None
    return result


def branch_to(scratch: Path, distance: int) -> bytes:
    if distance < 4 or distance % 2:
        raise ValueError("forward Thumb branch distance must be even and at least 4")
    source = scratch / f"branch-{distance}.S"
    source.write_text(
        ".syntax unified\n.thumb\n.section .text,\"ax\",%progbits\n"
        ".global evo_entry\n.thumb_func\nevo_entry:\n"
        "  b.w target\n" + f"  .space {distance - 4},0xff\n"
        "target:\n  bx lr\n", encoding="ascii")
    code, _ = compile_payload(source, scratch / f"branch-{distance}")
    return code[:4]


def main() -> None:
    flash = SOURCE.read_bytes()
    stage_script = STAGE.read_bytes()
    if digest(flash) != SOURCE_SHA or digest(stage_script) != STAGE_SHA:
        raise RuntimeError("pinned source flash or GD00 stage changed")
    hook_entries = [item for item in entries(flash)
                    if item.name == "GCFIXB" and item.status == 255 and item.length == 4096]
    if len(hook_entries) != 1:
        raise RuntimeError("expected one active 4 KiB GCFIXB")
    hook = flash[16 + hook_entries[0].data:16 + hook_entries[0].header]
    if digest(hook) != HOOK_SHA:
        raise RuntimeError("pinned physical-order hook changed")
    built_hook = HOOK_BUILD.read_bytes()
    if hook[HOOK_CODE_OFFSET:HOOK_CODE_OFFSET + len(built_hook)] != built_hook:
        raise RuntimeError("source-built callback does not match installed hook")
    appvars = [item for item in entries(flash)
               if item.type_id == 10 and item.status == 255]
    if len(appvars) != 1 or appvars[0].length != 500 or flash[
            16 + appvars[0].data:16 + appvars[0].data + 8] != struct.pack(
                "<II", 1, 0x0a02):
        raise RuntimeError("verified AppVar record envelope changed")
    if (built_hook[0x250:0x254] != struct.pack("<I", 0x00382715) or
            built_hook[0x254:0x258] != struct.pack("<I", 0x00382537)):
        raise RuntimeError("Home callback resume call graph changed")
    native = native_payload(STAGE)
    if len(native) != 640:
        raise RuntimeError("GD00 native stage length changed")
    output = Path(tempfile.mkdtemp(prefix="compact-gd-dispatch-", dir=ROOT / ".build"))
    source = output / "adjacent.c"
    source.write_text(r'''
#include <stdint.h>
uint32_t evo_entry(uint32_t hook) {
    uint32_t header = hook - ((*(volatile uint32_t *)(hook + 16u) + 3u) & ~3u) - 44u;
    if (*(volatile uint32_t *)header != 0x23455432u ||
            *(volatile uint8_t *)(header + 4u) != 255u ||
            *(volatile uint32_t *)(header + 12u) != 10u ||
            *(volatile uint32_t *)(header + 16u) != 648u ||
            *(volatile uint32_t *)(header + 24u) != 8u ||
            *(volatile uint32_t *)(header + 28u) != 0xe815e804u ||
            *(volatile uint32_t *)(header + 32u) != 0xe803e806u)
        return 0u;
    if (*(volatile uint32_t *)(header - 648u) != 1u ||
            *(volatile uint32_t *)(header - 644u) != 0x0a02u)
        return 0u;
    volatile const uint8_t *input = (volatile const uint8_t *)(header - 640u);
    volatile uint8_t *code = (volatile uint8_t *)0x20170000u;
    uint32_t hash = 0x811c9dc5u;
    for (uint32_t at = 0u; at < 640u; ++at) {
        uint8_t byte = input[at];
        hash = (hash ^ byte) * 0x01000193u;
        code[at] = byte;
    }
    if (hash != EVO_NATIVE_FNV) return 0u;
    __asm volatile ("dsb\n\tisb" ::: "memory");
    return ((uint32_t (*)(void *, uint32_t, uint32_t))0x20170001u)(0, 0u, 0u);
}
''', encoding="ascii")
    candidate, disassembly = compile_payload(
        source, output / "adjacent", (f"EVO_NATIVE_FNV=0x{fnv1a(native):08x}u",))
    (output / "adjacent.disassembly.txt").write_text(disassembly, encoding="utf-8")
    direct = source.read_text(encoding="ascii")
    substitutions = (
        ("    volatile uint8_t *code = (volatile uint8_t *)0x20170000u;\n", ""),
        ("        code[at] = byte;\n", ""),
        ("0x20170001u)(0, 0u, 0u)", "((header - 640u) | 1u))(0, 0u, 0u)"),
    )
    for old, new in substitutions:
        if direct.count(old) != 1:
            raise RuntimeError("direct-from-Archive candidate source changed")
        direct = direct.replace(old, new)
    direct_source = output / "adjacent-direct.c"
    direct_source.write_text(direct, encoding="ascii")
    direct_candidate, direct_disassembly = compile_payload(
        direct_source, output / "adjacent-direct",
        (f"EVO_NATIVE_FNV=0x{fnv1a(native):08x}u",))
    (output / "adjacent-direct.disassembly.txt").write_text(
        direct_disassembly, encoding="utf-8")
    caves = sorted(erased_runs(hook), key=lambda pair: -pair[1])
    resume = HOOK_CODE_OFFSET + RESUME_IN_HOOK
    old_branch_site = hook[resume:resume + 4]
    branch_checks = []
    for cave, size in caves[:3]:
        if cave < resume + 4 or cave % 2:
            continue
        branch = branch_to(output, cave - resume)
        branch_checks.append({"cave_offset": cave, "cave_bytes": size,
                              "branch_bytes": branch.hex(),
                              "flash_bit_compatible": all((old & new) == new
                                                          for old, new in zip(old_branch_site, branch))})
    if (min(len(candidate), len(direct_candidate)) <= caves[0][1] or
            any(row["flash_bit_compatible"]
                                             for row in branch_checks)):
        raise RuntimeError("compact capacity conclusion changed")
    result = {"source_flash_sha256": SOURCE_SHA,
              "hook_data_sha256": HOOK_SHA,
              "GD00_native_bytes": len(native),
              "hypothetical_adjacent_EVGD_AppVar_dispatcher_bytes": len(candidate),
              "hypothetical_dispatcher_sha256": hashlib.sha256(candidate).hexdigest(),
              "hypothetical_direct_from_Archive_dispatcher_bytes": len(direct_candidate),
              "direct_from_Archive_not_guest_tested": True,
              "source_AppVar_envelope_verified": True,
              "existing_resume_OS_walker_call": "0x00382715",
              "existing_resume_OS_branch": "0x00382537",
              "largest_erased_runs": caves[:4],
              "mandatory_resume_site_data_offset": resume,
              "mandatory_resume_old_bytes": old_branch_site.hex(),
              "forward_branch_checks": branch_checks,
              "scope": "offline hypothetical adjacent raw AppVar, no guest or device write",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
