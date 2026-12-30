"""Compare EVOP key/exit delivery after RAM-only and OS list-creation calls."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from probe_saved_registers import read_saved
from validate_archive_wrap import HOME_SHA256, run


CASES = (
    ("inplace", ROOT / ".build/evop-ram-inplace-nkog23hs", "update.state",
     "e46acd8b9a5965f1b04ab27da45af9fd3b60122fe87487972203f253d73f738e", True, True, "0x0000e0c8"),
    ("outer_clone", ROOT / ".build/evop-list-outer-93ot3rq_", "completed.state",
     "7903969ecfb3c121fc4a3e08dfd30e77007d936c31dfbcfc94f723e14424bfe3", False, False, None),
    ("raw_create", ROOT / ".build/evop-temp-create-x84hrbln", "completed.state",
     "ef14911e426c17d6a745969156481466ee55d4902cd099a351534a61bd8addb4", False, False, None),
    ("inner_create", ROOT / ".build/evop-ram-create-inner-w6lsfn20", "completed.state",
     "956057934a321646163a297d634e3ed536c78aaedfa67a8213eb01c53eca7359", False, False, None),
    ("create_on_up", ROOT / ".build/evop-ram-create-on-key-602n1gi_", "completed.state",
     "2df775da751a0f226da4a92e84834d4dabeb27fd3d0ce6e20469486b5247dec3", True, False, "0x0000e004"),
)


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-ram-key-path-", dir=ROOT / ".build"))
    results = []
    for label, evidence, state_name, expected_hash, should_callback, should_home, expected_token in CASES:
        fixture = (evidence / "working.flash").read_bytes()
        if hashlib.sha256(fixture).hexdigest() != expected_hash:
            raise RuntimeError(f"{label}: flash fixture changed")
        flash = output / f"{label}.flash"
        flash.write_bytes(fixture)
        persistent = fixture[16 + 0x380000:16 + 0x1000000]
        state = output / f"{label}-key.state"
        screen = output / f"{label}-key.png"
        report = run(output / f"{label}-key.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(flash), "--load-state",
                     str(evidence / state_name), "--keys", "yequ wait=300",
                     "--break", "0x20173000", "--max-cycles", "400000000",
                     "--save-state", str(state), "--screenshot", str(screen))
        callback = "stop: breakpoint pc=0x20173000" in report
        no_reset = "resets: 0 " in report
        color = Image.open(screen).convert("RGB").getpixel((100, 100))
        row = {"case": label, "key_reached_evop_entry": callback,
               "guest_no_reset": no_reset, "screen_rgb": color,
               "protected_flash_unchanged": flash.read_bytes()[
                   16 + 0x380000:16 + 0x1000000] == persistent}
        if callback:
            row["callback_key_token"] = read_saved(cli, bundle, flash, state)[
                "registers"]["r9"]
            after = output / f"{label}-after.png"
            follow = run(output / f"{label}-after.txt", str(cli), "run",
                         str(bundle), "--flash-file", str(flash),
                         "--load-state", str(state), "--max-cycles", "400000000",
                         "--screenshot", str(after))
            row["home_after_exit"] = ("resets: 0 " in follow and
                hashlib.sha256(after.read_bytes()).hexdigest() == HOME_SHA256)
        results.append(row)
        if (not no_reset or not row["protected_flash_unchanged"] or
                callback != should_callback or
                row.get("callback_key_token") != expected_token or
                row.get("home_after_exit", False) != should_home or
                (not should_callback and color != (0, 0, 255))):
            raise RuntimeError(f"{label}: EVOP key path changed")
    summary = {"cases": results,
               "conclusion": "allocation preserves Y= exit; inner name assignment already loses later key delivery; outer assignment from Up leaves a stale Up event",
               "scope": "disposable emulator control; no calculator access",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
