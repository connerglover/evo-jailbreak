"""Emulator-only guarded EVOP list-assignment slot experiment.

The prior direct call passed a named object's metadata slot and was rejected
by the OS type classifier. This trial passes the adjacent list-body slot, but
only after validating the live object and target name. It is not an SDK API.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from PIL import Image

from analyze_ram_variable_table import analyze
from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from package_resident_bundle_transfer import load_client
from probe_saved_registers import read_saved
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/dynamic-gc-one-reset-2yw0a9nk/working.flash"
SOURCE_SHA256 = "dd431b92fa06dc04079562c127247494c19f843aeb3720279aa295ec18e5cbc5"
LIST_FILE = ROOT / ".build/ram-list-layout-xuzc_6o0/EVLST.8xl2"
LIST_SHA256 = "1ed446bbe23c5f6bb4d7258c5e924d99b995494b1c270812f3d74281ac796d75"
PROBE = r'''
#include "evo_program.h"

static const uint16_t target[] = {
    0x8200u, 0xe836u, 0xe804u, 0xe815u, 0xe812u, 0xe800u, 0xe815u, 0u
};

static int copy_list(void) {
    uint32_t length = 0;
    int32_t meta_slot = evo_ram_object_slot("EVLST", 5u, 0xe836u,
                                            0x611u, 0x602u, &length);
    if (meta_slot < 0 || length != 5u ||
            evo_ram_list_tokens("EVLST", 0, 0, 0) != 11 ||
            evo_ram_list_tokens("EVSAV", 0, 0, 0) !=
                EVO_PROGRAM_UNAVAILABLE ||
            (uint32_t)meta_slot < 0x20100004u)
        return 0;
    uint32_t body_slot = (uint32_t)meta_slot - 4u;
    uint32_t body = *(volatile uint32_t *)(uintptr_t)body_slot;
    if (body < 0x20100000u || body > 0x2017ffe0u || (body & 3u) ||
            *(volatile uint32_t *)(uintptr_t)body != 0x00030102u ||
            *(volatile uint32_t *)(uintptr_t)(body + 4u) != 11u)
        return 0;
    int32_t (*assign)(const uint16_t *, uint32_t, uint32_t) =
        (int32_t (*)(const uint16_t *, uint32_t, uint32_t))0x0044ba51u;
    int32_t result = assign(target + 1, body_slot, 0u);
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
    parser.add_argument("--classify-only", action="store_true")
    args = parser.parse_args()
    flash_bytes = SOURCE_FLASH.read_bytes()
    list_bytes = LIST_FILE.read_bytes()
    if (hashlib.sha256(flash_bytes).hexdigest() != SOURCE_SHA256 or
            hashlib.sha256(list_bytes).hexdigest() != LIST_SHA256):
        raise RuntimeError("unmeasured v5 runner or RAM list fixture")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-list-slot-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(flash_bytes)
    source = output / "probe.c"
    source.write_text(PROBE, encoding="ascii")
    carrier = output / "LASSIGN.py"
    build(source, output / "LASSIGN.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "LASSIGN", str(output / "probe.state"), "--archive")
    negative_before = flash.read_bytes()[16 + 0x380000:16 + 0x1000000]
    absent_screen = output / "absent.png"
    absent = run(output / "absent.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(output / "probe.state"),
                 "--keys", "on wait=300 down down down down enter wait=300",
                 "--break", "0x0044ba50", "--max-cycles", "1200000000",
                 "--screenshot", str(absent_screen))
    if ("stop: breakpoint" in absent or "resets: 0 " not in absent or
            Image.open(absent_screen).convert("RGB").getpixel((100, 100)) !=
            (255, 0, 0) or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != negative_before):
        raise RuntimeError("missing-source guard called OS assignment or wrote flash")
    list_state = output / "list.state"
    run(output / "send-list.txt", str(sender), str(bundle), str(flash),
        str(LIST_FILE), "EVLST", str(list_state), "--ram-list-file")
    before = flash.read_bytes()[16 + 0x380000:16 + 0x1000000]
    classified = output / "classified.state"
    report = run(output / "classify.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(list_state),
                 "--keys", "on wait=300 down down down down enter wait=300",
                 "--break", "0x0038ce58", "--max-cycles", "1200000000",
                 "--save-state", str(classified))
    if "stop: breakpoint pc=0x0038ce58" not in report:
        raise RuntimeError("guarded App did not reach OS type classifier")
    regs = read_saved(cli, bundle, flash, classified)["registers"]
    result = {"os_type_classifier": regs["r9"], "source_slot": regs["r5"],
              "missing_source_guard_refused_without_reset": True,
              "scope": "disposable v5 emulator list-body slot trial",
              "evidence_dir": str(output)}
    if args.classify_only:
        (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result, indent=2))
        return
    if regs["r9"] != "0x00000006":
        raise RuntimeError("OS rejected list-body slot before assignment")
    screen = output / "result.png"
    completed = output / "completed.state"
    followup = run(output / "followup.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(flash), "--load-state", str(classified),
                   "--max-cycles", "400000000", "--save-state", str(completed),
                   "--screenshot", str(screen), "--uart")
    result.update({"guest_resets": 1 if "resets: 1 " in followup else 0,
                   "screen_rgb": Image.open(screen).convert("RGB").getpixel((100, 100))
                   if screen.is_file() else None,
                   "archive_and_signed_images_unchanged":
                       flash.read_bytes()[16 + 0x380000:16 + 0x1000000] == before})
    if result["guest_resets"] or not result["archive_and_signed_images_unchanged"]:
        raise RuntimeError("list-body slot trial reset or changed persistent data")
    table = analyze(flash, completed)
    result["live_list_names"] = [row["name"] for row in table["named_objects"]
                                 if row["kind_word"] == "0x00000611"]
    if not {"EVLST", "EVSAV"}.issubset(result["live_list_names"]):
        raise RuntimeError("candidate did not add a live-table EVSAV object")
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(completed),
        "--usb-get", "hh01/inf/res?name=directory",
        "--usb-out", str(directory))
    client = load_client()
    names = {client.directory_display_name(row)
             for row in client.cbor_loads(directory.read_bytes())["data"]}
    result["os_directory_evls"] = "EVLST" in names
    result["os_directory_evsav"] = "EVSAV" in names
    result["sdk_writer_accepted"] = False
    if (not result["os_directory_evls"] or result["os_directory_evsav"] or
            tuple(result["screen_rgb"] or ()) != (255, 0, 0)):
        raise RuntimeError("partial OS registration outcome changed; reassess before use")
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
