"""Inventory absolute XIP references in a PIC FlowEVO guest image.

Read-only ELF analysis. An Archive image cannot patch its own flash words, so
flash-site relocations are a remaining barrier to arbitrary code placement.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import struct
import subprocess

from audit_pic_image import sections, symbols


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=pathlib.Path)
    args = parser.parse_args()
    elf = args.elf.resolve()
    binary = elf.with_suffix(".bin").read_bytes()
    sym, sec = symbols(elf), sections(elf)
    base = sym["evo_entry"]
    data = sym["__data_start"]
    load = sym["__data_load_start"]
    bss = sym["__bss_end"]
    initialized_end = sym["__bss_start"]
    rel_base, rel_size = sec[".rel.dyn"]
    text_end = sec[".text"][0] + sec[".text"][1]
    if base != sec[".text"][0] or rel_size % 8 or load < rel_base + rel_size:
        raise RuntimeError("unexpected packed image layout")
    listing = subprocess.run(["arm-none-eabi-nm", "-n", str(elf)], check=True,
                             capture_output=True, text=True).stdout
    names = []
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0].isalnum():
            try:
                address = int(parts[0], 16)
            except ValueError:
                continue
            if base <= address < load:
                names.append((address, parts[2]))
    names.sort()

    def owner(site: int) -> str:
        previous = ""
        for address, name in names:
            if address > site:
                break
            previous = name
        return previous

    classes = {key: [] for key in
               ("flash_to_flash", "flash_to_ram", "ram_to_flash", "ram_to_ram")}
    for at in range(rel_base - base, rel_base - base + rel_size, 8):
        site, kind = struct.unpack_from("<II", binary, at)
        if kind != 23:
            raise RuntimeError(f"unsupported relocation {kind:#x}")
        if base <= site < load:
            site_kind, offset = "flash", site - base
        elif data <= site < initialized_end:
            site_kind, offset = "ram", load - base + site - data
        else:
            raise RuntimeError(f"relocation site out of range: {site:#x}")
        addend = struct.unpack_from("<I", binary, offset)[0]
        target = ("flash" if base <= addend <= load + initialized_end - data else
                  "ram" if data <= addend <= bss else None)
        if target is None:
            raise RuntimeError(f"relocation addend out of range: {addend:#x}")
        key = f"{site_kind}_to_{target}"
        record = {"site": f"0x{site:08x}", "addend": f"0x{addend:08x}"}
        if site_kind == "flash":
            record["section"] = ".text" if site < text_end else "other_flash"
            record["owner"] = owner(site)
        classes[key].append(record)
    report = {"diagnostic_only": True, "elf": str(elf),
              "linked_flash_base": f"0x{base:08x}",
              "records": (rel_size // 8),
              "counts": {key: len(value) for key, value in classes.items()},
              "flash_to_flash": classes["flash_to_flash"],
              "flash_to_ram": classes["flash_to_ram"]}
    path = elf.with_name("xip-relocation-audit.json")
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items()
                      if key not in ("flash_to_flash", "flash_to_ram")}, indent=2))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
