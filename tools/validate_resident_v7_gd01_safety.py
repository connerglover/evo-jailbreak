"""Exercise GD1SAFE as a read-only guest probe across GD01 block states."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_resident_v7_gd01_safety import PACKAGE, build
from resident_gd01_safety_ocr import decode_safety
from validate_archive_wrap import KEYS, run


SOURCE = ROOT / ".build/v7-desktop-guest-x84u3gng/fresh/working.flash"
SOURCE_SHA256 = "2361209e893b7032c7c03a593f64a06a40cb8b525b73f0458b82abe85a6cf9df"
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    built = build()
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256:
        raise RuntimeError("physical GD00 guest fixture changed")
    manifest = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    data = (PACKAGE / "GCFIXD.data.bin").read_bytes()
    first = 16 + int(manifest["stages"][0]["target_vma"], 16)
    second = 16 + int(manifest["stages"][1]["target_vma"], 16)
    if (source[first:first + 256] != data[:256] or
            source[second:second + 256] != b"\xff" * 256):
        raise RuntimeError("GD00 complete/GD01 erased source differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-gd01-safety-", dir=ROOT / ".build"))
    if int.from_bytes(source[16 + 0x003af12c:16 + 0x003af130], "little") != 0x8010f8d0:
        raise RuntimeError("pinned source OS guard word differs")
    wrong_word = build(output=output / "wrong-OS-expectation",
                       os_word_expected=0x8010f8d1)
    if wrong_word["program_sha256"] == built["program_sha256"]:
        raise RuntimeError("wrong OS expectation did not change probe")
    cases = {}
    for name, expected in (("erased", 42), ("partial", 43), ("complete", 44),
                           ("bad-GD00", 45), ("incompatible", 46),
                           ("OS-word-mismatch", 47)):
        image = bytearray(source)
        if name == "partial":
            image[second] = data[256]
        elif name == "complete":
            image[second:second + 256] = data[256:512]
        elif name == "bad-GD00":
            image[first] ^= 1
        elif name == "incompatible":
            image[second] = 0
        case = output / name
        case.mkdir()
        flash = case / "working.flash"
        flash.write_bytes(image)
        sent = case / "sent.state"
        probe = wrong_word if name == "OS-word-mismatch" else built
        run(case / "send.txt", str(sender), str(bundle), str(flash),
            probe["program"], "GD1SAFE", str(sent))
        if flash.read_bytes()[PERSISTENT] != bytes(image)[PERSISTENT]:
            raise RuntimeError(f"{name} transfer wrote Archive or signed images")
        screen = case / "result.png"
        report = run(case / "run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(sent),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        status = decode_safety(screen)
        if ("resets: 0 " not in report or status != expected or
                flash.read_bytes()[PERSISTENT] != bytes(image)[PERSISTENT]):
            raise RuntimeError(f"{name} read-only GD01 probe differed")
        cases[name] = {"status": status, "screen_sha256": digest(screen.read_bytes())}
        print(f"{name}: {status}", flush=True)
    result = {"probe": built, "wrong_OS_expectation_probe": wrong_word,
              "cases": cases, "signed_and_archive_unchanged": True,
              "scope": "disposable emulator only; no COM4 or physical writer",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
