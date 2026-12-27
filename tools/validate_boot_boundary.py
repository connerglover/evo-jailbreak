"""Compare cold boots of stock and one-byte-modified disposable emulator flash."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit


def run(*command: str) -> str:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    report = result.stdout + result.stderr
    if result.returncode:
        raise RuntimeError(f"{command[0]} exited {result.returncode}: {report[-500:]}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--cli", type=Path, default=ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe")
    args = parser.parse_args()
    bundle, cli = args.bundle.resolve(), args.cli.resolve()
    audit(bundle)
    if not cli.is_file():
        parser.error(f"build the sibling emulator first: {cli}")

    output_root = ROOT / ".build"
    output_root.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="boot-boundary-", dir=output_root))
    stock = output / "stock.evoflash"
    (output / "provision.txt").write_text(run(str(cli), "provision", str(bundle), "--flash-file", str(stock)))
    copies = {"stock": stock}
    mutations = {}
    for name, address in {"os": 0x00500000, "smartpad": 0x00674700}.items():
        target = output / f"changed-{name}.evoflash"
        shutil.copyfile(stock, target)
        raw = bytearray(target.read_bytes())
        if raw[:8] != b"EVOFLASH" or len(raw) < 16 + 0x01000000:
            raise ValueError("unexpected emulator flash format")
        offset = 16 + address
        before = raw[offset]
        raw[offset] ^= 1
        target.write_bytes(raw)
        copies[name] = target
        mutations[name] = {"address": hex(address), "before": hex(before), "after": hex(raw[offset])}

    screens = {}
    hashes = {}
    for name, flash in copies.items():
        screenshot = output / f"boot-{name}.png"
        report = run(str(cli), "run", str(bundle), "--flash-file", str(flash),
                     "--max-cycles", "700000000", "--screenshot", str(screenshot))
        (output / f"boot-{name}.txt").write_text(report)
        if "stop: cycle-limit" not in report or "resets: 0" not in report:
            raise RuntimeError(f"unexpected boot result for {name}: {report[-400:]}")
        with Image.open(screenshot) as image:
            screens[name] = image.convert("RGB").getpixel((0, 0))
        hashes[name] = hashlib.sha256(screenshot.read_bytes()).hexdigest()
    if screens["stock"] == (0, 0, 0) or any(screens[name] != (0, 0, 0) for name in mutations):
        raise RuntimeError(f"unexpected stock/modified screens: {screens}")
    if hashes["os"] != hashes["smartpad"] or hashes["stock"] == hashes["os"]:
        raise RuntimeError(f"unexpected screenshot hashes: {hashes}")

    summary = {"mutations": mutations, "screenshot_sha256": hashes,
               "stock_reached_home": True, "modified_images_reached_install_screen": True,
               "evidence_dir": str(output),
               "scope": "emulator flash copies only; no guest USB install or hardware test"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
