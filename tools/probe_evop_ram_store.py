"""Try the observed stock OS list-assignment routine from a guest EVOP App.

This is an emulator-only feasibility probe. It must not become an SDK API
without bounds, lifecycle, and repeated-reset controls.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from probe_evop_runner import launch
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"
LIST_FILE = ROOT / ".build/ram-list-layout-xuzc_6o0/EVLST.8xl2"
PROBE = r'''
#include "evo_program.h"

static const uint16_t target_name[] = {
    0x8200u, 0xe836u, 0xe804u, 0xe815u, 0xe812u, 0xe800u, 0xe815u, 0u
};

static int copy_list(void) {
    uint32_t name_length = 0;
    int32_t slot = evo_ram_object_slot("EVLST", 5u, 0xe836u, 0x611u,
                                       0x602u, &name_length);
    if (slot < 0 || name_length != 5u) return 0;
    int32_t (*assign)(const uint16_t *, uint32_t, uint32_t) =
        (int32_t (*)(const uint16_t *, uint32_t, uint32_t))0x0044ba51u;
    int32_t result = assign(target_name + 1, (uint32_t)slot, 0u);
    uint16_t elements = 0;
    return result > 0 && evo_ram_list_tokens("EVSAV", 0, 0, &elements) == 11 &&
           elements == 3u;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0])
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      copy_list() ? 0x07e0u : 0xf800u);
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-ram-store-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE_FLASH, flash)
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    source = output / "probe.c"
    source.write_text(PROBE, encoding="ascii")
    carrier = output / "STORTRY.py"
    build(source, output / "STORTRY.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "STORTRY", str(output / "probe.state"), "--archive")
    state = output / "list.state"
    run(output / "send-list.txt", str(sender), str(bundle), str(flash),
        str(LIST_FILE), "EVLST", str(state), "--ram-list-file")
    if args.prepare_only:
        print(json.dumps({"flash": str(flash), "state": str(state),
                          "scope": "disposable emulator before assignment call"}, indent=2))
        return
    try:
        result = launch(output, "program", cli, bundle, flash, state,
                        "on wait=300 down down down down enter wait=300")
        rgb = result.getpixel((100, 100))
        guest_reset = False
    except RuntimeError as exc:
        report = (output / "program.txt").read_text(encoding="utf-8")
        if "guest reset" not in str(exc) or "resets: 1 " not in report:
            raise
        rgb = None
        guest_reset = True
    if flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed:
        raise RuntimeError("guest store trial changed signed images")
    summary = {"screen_rgb": rgb, "guest_list_copy_visible": rgb == (0, 255, 0),
               "guest_reset": guest_reset, "signed_images_unchanged": True,
               "scope": "disposable emulator trial; no hardware write API",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
