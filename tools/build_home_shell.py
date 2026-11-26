"""Build a native SmartPad app menu and its Python exploit installer."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys

from build import ROOT


def run(*args: str) -> str:
    return subprocess.run(args, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", type=pathlib.Path, default=ROOT / "apps.json")
    parser.add_argument("--output", type=pathlib.Path, default=ROOT / ".build" / "HOMESH.py")
    args = parser.parse_args()
    if not args.output.stem.isascii() or not 1 <= len(args.output.stem) <= 8:
        parser.error("output stem must be 1..8 ASCII characters")
    scratch = ROOT / ".build"
    scratch.mkdir(exist_ok=True)
    manifest = args.manifest.resolve()
    entries = json.loads(manifest.read_text(encoding="utf-8")).get("apps")
    if not isinstance(entries, list) or not 1 <= len(entries) <= 9:
        parser.error("manifest must contain 1..9 apps")
    names = []
    sources = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            parser.error(f"app {index + 1} must be an object")
        name, source = entry.get("name"), entry.get("source")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9 ]{1,20}", name):
            parser.error(f"app {index + 1} needs a name of 1..20 ASCII letters, digits or spaces")
        if not isinstance(source, str):
            parser.error(f"app {index + 1} needs a source path")
        path = (manifest.parent / source).resolve()
        if not path.is_file() or path.suffix not in (".c", ".S"):
            parser.error(f"app {index + 1} needs an existing .c or .S file: {path}")
        names.append(name.upper())
        sources.append(path)
    header = scratch / "home_shell_manifest.h"
    header.write_text(
        "#define APP_COUNT " + str(len(entries)) + "u\n"
        + "typedef uint32_t (*app_entry)(void *, uint32_t, uint32_t);\n"
        + "\n".join(f"extern uint32_t evo_app_{i}(void *, uint32_t, uint32_t);" for i in range(len(entries))) + "\n"
        + "static const char *const app_names[APP_COUNT] = {"
        + ", ".join(json.dumps(name) for name in names) + "};\n"
        + "static const app_entry app_entries[APP_COUNT] = {"
        + ", ".join(f"evo_app_{i}" for i in range(len(entries))) + "};\n",
        encoding="ascii",
    )
    common = [
        "arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
        "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
        "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
        "-ffunction-sections", "-fdata-sections", "-c",
    ]
    run(*common, "-I", str(scratch), str(ROOT / "payload" / "home_shell.c"), "-o", str(scratch / "home_shell.o"))
    objects = [str(scratch / "home_shell.o")]
    for index, source in enumerate(sources):
        obj = scratch / f"home_app_{index}.o"
        run(*common, "-I", str(ROOT / "sdk"), f"-Devo_entry=evo_app_{index}", str(source), "-o", str(obj))
        objects.append(str(obj))
    elf = scratch / "home_shell.elf"
    run(
        "arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-nostdlib",
        "-Wl,--gc-sections", "-T", str(ROOT / "tools" / "home_shell.ld"),
        *objects,
        "-o", str(elf),
    )
    symbols = run("arm-none-eabi-nm", "-n", str(elf))
    if not re.search(r"^200ab000\s+T\s+shell_event$", symbols, re.MULTILINE):
        raise RuntimeError("shell_event is not at the fixed arena start")
    sections = run("arm-none-eabi-readelf", "-SW", str(elf))
    alloc = [
        line for line in sections.splitlines()
        if re.match(r"\s*\[\s*\d+\]", line) and re.search(r"\bA[XW]?\b", line)
    ]
    if len(alloc) != 1 or ".text" not in alloc[0]:
        raise RuntimeError(f"unexpected loadable shell sections: {alloc}")
    for index in range(len(entries)):
        if not re.search(rf"^[0-9a-f]+\s+T\s+evo_app_{index}$", symbols, re.MULTILINE):
            raise RuntimeError(f"app {index + 1} does not export evo_entry")
    binary = scratch / "home_shell.bin"
    run("arm-none-eabi-objcopy", "-O", "binary", "-j", ".text", str(elf), str(binary))
    stage = binary.read_bytes()
    if not 0 < len(stage) <= 4092:
        raise RuntimeError(f"native shell must leave one guard word in the 4 KiB candidate arena: {len(stage)}")
    stage += bytes((-len(stage)) % 4)
    binary.write_bytes(stage)
    template = (ROOT / "payload" / "home_shell_installer.S.in").read_text(encoding="utf-8")
    installer = scratch / "home_shell_installer.S"
    installer.write_text(template.replace("__STAGE_WORDS__", str(len(stage) // 4)), encoding="utf-8")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = run(sys.executable, str(ROOT / "tools" / "build.py"), str(installer), "--output", str(args.output))
    print(f"stage: {len(stage)} bytes, SHA-256 {hashlib.sha256(stage).hexdigest()}")
    for index, name in enumerate(names, 1):
        print(f"{index}. {name}: {sources[index - 1]}")
    print(f"installer: {report.splitlines()[0]}")
    delivered = args.output.read_bytes()
    print(f"transfer file: {len(delivered)} bytes, SHA-256 {hashlib.sha256(delivered).hexdigest()}")


if __name__ == "__main__":
    main()
