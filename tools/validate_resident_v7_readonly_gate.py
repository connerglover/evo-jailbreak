"""Exercise packaged v7 GDNEXT and independent GCRES on guest flash only."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from materialize_resident_v7 import verify_local, verify_zip
from resident_status_ocr import decode
from validate_archive_wrap import KEYS, run


SOURCE = ROOT / ".build/resident-gc-final-gc-8sz93dfm/working.flash"
PACKAGE = ROOT / ".build/resident-distinct-postgc-candidate-v7"
GDNEXT = PACKAGE / "GDNEXT.py"
GCRES = ROOT / "deliver/GCRES.py"
ZIP = ROOT / ".build/evo-sdk-release-v7-candidate.zip"
SOURCE_SHA256 = "1e176a068dbcacd6e1b1117587823f5301b70b671ae38123df328cdac7c6c7eb"
GDNEXT_SHA256 = "ff9411e85be32e8c2d5734bcaa563d704c6cd9a1f3fad5342569a74be4b20126"
GCRES_SHA256 = "eae66e42977b73047b1b0ddd847658a82c59e169d9044fb6d5281175804b6fca"
ZIP_SHA256 = "133ed6d6fb484e1e62044b1662f6b8a3ebac475a33e9c2d75e31342adc93a01f"
SIGNED_ARCHIVE = slice(16 + 0x380000, 16 + 0x1000000)
EXPECTED_GDNEXT = {"matching": 64, "occupied-first": 64,
                   "occupied-later": 45, "retired-hook": 45}
EXPECTED_GDNEXT_SCREEN = {
    "matching": "03dbdb7be20f007c69bd68cdc323803568a09883b938694026d58559fa596833",
    "occupied-first": "03dbdb7be20f007c69bd68cdc323803568a09883b938694026d58559fa596833",
    "occupied-later": "eed4800f002f59e30741d164050186470d8dd359aa62bd599a375975b4287eda",
    "retired-hook": "eed4800f002f59e30741d164050186470d8dd359aa62bd599a375975b4287eda",
}
EXPECTED_GCRES_SCREEN = {
    "matching": "810169589469b015cb543777b9c61f5cc5d4291043e8848a8a374b0ba5d45491",
    "occupied-first": "518bb67682c9e371525aeb57181d611dc3abad32efe8b4013a11a2bb06bb8073",
    "occupied-later": "518bb67682c9e371525aeb57181d611dc3abad32efe8b4013a11a2bb06bb8073",
    "retired-hook": "3ac69bf37d011469b7e2f6865c390b4b722139c58d468c7c997063dfe5da96b2",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def guest_probe(output: Path, label: str, program: Path,
                source: bytes, bundle: Path, sender: Path, cli: Path) -> dict:
    path = output / label
    path.mkdir()
    flash = path / "working.flash"
    flash.write_bytes(source)
    sent = path / "sent.state"
    run(path / "send.txt", str(sender), str(bundle), str(flash),
        str(program), program.stem, str(sent))
    if flash.read_bytes()[SIGNED_ARCHIVE] != source[SIGNED_ARCHIVE]:
        raise RuntimeError(f"{label}: RAM probe transfer changed Archive or signed images")
    screen = path / "result.png"
    report = run(path / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    if ("resets: 0 " not in report or
            flash.read_bytes()[SIGNED_ARCHIVE] != source[SIGNED_ARCHIVE]):
        raise RuntimeError(f"{label}: read-only probe reset or changed flash")
    return {"screen_sha256": digest(screen.read_bytes()),
            "screenshot": str(screen), "guest_resets": 0,
            "signed_images_and_archive_unchanged": True}


def main() -> None:
    local, archive = verify_local(), verify_zip(ZIP)
    index = json.loads((ROOT / ".build/resident-v7-local-index.json").read_text())
    source = SOURCE.read_bytes()
    if (digest(source) != SOURCE_SHA256 or
            digest(GDNEXT.read_bytes()) != GDNEXT_SHA256 or
            digest(GCRES.read_bytes()) != GCRES_SHA256 or
            index["files"].get(".build/resident-distinct-postgc-candidate-v7/GDNEXT.py") !=
            GDNEXT_SHA256 or archive["sha256"] != ZIP_SHA256 or
            local["stages"] != 41):
        raise RuntimeError("v7 ZIP, GDNEXT, GCRES, or source fixture differs")
    hooks = [entry for entry in entries(source)
             if entry.name == "GCFIXB" and entry.status == 255 and entry.length == 4096]
    if len(hooks) != 1 or hooks[0].header != 16521492:
        raise RuntimeError("source lacks the current 14-record hidden hook")
    occupied_first = bytearray(source)
    occupied_first[16 + 16505064 + 100] = 0
    occupied_later = bytearray(source)
    occupied_later[16 + 16505064 + 256 + 100] = 0
    retired = bytearray(source)
    retired[16 + hooks[0].header + 4] = 0
    cases = {"matching": source, "occupied-first": bytes(occupied_first),
             "occupied-later": bytes(occupied_later),
             "retired-hook": bytes(retired)}
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-readonly-gate-", dir=ROOT / ".build"))
    results = {}
    for name, image in cases.items():
        status = guest_probe(output, f"{name}-GDNEXT", GDNEXT, image,
                             bundle, sender, cli)
        status["decoded_value"] = decode(Path(status["screenshot"]))
        if (status["decoded_value"] != EXPECTED_GDNEXT[name] or
                status["screen_sha256"] != EXPECTED_GDNEXT_SCREEN[name]):
            raise RuntimeError(f"{name}: packaged GDNEXT gave wrong status")
        independent = guest_probe(output, f"{name}-GCRES", GCRES, image,
                                  bundle, sender, cli)
        if independent["screen_sha256"] != EXPECTED_GCRES_SCREEN[name]:
            raise RuntimeError(f"{name}: independent GCRES screen differs")
        results[name] = {"GDNEXT": status, "GCRES": independent}
        print(f"{name}: GDNEXT {status['decoded_value']}; GCRES screen "
              f"{independent['screen_sha256']}", flush=True)
    hashes = {name: result["GCRES"]["screen_sha256"]
              for name, result in results.items()}
    if (hashes["matching"] == hashes["occupied-first"] or
            hashes["occupied-first"] != hashes["occupied-later"] or
            hashes["matching"] == hashes["retired-hook"]):
        raise RuntimeError("GCRES did not distinguish matching, occupied, and retired layouts")
    summary = {"v7_gdnext_sha256": GDNEXT_SHA256, "independent_gcres_sha256": GCRES_SHA256,
               "case_results": results, "evidence_dir": str(output),
               "scope": "disposable emulator only; no physical USB or flash write"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
