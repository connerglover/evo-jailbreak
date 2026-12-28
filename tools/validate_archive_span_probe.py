"""Validate the 98 KB read-only Archive span diagnostic on disposable flash."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_archive_layout_probe import build
from validate_archive_wrap import KEYS, run


HOLDER_SIZE = 98304
SCREEN_HASHES = {
    "erased": "a1cbf6bbde1bb2935f076a92391f306f18507bfaf5d08e735abd1032fe631947",
    "deep-occupied": "85ceb2f9270499ea0b5756089b2f0fabb0e6bba90a305052207845c66cbb695d",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefilled_evidence_dir", type=Path)
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path,
                        default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    bundle, target = args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    output = Path(tempfile.mkdtemp(prefix="archive-span-probe-", dir=ROOT / ".build"))
    program = output / "ARCHSPAN.py"
    build(program, holder_size=HOLDER_SIZE)
    if program.read_bytes() != (ROOT / "deliver/ArchiveSpan98304.py").read_bytes():
        raise RuntimeError("checked-in 98 KB diagnostic differs from rebuilt output")
    source = args.prefilled_evidence_dir / "user-programs.flash"
    prior = json.loads((args.prefilled_evidence_dir / "summary.json").read_text())
    header = int(prior["shifted_holder_header_vma"], 16)
    if len(prior["preexisting_archive_programs"]) != 3:
        parser.error("expected three-program Archive fixture")
    results = []
    for label, mut_at in (("erased", None), ("deep-occupied", header - 4096)):
        flash = output / f"{label}.flash"
        shutil.copyfile(source, flash)
        original = bytearray(flash.read_bytes())
        if mut_at is not None:
            if original[16 + mut_at] != 0xff:
                raise RuntimeError("deep occupied probe byte is not erased")
            original[16 + mut_at] = 0xfe
            flash.write_bytes(original)
        state = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "ARCHSPAN", str(state))
        screenshot = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screenshot))
        after = flash.read_bytes()
        screen_hash = hashlib.sha256(screenshot.read_bytes()).hexdigest()
        if ("resets: 0" not in report or
                screen_hash != SCREEN_HASHES[label] or
                after[16 + 0x680000:16 + 0x1000000] !=
                original[16 + 0x680000:16 + 0x1000000] or
                after[16 + 0x380000:16 + 0x680000] !=
                original[16 + 0x380000:16 + 0x680000]):
            raise RuntimeError(f"{label} diagnostic changed flash or reset guest")
        results.append({"case": label,
                        "screenshot_sha256": screen_hash,
                        "archive_and_signed_images_unchanged": True})
    summary = {"holder_size": HOLDER_SIZE, "probe_bytes": HOLDER_SIZE + 600,
               "cases": results, "evidence_dir": str(output),
               "scope": "disposable emulator flash with three preexisting programs; no hardware"}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
