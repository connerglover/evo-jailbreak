"""Host-seed a no-old-E-retirement C variant on separate pre/post-GC copies.

The experiment isolates Home selection. Replacing C bytes invalidates the
existing EVJRNL2 binding, so this is not a valid guest install or recovery
package. Saved source images remain unchanged.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_evop_home_auto_guest import build as build_hook
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from probe_launcher_capacity import read_ram
from validate_combined_hook_install_guest import HOOK, sha
from validate_evop_home18_persistent_guest import guest_run


INSTALLED = ROOT / ".build/fallback-combined-v2-full-w3ynnfrk/working.flash"
POST_GC = ROOT / ".build/fallback-combined-v2-full-w3ynnfrk/fallback-postflight-v2-w94ksuvy/working.flash"
FALLBACK = ROOT / ".build/evop-home-auto-t9qzk81l/fallback"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)


def control(output: Path, label: str, source: bytes, data: bytes,
            cli: Path, bundle: Path) -> dict:
    active_c = [item for item in entries(source)
                if item.name == "GCFIXC" and item.status == 255]
    active_e = [item for item in entries(source)
                if item.name == "GCFIXE" and item.status == 255]
    if len(active_c) != 1 or len(active_e) != 1 or active_c[0].length != len(data):
        raise RuntimeError(f"{label}: expected active C and E records")
    image = bytearray(source)
    start = 16 + active_c[0].data
    image[start:start + len(data)] = data
    image = bytes(image)
    old_data = source[start:start + len(data)]
    if (old_data == data or image[SIGNED] != source[SIGNED] or
            source[PERSISTENT.start:start] != image[PERSISTENT.start:start] or
            source[start + len(data):PERSISTENT.stop] !=
            image[start + len(data):PERSISTENT.stop]):
        raise RuntimeError(f"{label}: host seed changed outside active C data")
    flash = output / f"{label}.flash"
    flash.write_bytes(image)
    state, home_screen = guest_run(output, f"{label}-home", cli, bundle, flash)
    ram = read_ram(cli, bundle, flash, state,
                   {"count": (0x200a74f0, 2), "grid": (0x200e6508, 8)})
    _, selected_screen = guest_run(output, f"{label}-selected", cli, bundle,
        flash, state, keys="down down down down wait=300", cycles=400000000)
    _, apps_screen = guest_run(output, f"{label}-apps", cli, bundle, flash,
        state, keys=APPS_KEYS, cycles=2200000000)
    if (ram["count"] != bytes.fromhex("1200") or
            ram["grid"] != bytes.fromhex("1200040002000500") or
            sha(apps_screen.read_bytes()) != FIXED_APPS_LIST_SHA256):
        raise RuntimeError(f"{label}: C Home registration or Apps list differs")
    after = flash.read_bytes()
    if (after[PERSISTENT] != image[PERSISTENT] or after[SIGNED] != source[SIGNED] or
            len([item for item in entries(after)
                 if item.name == "GCFIXE" and item.status == 255]) != 1):
        raise RuntimeError(f"{label}: guest boot changed active Archive")
    return {"original_c_data_sha256": sha(old_data),
            "variant_c_data_sha256": sha(data),
            "home_count": ram["count"].hex(), "home_grid": ram["grid"].hex(),
            "home_screen_sha256": sha(home_screen.read_bytes()),
            "selected_screen_sha256": sha(selected_screen.read_bytes()),
            "apps_screen_sha256": sha(apps_screen.read_bytes()),
            "apps_matches_fixed_reference": sha(apps_screen.read_bytes()) == FIXED_APPS_LIST_SHA256,
            "e_still_active": True, "persistent_unchanged_after_boot": True}


def main() -> dict:
    output = Path(tempfile.mkdtemp(prefix="fallback-c-no-retire-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    icons = ((FALLBACK / "CTICON.py").read_bytes(),
             (FALLBACK / "GPICON.py").read_bytes())
    data, header, manifest = build_hook(output / "hook", icons, retire_old_e=False)
    old_data = (HOOK / "GCFIXC.data.bin").read_bytes()
    old_header = (HOOK / "GCFIXC.header.bin").read_bytes()
    if len(data) != len(old_data) or header != old_header or data == old_data:
        raise RuntimeError("no-retire C variant shape differs or did not change")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    pre = control(output, "pre-gc", INSTALLED.read_bytes(), data, cli, bundle)
    post = control(output, "post-gc", POST_GC.read_bytes(), data, cli, bundle)
    result = {"scope": "host-seeded no-retire-old-E C selector control; emulator only",
              "output": str(output), "variant_data_sha256": sha(data),
              "variant_header_sha256": sha(header), "builder": manifest,
              "pre_gc": pre, "post_gc": post,
              "journal_binding_invalidated_by_host_seed": True,
              "guest_install": False}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
