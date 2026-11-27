"""Exercise an r9-relative GOT with relocated RAM in the Evo emulator.

This GDB-injected CPU probe checks the compiler/ELF relocation mechanism only.
It does not install a guest-facing loader or allocate RAM from the OS.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
BUILD = ROOT / ".build/flowce/pic-relocation"
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
CLI = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
LINKED_TEXT = 0x00E00000
EXEC_TEXT = 0x200AB000
LINKED_DATA = 0x200AB000
EXEC_DATA = 0x20130000
RETURN_PC = 0x00160B8C


def checked(command: list[str], timeout: int = 60) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                            timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"{command[0]} failed: {result.stdout[-400:]}{result.stderr[-900:]}")
    return result.stdout


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def section_size(elf: pathlib.Path, section: str) -> int:
    listing = checked(["arm-none-eabi-readelf", "-SW", str(elf)])
    match = re.search(rf"^\s*\[\s*\d+\]\s+{re.escape(section)}\s+\S+\s+"
                      rf"[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s+",
                      listing, re.M)
    if not match:
        raise RuntimeError(f"ELF has no {section} section")
    return int(match[1], 16)


def symbol_address(elf: pathlib.Path, symbol: str) -> int:
    listing = checked(["arm-none-eabi-readelf", "-sW", str(elf)])
    match = re.search(rf"^\s*\d+:\s+([0-9a-fA-F]+)\s+\d+\s+"
                      rf"(?:FUNC|OBJECT)\s+\S+\s+\S+\s+\d+\s+{re.escape(symbol)}$",
                      listing, re.M)
    if not match:
        raise RuntimeError(f"ELF has no {symbol} symbol")
    return int(match[1], 16)


def build() -> tuple[pathlib.Path, pathlib.Path, pathlib.Path, list[int], int]:
    BUILD.mkdir(parents=True, exist_ok=True)
    obj, elf = BUILD / "sample.o", BUILD / "sample.elf"
    code, data = BUILD / "sample.text.bin", BUILD / "sample.data.bin"
    checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
             "-fPIC", "-msingle-pic-base", "-mpic-register=r9", "-c",
             str(DEMO / "pic_ram_relocation_demo.c"), "-o", str(obj)])
    checked(["arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-nostdlib",
             f"-Wl,-T,{DEMO / 'phase3_guest.ld'}",
             f"-Wl,--defsym=__image_base=0x{LINKED_TEXT:08x}",
             "-Wl,-e,evo_pic_sum", "-Wl,-pie", "-o", str(elf), str(obj)])
    for section, output in ((".text", code), (".data", data)):
        checked(["arm-none-eabi-objcopy", "-O", "binary", "-j", section,
                 str(elf), str(output)])
        if output.stat().st_size != section_size(elf, section):
            raise RuntimeError(f"extracted {section} size differs from ELF")
    listing = checked(["arm-none-eabi-readelf", "-r", str(elf)])
    entries = re.findall(r"^([0-9a-fA-F]{8})\s+[0-9a-fA-F]{8}\s+"
                         r"(R_ARM_\w+)", listing, re.M)
    if len(entries) != 2 or any(kind != "R_ARM_RELATIVE" for _, kind in entries):
        raise RuntimeError(f"unexpected dynamic relocations: {entries}")
    offsets = [int(address, 16) - LINKED_DATA for address, _ in entries]
    if any(offset < 0 or offset + 4 > data.stat().st_size for offset in offsets):
        raise RuntimeError(f"relocation outside initialized data: {offsets}")
    entry = symbol_address(elf, "evo_pic_sum") & ~1
    if entry != LINKED_TEXT:
        raise RuntimeError(f"unexpected entry offset: {entry:#x}")
    return elf, code, data, offsets, symbol_address(elf, "evo_pic_other")


def run_guest(run: pathlib.Path, code: pathlib.Path, data: pathlib.Path,
              offsets: list[int], other: int) -> dict:
    if not BUNDLE.is_file() or not CLI.is_file():
        raise RuntimeError("missing pinned bundle or built sibling evo-cli")
    source_flash = run / "main-direct-before-first.flash"
    source_state = run / "home.state"
    if not source_flash.is_file() or not source_state.is_file():
        raise RuntimeError("run the main-direct guest probe first for matching Home flash/state")
    flash = BUILD / "pic-relocation.flash"
    shutil.copyfile(source_flash, flash)
    process = subprocess.Popen(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
         "--load-state", str(source_state), "--gdb", "0"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        port = re.search(r"127\.0\.0\.1:(\d+)", line)
        if not port:
            raise RuntimeError(f"emulator GDB launch failed: {line.strip()}")
        commands = [f"target remote 127.0.0.1:{port[1]}",
                    "info registers pc sp",
                    f"restore {code.as_posix()} binary 0x{EXEC_TEXT:08x}",
                    f"restore {data.as_posix()} binary 0x{EXEC_DATA:08x}"]
        data_bytes = data.read_bytes()
        patched = []
        for offset in offsets:
            old = int.from_bytes(data_bytes[offset:offset + 4], "little")
            if not LINKED_DATA <= old < LINKED_DATA + 0x1000:
                raise RuntimeError(f"GOT word outside linked RAM: {old:#x}")
            new = EXEC_DATA + old - LINKED_DATA
            commands.append(f"set {{unsigned int}}0x{EXEC_DATA + offset:08x}=0x{new:08x}")
            patched.append({"offset": offset, "linked": f"0x{old:08x}",
                            "runtime": f"0x{new:08x}"})
        other_at = EXEC_DATA + other - LINKED_DATA
        commands += [f"set {{unsigned int}}0x{other_at:08x}=0",
                     f"set $r9=0x{EXEC_DATA:08x}", "set $r0=5",
                     f"set $lr=0x{RETURN_PC | 1:08x}",
                     f"tbreak *0x{RETURN_PC:08x}",
                     f"set $pc=0x{EXEC_TEXT:08x}", "continue",
                     "info registers pc r0 r9 sp",
                     f"x/1wx 0x{EXEC_DATA:08x}",
                     f"x/1wx 0x{other_at:08x}", "detach"]
        command = ["arm-none-eabi-gdb", "-q", "-batch"]
        for item in commands:
            command += ["-ex", item]
        output = checked(command, timeout=30)
        (BUILD / "guest.gdb.txt").write_text(output, encoding="utf-8")
        if not re.search(rf"Temporary breakpoint 1, 0x{RETURN_PC:08x}", output):
            raise RuntimeError("sample did not return to Home PC")
        if not re.search(r"^r0\s+0xc\s+12$", output, re.M):
            raise RuntimeError("sample returned wrong result")
        if not re.search(rf"^0x{other_at:08x}:\s+0x00000005$", output, re.M):
            raise RuntimeError("relocated writable variable did not update")
        if not re.search(rf"^0x{EXEC_DATA:08x}:\s+0x00000007$", output, re.M):
            raise RuntimeError("relocated initialized variable was not read")
        return {"return_value": 12, "initialized_value": 7, "writable_value": 5,
                "runtime_r9": f"0x{EXEC_DATA:08x}",
                "runtime_bss_word": f"0x{other_at:08x}",
                "relocations": patched}
    finally:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=pathlib.Path,
                        help="main-direct guest run with matching Home state and flash")
    args = parser.parse_args()
    elf, code, data, offsets, other = build()
    observed = run_guest(args.evidence_dir.resolve(), code, data, offsets, other)
    report = {"os_version": "7.1.0.4421", "diagnostic_only": True,
              "delivery": "GDB memory and register injection into guest CPU",
              "guest_facing_delivery": False, "hardware_ready": False,
              "compiler": checked(["arm-none-eabi-gcc", "--version"]).splitlines()[0],
              "linked_text": f"0x{LINKED_TEXT:08x}",
              "runtime_text": f"0x{EXEC_TEXT:08x}",
              "linked_data": f"0x{LINKED_DATA:08x}",
              "runtime_data": f"0x{EXEC_DATA:08x}",
              "text_bytes": code.stat().st_size, "data_bytes": data.stat().st_size,
              "bundle_sha256": digest(BUNDLE), "elf_sha256": digest(elf),
              "observed": observed}
    output = BUILD / "report.json"
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
