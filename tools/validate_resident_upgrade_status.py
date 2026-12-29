"""Exercise read-only GCFIXD progress detection at commit boundaries."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_resident_upgrade_status import PACKAGE, SOURCE, build
from resident_status_ocr import decode
from validate_archive_wrap import KEYS, run


FINAL = ROOT / ".build/guest-resident-upgrade-lxxp9_sp/working.flash"
EXPECTED_SCREENS = {
    "initial": "03dbdb7be20f007c69bd68cdc323803568a09883b938694026d58559fa596833",
    "first-block": "6929b53300cf9007865768428d07f91cd7263e50ef0b96a13466720c4bd64cc1",
    "prefix-3": "f7ab539cc9d28a09adf5d17654b015d244660a30a962e52d47375c4d2cecee1e",
    "prefix-5": "59199a18846fb8a3d3270bde85dcaefaf06a47d0650f0829b7850b03bde74c7b",
    "partial-first-word": "03dbdb7be20f007c69bd68cdc323803568a09883b938694026d58559fa596833",
    "out-of-order": "eed4800f002f59e30741d164050186470d8dd359aa62bd599a375975b4287eda",
    "header-tail": "f424fb944f7c9fa5154de1267118f0154f5a431e0fdc736697dcab5c7b19ab78",
    "two-active": "abc983db2a0ab10029e7b34994a7b4f0de6acb7d76864489ba0bf9e7365433d9",
    "complete": "aea13e16680d78c1346fc119627c0e88f814dfef0548b8db1e6b5cf42653de7c",
    "changed-app-header": "eed4800f002f59e30741d164050186470d8dd359aa62bd599a375975b4287eda",
}
EXPECTED_VALUES = {"initial": 64, "first-block": 65, "prefix-3": 67,
                   "prefix-5": 69, "partial-first-word": 64,
                   "out-of-order": 45, "header-tail": 113,
                   "two-active": 114, "complete": 128,
                   "changed-app-header": 45}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--final", type=Path, default=FINAL)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-upgrade-status-", dir=ROOT / ".build"))
    program = output / "GDNEXT.py"
    probe = build(program, args.package, args.source)
    original = args.source.read_bytes()
    data = (args.package / "GCFIXD.data.bin").read_bytes()
    header = (args.package / "GCFIXD.header.bin").read_bytes()
    manifest = json.loads((args.package / "manifest.json").read_text(encoding="utf-8"))
    start, free = manifest["target_data_vma"], manifest["target_header_vma"]
    cases: dict[str, bytes] = {"initial": original}
    first = bytearray(original)
    first[16 + start:16 + start + 256] = data[:256]
    cases["first-block"] = bytes(first)
    for index in (3, 5):
        prefix = bytearray(original)
        prefix[16 + start:16 + start + index * 256] = data[:index * 256]
        cases[f"prefix-{index}"] = bytes(prefix)
    partial = bytearray(original)
    partial[16 + start:16 + start + 4] = data[:4]
    cases["partial-first-word"] = bytes(partial)
    out_of_order = bytearray(original)
    out_of_order[16 + start + 256:16 + start + 512] = data[256:512]
    cases["out-of-order"] = bytes(out_of_order)
    tail = bytearray(original)
    tail[16 + start:16 + free + 44] = data + b"\xff" * 4 + header[4:]
    cases["header-tail"] = bytes(tail)
    active = bytearray(original)
    active[16 + start:16 + free + 44] = data + header
    cases["two-active"] = bytes(active)
    cases["complete"] = args.final.read_bytes()
    changed_app = bytearray(original)
    changed_app[16 + 16531896 + 8] ^= 1
    cases["changed-app-header"] = bytes(changed_app)
    results = {}
    for label, contents in cases.items():
        flash = output / f"{label}.flash"
        flash.write_bytes(contents)
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "GDNEXT", str(sent))
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        digest = hashlib.sha256(screen.read_bytes()).hexdigest()
        value = decode(screen)
        if ("resets: 0 " not in report or digest != EXPECTED_SCREENS[label] or
                value != EXPECTED_VALUES[label] or
                flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                contents[16 + 0x380000:16 + 0x1000000]):
            raise RuntimeError(f"{label}: wrong progress, reset, or flash change")
        results[label] = {"screen_sha256": digest, "decoded_value": value,
                          "guest_resets": 0, "flash_unchanged": True}
    summary = {"output": str(output), "probe": probe, "cases": results,
               "scope": "disposable emulator; synthetic boundary images except guest final"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
