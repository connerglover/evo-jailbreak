"""Emulator trial of USB progress probe, two writes, and probe again."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from build_resident_upgrade_status import SOURCE
from resident_status_ocr import decode
from run_resident_distinct_usb import PACKAGE, STATUS, load_package
from validate_archive_wrap import KEYS, run


def main() -> None:
    manifest, by_index, _ = load_package(PACKAGE)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="resident-usb-sequence-", dir=ROOT / ".build"))
    original = SOURCE.read_bytes()
    flash = output / "working.flash"
    flash.write_bytes(original)
    results = []
    def invoke(program: Path, name: str, label: str) -> Path:
        state = output / f"{label}.state"
        before = flash.read_bytes()
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), name, str(state))
        if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
                before[16 + 0x380000:16 + 0x1000000]:
            raise RuntimeError(f"{label}: transfer changed flash")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        if "resets: 0 " not in report:
            raise RuntimeError(f"{label}: guest reset")
        return screen
    for index in range(2):
        before = flash.read_bytes()
        status = decode(invoke(STATUS, "GDNEXT", f"before-{index}"))
        if status != 64 + index or flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
                before[16 + 0x380000:16 + 0x1000000]:
            raise RuntimeError(f"stage {index}: progress probe did not match")
        stage = by_index[index]
        program = (ROOT / stage["program"]).resolve()
        screen = invoke(program, f"GD{index:02d}", f"stage-{index}")
        changed = flash.read_bytes()
        target, size = int(stage["target_vma"], 16), stage["bytes"]
        lo, hi = 16 + target, 16 + target + size
        if (before[16 + 0x380000:lo] != changed[16 + 0x380000:lo] or
                before[hi:16 + 0x1000000] != changed[hi:16 + 0x1000000] or
                hashlib.sha256(changed[lo:hi]).hexdigest() != stage["content_sha256"]):
            raise RuntimeError(f"stage {index}: write escaped its block")
        results.append({"index": index, "progress": status,
                        "writer_screen": str(screen)})
    final_status = decode(invoke(STATUS, "GDNEXT", "after-1"))
    if final_status != 66:
        raise RuntimeError("progress did not advance after two guest writes")
    result = {"output": str(output), "stages": results,
              "next_progress": final_status, "signed_images_unchanged":
              flash.read_bytes()[16 + 0x380000:16 + 0x680000] ==
              original[16 + 0x380000:16 + 0x680000],
              "scope": "disposable emulator; no hardware writes"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
