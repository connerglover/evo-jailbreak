"""Build the first two-part Evo XIP image and its native guest loader."""

from __future__ import annotations

import pathlib
import sys
if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import argparse
import hashlib
import json
import re
import struct
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
DEFAULT_MPY = ROOT / ".build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe"


def run(*argv: object) -> str:
    result = subprocess.run([str(a) for a in argv], cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{' '.join(map(str, argv))}\n{result.stdout}\n{result.stderr}")
    return result.stdout


def fnv(data: bytes) -> int:
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


def symbols(elf: pathlib.Path) -> dict[str, int]:
    return {name: int(address, 16) for address, _kind, name in re.findall(
        r"^([0-9a-f]+)\s+([A-Za-z])\s+(\S+)$", run("arm-none-eabi-nm", "-n", elf), re.M)}


def build_obj(source: pathlib.Path, obj: pathlib.Path, cxx: bool = False,
              pic: bool = False, no_jump_tables: bool = False,
              owned_arena_probe: bool = False,
              angle_mode_probe: bool = False,
              callback_lifetime_probe: bool = False,
              callback_lifetime_bytes: int = 32768) -> None:
    flags = ["-mcpu=cortex-m33", "-mthumb", "-Os", "-ffreestanding", "-fno-builtin",
             "-fno-stack-protector", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
             "-ffunction-sections", "-fdata-sections", "-I", str(DEMO)]
    if cxx:
        flags += ["-std=c++14", "-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics"]
    if pic:
        flags += ["-fpic"]
    if no_jump_tables:
        flags += ["-fno-jump-tables", "-fno-tree-switch-conversion"]
    if owned_arena_probe:
        flags += ["-DEVO_OWNED_ARENA_PROBE"]
    if angle_mode_probe:
        flags += ["-DEVO_ANGLE_MODE_PROBE"]
    if callback_lifetime_probe:
        flags += ["-DEVO_CALLBACK_LIFETIME_PROBE"]
        if source.name == "phase2_callback_lifetime.cc":
            flags += [f"-DEVO_CALLBACK_LIFETIME_BYTES={callback_lifetime_bytes}u"]
    run("arm-none-eabi-g++" if cxx else "arm-none-eabi-gcc", *flags, "-c", source, "-o", obj)


def section(elf: pathlib.Path, name: str, out: pathlib.Path) -> bytes:
    run("arm-none-eabi-objcopy", "-j", name, "-O", "binary", elf, out)
    return out.read_bytes()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / ".build/flowce/phase2")
    parser.add_argument("--mpy-cross", type=pathlib.Path, default=DEFAULT_MPY)
    parser.add_argument("--sample-source", type=pathlib.Path,
                        default=DEMO / "phase2_sample.cc")
    parser.add_argument("--entry-source", type=pathlib.Path,
                        default=DEMO / "phase2_entry.S")
    parser.add_argument("--extra-source", type=pathlib.Path, action="append", default=[])
    parser.add_argument("--pic", action="store_true",
                        help="use PC-relative references in extra service sources")
    parser.add_argument("--no-sample-jump-tables", action="store_true",
                        help="avoid absolute jump/data tables in an XIP sample")
    parser.add_argument("--owned-arena-probe", action="store_true",
                        help="report SmartPad allocator probe result on loader cleanup")
    parser.add_argument("--angle-mode-probe", action="store_true",
                        help="report SmartPad angle probe result on loader cleanup")
    parser.add_argument("--callback-lifetime-probe", action="store_true",
                        help="report success only after the second callback released its allocation")
    parser.add_argument("--callback-lifetime-bytes", type=int, default=32768,
                        help="OS allocation held across callbacks; default 32768")
    args = parser.parse_args()
    if sum((args.owned_arena_probe, args.angle_mode_probe,
            args.callback_lifetime_probe)) > 1:
        parser.error("choose one probe result mode")
    if (args.callback_lifetime_bytes != 32768 and not args.callback_lifetime_probe) or not (
            4096 <= args.callback_lifetime_bytes <= 500000):
        parser.error("callback lifetime bytes require probe mode and 4096..500000 range")
    if (args.callback_lifetime_probe and args.sample_source.resolve() !=
            (DEMO / "phase2_callback_lifetime.cc").resolve()):
        parser.error("callback lifetime probe requires phase2_callback_lifetime.cc")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    sample_o = out / "sample.o"
    entry_o = out / "sample_entry.o"
    build_obj(args.sample_source.resolve(), sample_o, cxx=True,
              no_jump_tables=args.no_sample_jump_tables,
              callback_lifetime_probe=args.callback_lifetime_probe,
              callback_lifetime_bytes=args.callback_lifetime_bytes)
    build_obj(args.entry_source.resolve(), entry_o)
    extras = []
    for index, source in enumerate(args.extra_source):
        obj = out / f"extra-{index}.o"
        build_obj(source.resolve(), obj, cxx=source.suffix.lower() in (".cc", ".cpp"),
                  pic=args.pic)
        extras.append(obj)
    elf = out / "sample.elf"
    run("arm-none-eabi-g++", "-nostdlib", f"-Wl,-T,{DEMO / 'phase2_sample.ld'}",
        entry_o, sample_o, *extras, "-o", elf)
    sym = symbols(elf)
    code = section(elf, ".text", out / "sample.text")
    data = section(elf, ".data", out / "sample.data")
    bss = sym["__bss_end"] - sym["__bss_start"]
    if (sym["evo_entry"] != 0 or len(code) % 4 or
        sym["__data_start"] != 0x200ab000 or
        sym["__bss_start"] != 0x200ab000 + len(data) or
        len(data) + bss > 3000):
        raise RuntimeError("unexpected sample layout")
    ctor = next(value for name, value in sym.items() if name.startswith("_GLOBAL__sub_I_"))
    reloc_data = sym["relocated_action"] - 0x200ab000
    reloc_code = sym["phase2_action"]
    header = struct.pack("<12I", 0x324f5645, 1, len(code), fnv(code),
                         len(data), bss, ctor, reloc_data, reloc_code,
                         fnv(data), int.from_bytes(code[:4], "little"), 4421)
    header += struct.pack("<I", 64 + len(data)) + bytes(12)
    assert len(header) == 64
    part = header + data
    staggered_part = part + b"\0" + part + b"\0\0" + part + b"\0\0\0" + part
    (out / "EV2DATA.py").write_text(f"PART={staggered_part!r}\n", encoding="ascii")
    # The MPY archive's byte-string start can have any alignment. Four
    # staggered code copies make exactly one entry 4-byte aligned in flash.
    staggered = code + b"\0" + code + b"\0\0" + code + b"\0\0\0" + code
    (out / "EV2CODE.py").write_text(f"CODE={staggered!r}\n", encoding="ascii")
    for name in ("EV2DATA", "EV2CODE"):
        run(sys.executable, ROOT / "tools/pack_module.py", out / f"{name}.py",
            "--name", name, "--mpy-cross", args.mpy_cross.resolve(),
            "--output", out / f"{name}.8mp2")

    loader_o = out / "loader.o"
    loader_entry_o = out / "loader_entry.o"
    build_obj(DEMO / "phase2_loader.c", loader_o,
              owned_arena_probe=args.owned_arena_probe,
              angle_mode_probe=args.angle_mode_probe,
              callback_lifetime_probe=args.callback_lifetime_probe)
    build_obj(DEMO / "phase2_loader_entry.S", loader_entry_o)
    loader_elf = out / "loader.elf"
    run("arm-none-eabi-gcc", "-nostdlib", f"-Wl,-T,{DEMO / 'phase2_loader.ld'}",
        loader_entry_o, loader_o, "-o", loader_elf)
    loader = section(loader_elf, ".text", out / "loader.text")
    if symbols(loader_elf)["evo_entry"] != 0 or len(loader) > 4096:
        raise RuntimeError("loader is not a bounded offset-zero Thumb image")
    template = (ROOT / "loader/template.py").read_text(encoding="ascii")
    (out / "EV2LOAD.py").write_text(template.replace("__PAYLOAD_BYTES__", repr(loader)),
                                     encoding="ascii")
    manifest = {
        "format": "EVO2", "version": 1, "os_build": 4421,
        "owned_arena_probe": args.owned_arena_probe,
        "angle_mode_probe": args.angle_mode_probe,
        "callback_lifetime_probe": args.callback_lifetime_probe,
        "callback_lifetime_bytes": (args.callback_lifetime_bytes
                                    if args.callback_lifetime_probe else None),
        "code_bytes": len(code), "code_sha256": hashlib.sha256(code).hexdigest(),
        "data_bytes": len(data), "bss_bytes": bss,
        "constructor_offset": ctor, "relocation": {"ram_offset": reloc_data,
                                                     "code_offset": reloc_code},
        "loader_bytes": len(loader), "arena_base": "0x200ab000",
        "arena_bytes": 4096, "code_carrier_bytes": len(staggered),
        "files": {name: hashlib.sha256((out / name).read_bytes()).hexdigest()
                  for name in ("EV2DATA.8mp2", "EV2CODE.8mp2", "EV2LOAD.py")},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
