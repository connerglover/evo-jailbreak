"""Try per-draw Home icon recoloring on host-patched disposable v5 flash.

This isolates the timing change; it does not produce a calculator installer.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from validate_archive_wrap import run


INPUT_SHA256 = "8f1d1b57fda257f94d99776652248e54923816e4599eac7790365e83cdd49354"
DEFINES = ("EVO_GC_RUNNER=1", "EVO_HOVER_CORNER=0x182d",
           "EVO_HOVER_SELECTED=0x07ff", "EVO_HOVER_IDLE=0x035a",
           "EVO_HOVER_PALETTE_OFFSET=12")
SELECTED = (0, 255, 255)
IDLE = (0, 105, 214)


def main() -> None:
    source = ROOT / ".build/guest-resident-bundle-pbv_yvvb/working.flash"
    original = source.read_bytes()
    if hashlib.sha256(original).hexdigest() != INPUT_SHA256:
        raise RuntimeError("unexpected v5 input fixture")
    output = Path(tempfile.mkdtemp(prefix="hover-eager-", dir=ROOT / ".build"))
    provider = ROOT / "payload/archive_gc_icon_provider.S"
    old, _ = compile_payload(provider, output / "old-provider",
                             DEFINES + ("EVO_HOVER_THROTTLED=1",))
    eager, _ = compile_payload(provider, output / "eager-provider", DEFINES)
    active = [entry for entry in entries(original)
              if entry.name == "GCFIXC" and entry.status == 255 and
              entry.length == 6144]
    if len(active) != 1 or len(old) != len(eager) or len(old) > 224:
        raise RuntimeError("provider or active record layout changed")
    at = 16 + active[0].data + 5760
    if original[at:at + len(old)] != old:
        raise RuntimeError("input provider differs from checked-in source")
    changed = bytearray(original)
    changed[at:at + len(eager)] = eager
    if changed[:at] != original[:at] or changed[at + len(eager):] != original[at + len(old):]:
        raise RuntimeError("fixture patch touched more than the provider")
    flash = output / "working.flash"
    flash.write_bytes(changed)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    cold = output / "cold.state"
    boot = run(output / "boot.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--keys", "wait=300",
               "--max-cycles", "700000000", "--save-state", str(cold),
               "--screenshot", str(output / "cold.png"))
    if "resets: 0 " not in boot:
        raise RuntimeError("eager provider did not boot normally")
    selected_state = output / "selected.state"
    selected_screen = output / "selected.png"
    selected = run(output / "selected.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(flash), "--load-state", str(cold),
                   "--keys", "down down down down wait=200",
                   "--max-cycles", "500000000", "--save-state", str(selected_state),
                   "--screenshot", str(selected_screen))
    if ("resets: 0 " not in selected or
            Image.open(selected_screen).convert("RGB").getpixel((55, 180)) != SELECTED):
        raise RuntimeError("selected accent or Home focus failed")
    samples = []
    for milliseconds in (1, 5, 10, 20, 30, 40, 50, 75, 100, 150, 200, 300, 500):
        trial_flash = output / f"idle-{milliseconds}.flash"
        shutil.copyfile(flash, trial_flash)
        screenshot = output / f"idle-{milliseconds}.png"
        report = run(output / f"idle-{milliseconds}.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(trial_flash),
                     "--load-state", str(selected_state),
                     "--keys", f"up wait={milliseconds}",
                     "--max-cycles", "500000000", "--screenshot", str(screenshot))
        pixel = Image.open(screenshot).convert("RGB").getpixel((55, 180))
        samples.append({"milliseconds": milliseconds, "pixel": pixel})
        if "resets: 0 " not in report or pixel != IDLE:
            raise RuntimeError(f"idle accent failed at {milliseconds} ms: {pixel}")
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != bytes(changed)[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("hover test changed Archive or signed images")
    summary = {"provider_bytes": len(eager), "samples": samples,
               "guest_resets": 0, "archive_unchanged_during_run": True,
               "scope": "host-patched disposable v5 emulator fixture",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
