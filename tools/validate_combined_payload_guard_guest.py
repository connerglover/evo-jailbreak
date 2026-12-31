"""Refuse a payload-only Archive change before the first combined-hook write.

Runs on disposable copied flash through emulator guest USB; no physical port.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from build_combined_hook_stages import build
from build_v7_auto_evop_hook_guest import SOURCE
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import HOOK, measured, sha
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches


PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
REFUSAL_SHA256 = "0d1f01554bc8f46faa4b143aca60fb75f4bb5ea55c2a649a60949e51e7c5b877"


def main() -> dict:
    source = SOURCE.read_bytes()
    layout = measured(source)
    data = (HOOK / "GCFIXC.data.bin").read_bytes()
    header = (HOOK / "GCFIXC.header.bin").read_bytes()
    output = Path(tempfile.mkdtemp(prefix="combined-payload-guard-", dir=ROOT / ".build"))
    manifest = build(output / "stages", source, data, header, layout)
    first = manifest["stages"][0]
    program = Path(first["program"])
    if sha(program.read_bytes()) != first["program_sha256"]:
        raise RuntimeError("first-stage executable differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    target = int(first["target_vma"], 16)
    outcomes = {}
    for label in ("clean", "changed-payload"):
        flash = output / f"{label}.flash"
        before = bytearray(source)
        if label == "changed-payload":
            address, length, _ = layout.required_spans[0]
            before[16 + address + min(1000, length - 1)] ^= 1
        flash.write_bytes(before)
        state = output / f"{label}.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(flash), str(program), "INSTALL", str(state))
        if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError(f"{label}: transfer changed persistent flash")
        screen = output / f"{label}.png"
        report = run(output / f"{label}-run.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state", str(state),
                     "--keys", KEYS, "--max-cycles", "650000000",
                     "--screenshot", str(screen))
        after = flash.read_bytes()
        if "resets: 0 " not in report or after[SIGNED] != before[SIGNED]:
            raise RuntimeError(f"{label}: reset or signed-byte change")
        if label == "clean":
            lo = 16 + target
            hi = lo + first["bytes"]
            if (not screenshot_matches(screen, INSTALL_SHA256) or
                    after[lo:hi] != data[:first["bytes"]] or
                    after[PERSISTENT.start:lo] != before[PERSISTENT.start:lo] or
                    after[hi:PERSISTENT.stop] != before[hi:PERSISTENT.stop]):
                raise RuntimeError("clean first stage failed its exact write")
        elif (after[PERSISTENT] != before[PERSISTENT] or
              not screenshot_matches(screen, REFUSAL_SHA256)):
            raise RuntimeError("changed user payload passed the first-stage guard")
        outcomes[label] = {"screen_sha256": sha(screen.read_bytes()),
                           "persistent_write": after[PERSISTENT] != before[PERSISTENT]}
    result = {"scope": "disposable emulator guest payload-guard control",
              "stage_program_sha256": sha(program.read_bytes()),
              "protected_payload_count": len(layout.required_spans),
              "outcomes": outcomes, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
