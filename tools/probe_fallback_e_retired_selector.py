"""Host-seed E retirement on disposable pre/post-GC C images to probe selection.

This is a selector control, not a guarded guest writer or recovery package.
Both saved input flashes remain unchanged.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from probe_launcher_capacity import read_ram
from validate_combined_hook_install_guest import sha
from validate_evop_home18_persistent_guest import guest_run


INSTALLED = ROOT / ".build/fallback-combined-v2-full-w3ynnfrk/working.flash"
POST_GC = ROOT / ".build/fallback-combined-v2-full-w3ynnfrk/fallback-postflight-v2-w94ksuvy/working.flash"
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def one(output: Path, label: str, source: bytes, cli: Path,
        bundle: Path) -> dict:
    es = [item for item in entries(source)
          if item.name == "GCFIXE" and item.status == 255]
    cs = [item for item in entries(source)
          if item.name == "GCFIXC" and item.status == 255]
    if len(es) != 1 or len(cs) != 1:
        raise RuntimeError(f"{label}: expected active E and C records")
    status_at = 16 + es[0].header + 4
    image = bytearray(source)
    image[status_at] = 0
    if (source[status_at] != 255 or image[SIGNED] != source[SIGNED] or
            sum(a != b for a, b in zip(source[PERSISTENT], image[PERSISTENT])) != 1):
        raise RuntimeError(f"{label}: host control changed more than E status")
    image = bytes(image)
    flash = output / f"{label}.flash"
    flash.write_bytes(image)
    state, home_screen = guest_run(output, f"{label}-home", cli, bundle, flash)
    ram = read_ram(cli, bundle, flash, state,
                   {"count": (0x200a74f0, 2), "grid": (0x200e6508, 8)})
    _, selected_screen = guest_run(output, f"{label}-selected", cli, bundle,
        flash, state, keys="down down down down wait=300", cycles=400000000)
    _, apps_screen = guest_run(output, f"{label}-apps", cli, bundle,
        flash, state, keys=APPS_KEYS, cycles=2200000000)
    after = flash.read_bytes()
    if (after[PERSISTENT] != image[PERSISTENT] or after[SIGNED] != source[SIGNED] or
            len([item for item in entries(after)
                 if item.name == "GCFIXC" and item.status == 255]) != 1 or
            len([item for item in entries(after)
                 if item.name == "GCFIXE" and item.status == 255]) != 0):
        raise RuntimeError(f"{label}: control boot changed persistent records")
    return {"source_sha256": sha(source), "retired_e_header": es[0].header,
            "home_count": ram["count"].hex(), "home_grid": ram["grid"].hex(),
            "home_screen_sha256": sha(home_screen.read_bytes()),
            "selected_screen_sha256": sha(selected_screen.read_bytes()),
            "apps_screen_sha256": sha(apps_screen.read_bytes()),
            "apps_matches_fixed_reference": sha(apps_screen.read_bytes()) == FIXED_APPS_LIST_SHA256,
            "persistent_unchanged_after_boot_and_apps": True}


def main() -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="fallback-e-retired-selector-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    result = {"scope": "host-seeded E status retirement selector controls; emulator only",
              "output": str(output), "guest_retirement": False,
              "pre_gc": one(output, "pre-gc", INSTALLED.read_bytes(), cli, bundle),
              "post_gc": one(output, "post-gc", POST_GC.read_bytes(), cli, bundle)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
