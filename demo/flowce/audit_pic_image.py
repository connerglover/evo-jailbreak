"""Verify the full PIC FlowEVO ELF can be split into XIP and movable RAM parts.

This is a packaging audit only. It does not allocate OS memory or run the
large image through the guest. Pass the ELF produced by --pic-newlib.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_ELF = ROOT / ".build/flowce/pic-objects/flowevo-main1-pic-pic-newlib.elf"


def output(*args: str) -> str:
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, check=True)
    return result.stdout


def symbols(elf: pathlib.Path) -> dict[str, int]:
    return {name: int(address, 16) for address, _kind, name in re.findall(
        r"^([0-9a-fA-F]+)\s+([A-Za-z])\s+(\S+)$",
        output("arm-none-eabi-nm", "-n", str(elf)), re.M)}


def sections(elf: pathlib.Path) -> dict[str, tuple[int, int]]:
    result = {}
    for name, address, size in re.findall(
            r"^\s*\[\s*\d+\]\s+(\.\S+)\s+\S+\s+"
            r"([0-9a-fA-F]+)\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s+",
            output("arm-none-eabi-readelf", "-SW", str(elf)), re.M):
        result[name] = int(address, 16), int(size, 16)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", nargs="?", type=pathlib.Path, default=DEFAULT_ELF)
    args = parser.parse_args()
    elf = args.elf.resolve()
    sym, sec = symbols(elf), sections(elf)
    needed = ("evo_entry", "__data_start", "__data_end", "__data_load_start",
              "__bss_start", "__bss_end", "_GLOBAL_OFFSET_TABLE_")
    if any(name not in sym for name in needed):
        raise RuntimeError("ELF is missing a required startup or RAM symbol")
    flash_base = sym["evo_entry"] & ~1
    data_base, data_end = sym["__data_start"], sym["__data_end"]
    data_load = sym["__data_load_start"]
    bss_start, bss_end = sym["__bss_start"], sym["__bss_end"]
    dynamic_base, dynamic_bytes = sec[".dynamic"]
    if (flash_base != sec[".text"][0] or data_base != sec[".data"][0]
            or data_end != data_base + sec[".data"][1]
            or not data_end <= dynamic_base < bss_start <= bss_end
            or dynamic_base + dynamic_bytes > bss_start
            or not data_base <= sym["_GLOBAL_OFFSET_TABLE_"] < data_end):
        raise RuntimeError("unexpected PIC image layout")
    output_path = elf.with_suffix(".bin")
    subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", str(elf),
                    str(output_path)], cwd=ROOT, capture_output=True,
                   text=True, check=True)
    binary = output_path.read_bytes()
    initialized_bytes = dynamic_base + dynamic_bytes - data_base
    if len(binary) != data_load - flash_base + initialized_bytes:
        raise RuntimeError("binary does not end at initialized RAM image")
    text_end = sec[".text"][0] + sec[".text"][1]
    relocation_base, relocation_bytes = sec[".rel.dyn"]
    if relocation_base < text_end or relocation_base + relocation_bytes > data_load:
        raise RuntimeError("dynamic relocations are not in the XIP image")
    if relocation_bytes % 8:
        raise RuntimeError("malformed ARM REL table length")
    counts = {"flash_to_flash": 0, "flash_to_ram": 0,
              "ram_to_flash": 0, "ram_to_ram": 0}
    trial_flash_base = flash_base  # Flash pointer sites require exact placement.
    trial_ram_base = 0x200F21F0
    trial_ram = bytearray(binary[data_load - flash_base:
                                 data_load - flash_base + initialized_bytes])
    trial_ram.extend(bytes(bss_end - data_base - initialized_bytes))
    for offset in range(relocation_base - flash_base,
                        relocation_base - flash_base + relocation_bytes, 8):
        site = int.from_bytes(binary[offset:offset + 4], "little")
        info = int.from_bytes(binary[offset + 4:offset + 8], "little")
        if info != 23:  # R_ARM_RELATIVE, symbol index zero
            raise RuntimeError(f"unsupported relocation info {info:#x}")
        if flash_base <= site < data_load:
            site_kind, site_offset = "flash", site - flash_base
        elif data_base <= site < data_base + initialized_bytes:
            site_kind = "ram"
            site_offset = data_load - flash_base + site - data_base
        else:
            raise RuntimeError(f"relocation site outside packed sections: {site:#x}")
        addend = int.from_bytes(binary[site_offset:site_offset + 4], "little")
        if flash_base <= addend <= data_load + initialized_bytes:
            addend_kind = "flash"
        elif data_base <= addend <= bss_end:
            addend_kind = "ram"
        else:
            raise RuntimeError(f"relocation addend outside image: {addend:#x}")
        counts[f"{site_kind}_to_{addend_kind}"] += 1
        if site_kind == "ram":
            new_value = (trial_flash_base + addend - flash_base if addend_kind == "flash"
                         else trial_ram_base + addend - data_base)
            trial_ram[site - data_base:site - data_base + 4] = new_value.to_bytes(4, "little")
    if counts["flash_to_ram"]:
        raise RuntimeError("XIP image still needs a runtime flash-to-RAM patch")
    report = {"diagnostic_only": True, "guest_executed": False,
              "hardware_ready": False, "elf_sha256": hashlib.sha256(elf.read_bytes()).hexdigest(),
              "binary_sha256": hashlib.sha256(binary).hexdigest(),
              "linked_flash_base": f"0x{flash_base:08x}",
              "xip_image_bytes": data_load - flash_base,
              "initialized_ram_bytes": initialized_bytes,
              "zero_fill_bytes": bss_end - data_base - initialized_bytes,
              "total_ram_bytes": bss_end - data_base,
              "got_offset": sym["_GLOBAL_OFFSET_TABLE_"] - data_base,
              "relocation_table_offset": relocation_base - flash_base,
              "relocation_count": relocation_bytes // 8,
              "relocation_classes": counts,
              "simulated_flash_base": f"0x{trial_flash_base:08x}",
              "simulated_ram_base": f"0x{trial_ram_base:08x}",
              # This toolchain's R_ARM_GOT_BREL literal values index from the
              # start of the RAM image. The GOT symbol is near its end.
              "simulated_r9": f"0x{trial_ram_base:08x}",
              "simulated_got_table_address":
                  f"0x{trial_ram_base + sym['_GLOBAL_OFFSET_TABLE_'] - data_base:08x}",
              "simulated_ram_sha256": hashlib.sha256(trial_ram).hexdigest(),
              "simulated_ram_relocations_applied": counts["ram_to_flash"] +
                                                   counts["ram_to_ram"],
              "requires_exact_xip_placement": counts["flash_to_flash"] > 0}
    result = elf.with_name("pic-image-audit.json")
    result.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
