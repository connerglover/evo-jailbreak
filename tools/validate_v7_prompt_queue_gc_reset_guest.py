"""Check OS Reset RAM after GC on the pinned transferable prompt-hook guest."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from validate_archive_wrap import HOME_SHA256, run
from validate_resident_stage_gc import active_hashes


SOURCE = ROOT / ".build/resident-gc-final-gc-9flg80lx/working.flash"
SOURCE_STATE = ROOT / ".build/resident-gc-final-gc-9flg80lx/post.state"
SOURCE_SHA256 = "1df45c453d8c8ac689be469908de3ebda5793803cbfcdc1143a30bef71f682a1"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> dict:
    original = SOURCE.read_bytes()
    if digest(original) != SOURCE_SHA256 or not SOURCE_STATE.is_file():
        raise RuntimeError("pinned post-GC fixture differs")
    hook = [record for record in entries(original)
            if record.name == "GCFIXC" and record.status == 255]
    marker = [record for record in entries(original)
              if record.name == "EVRST" and record.status == 255]
    if (len(hook) != 1 or hook[0].length != 6400 or len(marker) != 1 or
            b"# EVRST reset once 0" not in original[16 + marker[0].data:16 + marker[0].header]):
        raise RuntimeError("post-GC hook or consumed marker differs")
    output = Path(tempfile.mkdtemp(prefix="v7-prompt-gc-reset-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    reset_screen = output / "reset.png"
    report = run(output / "reset.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(SOURCE_STATE),
                 "--keys", "2nd toggle wait=500 7 wait=500 1 wait=500 2 wait=3000",
                 "--max-cycles", "2000000000", "--screenshot", str(reset_screen),
                 "--save-state", str(output / "reset.state"))
    after = flash.read_bytes()
    if ("resets: 1 " not in report or digest(reset_screen.read_bytes()) != HOME_SHA256 or
            active_hashes(after) != active_hashes(original) or
            after[16 + 0x380000:16 + 0x680000] != original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("post-GC OS Reset RAM did not return Home and preserve records")
    cold_flash = output / "cold.flash"
    shutil.copyfile(flash, cold_flash)
    cold_screen = output / "cold.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(cold_flash), "--keys", "wait=300",
               "--max-cycles", "700000000", "--screenshot", str(cold_screen))
    if ("resets: 0 " not in cold or digest(cold_screen.read_bytes()) != HOME_SHA256 or
            active_hashes(cold_flash.read_bytes()) != active_hashes(original)):
        raise RuntimeError("post-reset cold boot or active Archive records changed")
    result = {"scope": "disposable emulator only", "source_sha256": SOURCE_SHA256,
              "output": str(output), "os_reset_count": 1,
              "reset_home_sha256": digest(reset_screen.read_bytes()),
              "cold_home_sha256": digest(cold_screen.read_bytes()),
              "active_record_hashes_preserved": True, "signed_region_preserved": True,
              "note": "Consumed EVRST still auto-dismisses later OS Reset RAM prompts."}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
