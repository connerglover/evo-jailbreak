"""Build an Evo SmartPad graph demo using FlowCE's pinned mix16 source."""

from __future__ import annotations

import hashlib
import pathlib
import re
import subprocess
import sys

from build import OUTPUT, ROOT, ensure_source, extract_mix16

sys.path.insert(0, str(ROOT))
from tools.build import bytes_literal, compile_payload


def run(*args: str) -> str:
    return subprocess.run(args, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def paper_colors(source: str) -> dict[str, str]:
    start = source.index("const ui_theme ui_theme_paper = {{")
    end = source.index("const ui_theme ui_theme_night", start)
    triples = re.findall(r"\{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}", source[start:end])
    if len(triples) < 24:
        raise RuntimeError("pinned FlowCE Paper theme changed")

    def color(index: int) -> str:
        r, g, b = (int(part) >> 3 for part in triples[index])
        return f"0x{(r << 10) | (g << 5) | b:04x}u"

    return {"__PAPER_BG__": color(0), "__PAPER_INK__": color(1),
            "__PAPER_ACC__": color(4), "__PAPER_CARD__": color(7)}


def main() -> None:
    source = ensure_source()
    upstream_text = source.read_text(encoding="utf-8")
    original = extract_mix16(upstream_text)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    template = (ROOT / "demo" / "flowce" / "native_graph.c.in").read_text(encoding="utf-8")
    generated = OUTPUT / "native_graph.c"
    template = template.replace("__MIX16__", original)
    for placeholder, value in paper_colors(upstream_text).items():
        template = template.replace(placeholder, value)
    generated.write_text(template, encoding="utf-8")
    obj = OUTPUT / "native_graph.o"
    elf = OUTPUT / "native_graph.elf"
    binary = OUTPUT / "native_graph.bin"
    run("arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-Os",
        "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
        "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
        "-ffunction-sections", "-fdata-sections", "-c", str(generated), "-o", str(obj))
    run("arm-none-eabi-gcc", "-mcpu=cortex-m33", "-mthumb", "-nostdlib",
        "-Wl,--gc-sections", "-T", str(ROOT / "tools" / "home_shell.ld"),
        str(obj), "-o", str(elf))
    symbols = run("arm-none-eabi-nm", "-n", str(elf))
    if not re.search(r"^200ab000\s+T\s+shell_event$", symbols, re.MULTILINE):
        raise RuntimeError("native event entry moved")
    alloc = run("arm-none-eabi-readelf", "-SW", str(elf))
    sections = [s for s in alloc.splitlines() if re.match(r"\s*\[\s*\d+\]", s)
                and re.search(r"\bA[XW]?\b", s)]
    if len(sections) != 1 or ".text" not in sections[0]:
        raise RuntimeError(f"unexpected loadable sections: {sections}")
    run("arm-none-eabi-objcopy", "-O", "binary", "-j", ".text", str(elf), str(binary))
    shell = binary.read_bytes()
    if not 0 < len(shell) < 0xe80:
        raise RuntimeError(f"graph demo exceeds 4 KiB code area: {len(shell)}")
    installer, _ = compile_payload(ROOT / "payload" / "module_shell_installer.S",
                                   OUTPUT / "graph-installer")
    loader = (ROOT / "loader" / "module_shell_template.py").read_text(encoding="ascii")
    output = ROOT / "deliver" / "FLOWDEMO.py"
    output.write_text(loader.replace("__SHELL_BYTES__", bytes_literal(shell)).replace(
        "__PAYLOAD_BYTES__", bytes_literal(installer)), encoding="ascii")
    print(f"FlowCE source: {source}, pinned at 68cddf63227fac3e17b571a43ff8aa2b22cc1839")
    print(f"native graph: {len(shell)} bytes, SHA-256 {hashlib.sha256(shell).hexdigest()}")
    print(f"transfer: {output}, {output.stat().st_size} bytes, SHA-256 {hashlib.sha256(output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
