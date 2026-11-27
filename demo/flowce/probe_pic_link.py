"""Link the compiled r9 PIC FlowCE objects for an ELF relocation inventory.

The existing service and startup objects remain diagnostic and may contain
fixed RAM references. This is a link audit, not a runnable application.
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import pathlib
import re
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
BUILD = ROOT / ".build/flowce/pic-objects"
PHASE3 = ROOT / ".build/flowce/phase3"
MAIN_LINK = ROOT / ".build/flowce/main-link"
STARTUP = ROOT / ".build/flowce/main-startup"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rodata-ram", action="store_true",
                        help="place all read-only data in the RAM initialization image")
    parser.add_argument("--nano-libc", action="store_true",
                        help="compare the toolchain's Newlib nano variant")
    parser.add_argument("--pic-newlib", action="store_true",
                        help="link against locally rebuilt r9-relative Newlib archives")
    args = parser.parse_args()
    if args.nano_libc and args.pic_newlib:
        parser.error("choose one C runtime variant")
    suffix = (("-rodata-ram" if args.rodata_ram else "") +
              ("-nano" if args.nano_libc else "") +
              ("-pic-newlib" if args.pic_newlib else ""))
    for name, count in (("giac", 40), ("ustl", 11), ("tommath", 119),
                        ("ui", 22)):
        actual = len(list((BUILD / name).glob("*.o")))
        if actual != count:
            raise RuntimeError(f"expected {count} PIC {name} objects, found {actual}")
    if len(list((BUILD / "support").glob("*.o"))) != 11:
        raise RuntimeError("compile all 11 PIC platform shims before the link audit")
    objects = sorted((BUILD / "ui").glob("*.o"))
    support = BUILD / "support"
    objects += sorted((support / path.name) if (support / path.name).is_file() else path
                      for path in MAIN_LINK.glob("*.o")
                      if path.name != "phase3_main_input.o")
    for group in ("giac", "ustl", "tommath"):
        objects += sorted((BUILD / group).glob("*.o"))
    objects += [(support / f"{name}.o") if (support / f"{name}.o").is_file()
                else (STARTUP / f"{name}.o") for name in
                ("entry", "phase3_disabled_features", "phase3_main_direct_input",
                 "phase3_main_guest_runtime", "phase3_main_diagnostic_stubs",
                 "phase3_main_archive")]
    if any(not obj.is_file() for obj in objects):
        raise RuntimeError("run the main-startup diagnostic and PIC compilation first")
    linker = BUILD / f"main_pic{suffix}.ld"
    source = (DEMO / "phase3_guest.ld").read_text(encoding="ascii")
    old = "ORIGIN = 0x200ab000, LENGTH = 0x6000"
    if source.count(old) != 1:
        raise RuntimeError("base linker RAM range changed")
    source = source.replace(old, "ORIGIN = 0x20100000, LENGTH = 0x60000")
    if args.rodata_ram:
        source = source.replace("*(.text*) *(.rodata*)", "*(.text*)")
        source = source.replace("*(.data*) *(.got*)", "*(.data*) *(.rodata*) *(.got*)")
    linker.write_text(source, encoding="ascii")
    elf = BUILD / f"flowevo-main1-pic{suffix}.elf"
    newlib_dir = ROOT / ".build/flowce/newlib-pic-build/arm-none-eabi/newlib"
    if args.pic_newlib:
        libraries = [str(newlib_dir / "libc.a"), str(newlib_dir / "libm.a"),
                     "-lgcc", "-lnosys"]
        if any(not (newlib_dir / name).is_file() for name in ("libc.a", "libm.a")):
            raise RuntimeError("build PIC Newlib libc.a and libm.a first")
    else:
        libraries = ["-lc", "-lm", "-lgcc", "-lnosys"]
    command = ["arm-none-eabi-g++", "-mcpu=cortex-m33", "-mthumb", "-nostartfiles",
               "-specs=nosys.specs", *(("-specs=nano.specs",) if args.nano_libc else ()),
               *(("-nodefaultlibs",) if args.pic_newlib else ()),
               f"-Wl,-T,{linker}",
               "-Wl,--defsym=__image_base=0x00e00000", "-Wl,--gc-sections",
               "-Wl,-pie", "-Wl,-e,evo_entry",
               f"-Wl,-Map,{BUILD / f'pic-link{suffix}.map'}", "-o", str(elf),
               *map(str, objects), "-Wl,--start-group", *libraries,
               "-Wl,--end-group"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    (BUILD / f"pic-link{suffix}.log").write_text(result.stdout + result.stderr,
                                                 encoding="utf-8")
    report = {"source_objects": len(objects), "all_flowce_objects_pic": True,
              "all_support_objects_pic": False,
              "pic_support_object_count": sum(path.parent == support for path in objects),
              "linked": result.returncode == 0,
              "link_error_tail": result.stderr[-2500:] if result.returncode else "",
              "guest_executed": False, "hardware_ready": False,
              "rodata_ram_trial": args.rodata_ram,
              "nano_libc_trial": args.nano_libc,
              "pic_newlib_trial": args.pic_newlib}
    if args.pic_newlib:
        report["pic_libc_sha256"] = hashlib.sha256(
            (newlib_dir / "libc.a").read_bytes()).hexdigest()
        report["pic_libm_sha256"] = hashlib.sha256(
            (newlib_dir / "libm.a").read_bytes()).hexdigest()
        report["newlib_source_tar_sha256"] = hashlib.sha256(
            (ROOT / ".build/flowce/toolchain-dist/newlib-4.4.0.20231231.tar.gz")
            .read_bytes()).hexdigest()
    if result.returncode == 0:
        report["elf_sha256"] = hashlib.sha256(elf.read_bytes()).hexdigest()
        rel = subprocess.run(["arm-none-eabi-readelf", "-r", str(elf)], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
        (BUILD / f"pic-relocations{suffix}.txt").write_text(rel, encoding="utf-8")
        types: dict[str, int] = {}
        records = re.findall(r"^\s*([0-9a-fA-F]+)\s+[0-9a-fA-F]+\s+"
                             r"(R_ARM_\w+)", rel, re.M)
        for _, kind in records:
            types[kind] = types.get(kind, 0) + 1
        report["dynamic_relocation_types"] = types
        sections = subprocess.run(["arm-none-eabi-readelf", "-SW", str(elf)],
                                  cwd=ROOT, capture_output=True, text=True,
                                  check=True).stdout
        layouts = {}
        for name in (".text", ".data", ".dynamic", ".bss"):
            match = re.search(rf"^\s*\[\s*\d+\]\s+{re.escape(name)}\s+\S+\s+"
                              rf"([0-9a-fA-F]+)\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s+",
                              sections, re.M)
            if not match:
                raise RuntimeError(f"missing {name} ELF section")
            layouts[name] = (int(match[1], 16), int(match[2], 16))
        images = {}
        for name in (".text", ".data", ".dynamic"):
            path = BUILD / f"pic{suffix}-{name[1:]}.bin"
            subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", "-j", name,
                            str(elf), str(path)], cwd=ROOT, capture_output=True,
                           text=True, check=True)
            images[name] = path.read_bytes()
        categories: dict[str, int] = {}
        flash_to_ram_examples = []
        other_pointer_examples = []
        symbols = subprocess.run(["arm-none-eabi-nm", "-n", str(elf)], cwd=ROOT,
                                 capture_output=True, text=True, check=True).stdout
        executable_symbols = [(int(address, 16), name) for address, name in
                              re.findall(r"^([0-9a-fA-F]+) [Tt] (\S+)$", symbols, re.M)]
        symbol_addresses = [address for address, _ in executable_symbols]
        flash_to_ram_owners: dict[str, int] = {}
        for address_hex, kind in records:
            address = int(address_hex, 16)
            target = next((name for name, (start, size) in layouts.items()
                           if start <= address and address + 4 <= start + size), "other")
            key = f"{kind}:{target}"
            if kind == "R_ARM_RELATIVE" and target in images:
                start, _ = layouts[target]
                addend = int.from_bytes(images[target][address - start:address - start + 4],
                                        "little")
                addend_section = next((name for name, (base, size) in layouts.items()
                                       if base <= addend < base + size), "other")
                key += f":points_to_{addend_section}"
                if addend_section == "other" and len(other_pointer_examples) < 12:
                    other_pointer_examples.append({"site": f"0x{address:08x}",
                                                   "pointer": f"0x{addend:08x}",
                                                   "source_section": target})
                if target == ".text" and addend_section in (".data", ".bss", ".dynamic"):
                    index = bisect.bisect_right(symbol_addresses, address) - 1
                    owner = executable_symbols[index][1] if index >= 0 else "<none>"
                    flash_to_ram_owners[owner] = flash_to_ram_owners.get(owner, 0) + 1
                    if len(flash_to_ram_examples) < 12:
                        flash_to_ram_examples.append({"site": f"0x{address:08x}",
                                                      "pointer": f"0x{addend:08x}",
                                                      "target": addend_section,
                                                      "nearest_symbol": owner})
            categories[key] = categories.get(key, 0) + 1
        report["relocation_categories"] = categories
        report["flash_to_ram_examples"] = flash_to_ram_examples
        report["other_pointer_examples"] = other_pointer_examples
        report["flash_to_ram_owners_top"] = dict(sorted(
            flash_to_ram_owners.items(), key=lambda item: item[1], reverse=True)[:20])
        report["section_layouts"] = {name: {"base": f"0x{base:08x}", "bytes": size}
                                     for name, (base, size) in layouts.items()}
        report["size"] = subprocess.run(["arm-none-eabi-size", str(elf)], cwd=ROOT,
                                        capture_output=True, text=True, check=True).stdout.strip()
        if args.pic_newlib:
            flash_to_ram = sum(count for key, count in categories.items()
                               if key.startswith("R_ARM_RELATIVE:.text:points_to_.data")
                               or key.startswith("R_ARM_RELATIVE:.text:points_to_.bss")
                               or key.startswith("R_ARM_RELATIVE:.text:points_to_.dynamic"))
            report["flash_to_movable_ram_relocations"] = flash_to_ram
            report["only_relative_relocations"] = set(types) == {"R_ARM_RELATIVE"}
            link_map = (BUILD / f"pic-link{suffix}.map").read_text(encoding="utf-8")
            report["stock_newlib_members_in_map"] = len(re.findall(
                r"(?m)^.*Program Files.*libc\.a\(", link_map))
            if flash_to_ram or not report["only_relative_relocations"] or \
                    report["stock_newlib_members_in_map"]:
                raise RuntimeError("PIC Newlib did not eliminate the flash RAM relocations")
    (BUILD / f"link-report{suffix}.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if result.returncode:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
