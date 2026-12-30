"""Emulator-only trial: clone an OS list, then write caller-chosen RAM values.

The OS outer assignment creates the target; the SDK's checked fixed-size list
helper then changes its three values. This is not the general write_var API.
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
from archive_checkpoint_scan import entries
from package_resident_bundle_transfer import load_client
from probe_saved_registers import read_saved
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/dynamic-gc-one-reset-2yw0a9nk/working.flash"
SOURCE_SHA256 = "dd431b92fa06dc04079562c127247494c19f843aeb3720279aa295ec18e5cbc5"
RUNNER_SHA256 = "d85c0aa263ac51e35ffa1ddd29db67601c21fd77e661886decbf9cdac38369c7"
RUNNER_BYTES = 736
LIST_FILE = ROOT / ".build/ram-list-layout-xuzc_6o0/EVLST.8xl2"
LIST_SHA256 = "1ed446bbe23c5f6bb4d7258c5e924d99b995494b1c270812f3d74281ac796d75"
WRONG_LIST = ROOT / ".build/ram-list-layout-t04k26qn/EVLST.8xl2"
WRONG_SHA256 = "34fcbc014ac968bf6ee0b7c55345cbd7219b1c17800c042a6606fa8e3b5054cb"
EXPECTED_FILE = ROOT / ".build/ram-list-layout-3_9odx09/EVLST.8xl2"
EXPECTED_SHA256 = "5cadacc3ec2428f8fc132a0d155ed0f4ce818dba5bebadd2aece244d632fd435"
PROBE = r'''
#include "evo_program.h"

static const uint16_t target[] = {
    0x8200u, 0xe836u, 0xe804u, 0xe815u, 0xe812u, 0xe800u, 0xe815u, 0u
};
static const uint16_t source_tokens[] = {
    0xe5u, 33u, 1u, 31u, 22u, 1u, 31u, 11u, 1u, 31u, 0xd9u
};
static const uint16_t written_tokens[] = {
    0xe5u, 66u, 1u, 31u, 55u, 1u, 31u, 44u, 1u, 31u, 0xd9u
};
static const uint16_t old_values[] = {11u, 22u, 33u};
static const uint16_t new_values[] = {44u, 55u, 66u};

static int target_matches(const uint16_t *expected) {
    uint16_t tokens[11], elements = 0;
    if (evo_ram_list_tokens("EVSAV", tokens, 11u, &elements) != 11 ||
            elements != 3u) return 0;
    for (unsigned at = 0; at < 11u; ++at)
        if (tokens[at] != expected[at]) return 0;
    return 1;
}

static int copy_list(void) {
    uint32_t length = 0;
    uint16_t tokens[11], elements = 0;
    if (target_matches(written_tokens)) return 2;
    int32_t meta_slot = evo_ram_object_slot("EVLST", 5u, 0xe836u,
                                            0x611u, 0x602u, &length);
    if (meta_slot < 0 || length != 5u ||
            evo_ram_list_tokens("EVLST", tokens, 11u, &elements) != 11 ||
            elements != 3u ||
            evo_ram_list_tokens("EVSAV", 0, 0, 0) !=
                EVO_PROGRAM_UNAVAILABLE ||
            (uint32_t)meta_slot < 0x20100004u)
        return 0;
    for (unsigned at = 0; at < 11u; ++at)
        if (tokens[at] != source_tokens[at]) return 0;
    uint32_t body_slot = (uint32_t)meta_slot - 4u;
    uint32_t body = *(volatile uint32_t *)(uintptr_t)body_slot;
    if (body < 0x20100000u || body > 0x2017ffe0u || (body & 3u) ||
            *(volatile uint32_t *)(uintptr_t)body != 0x00030102u ||
            *(volatile uint32_t *)(uintptr_t)(body + 4u) != 11u)
        return 0;
    int32_t (*assign)(const uint16_t *, uint32_t, uint32_t) =
        (int32_t (*)(const uint16_t *, uint32_t, uint32_t))0x0044c089u;
    (void)assign(target + 1, body_slot, 0u);
    if (!target_matches(source_tokens) ||
            evo_ram_list_replace3_small("EVSAV", old_values, new_values) != 3)
        return 0;
    return target_matches(written_tokens) ? 1 : 0;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0]) {
        int result = copy_list();
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      result == 1 ? 0x07e0u :
                      result == 2 ? 0x001fu : 0xf800u);
    }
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
            hashlib.sha256(list_bytes).hexdigest() != LIST_SHA256 or
            hashlib.sha256(WRONG_LIST.read_bytes()).hexdigest() != WRONG_SHA256 or
            hashlib.sha256(EXPECTED_FILE.read_bytes()).hexdigest() != EXPECTED_SHA256):
        raise RuntimeError("unmeasured v5 runner or RAM list fixture")
    records = [item for item in entries(flash_bytes)
               if item.name == "GCFIXC" and item.status == 255]
    if len(records) != 1 or hashlib.sha256(
            flash_bytes[16 + records[0].data + 3072:
                        16 + records[0].data + 3072 + RUNNER_BYTES]).hexdigest() != RUNNER_SHA256:
        raise RuntimeError("relocated v5 runner bytes changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-ram-create-values-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(flash_bytes)
    source = output / "probe.c"
    source.write_text(PROBE, encoding="ascii")
    carrier = output / "LVALUES.py"
    build(source, output / "LVALUES.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "LVALUES", str(output / "probe.state"), "--archive")
    negative_before = flash.read_bytes()[16 + 0x380000:16 + 0x1000000]
    absent_screen = output / "absent.png"
    absent = run(output / "absent.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(output / "probe.state"),
                 "--keys", "on wait=300 down down down down enter wait=300",
                 "--break", "0x0044c088", "--max-cycles", "1200000000",
                 "--screenshot", str(absent_screen))
    if ("stop: breakpoint" in absent or "resets: 0 " not in absent or
            Image.open(absent_screen).convert("RGB").getpixel((100, 100)) !=
            (255, 0, 0) or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != negative_before):
        raise RuntimeError("missing-source guard called OS assignment or wrote flash")
    wrong_source = output / "EVLST.py"
    wrong_source.write_text("print('WRONGTYPE')\n", encoding="ascii")
    run(output / "send-wrong-type.txt", str(sender), str(bundle), str(flash),
        str(wrong_source), "EVLST", str(output / "wrong-type.state"))
    wrong_screen = output / "wrong-type.png"
    wrong = run(output / "wrong-type.txt", str(cli), "run", str(bundle),
                "--flash-file", str(flash), "--load-state",
                str(output / "wrong-type.state"), "--keys",
                "on wait=300 down down down down enter wait=300",
                "--break", "0x0044c088", "--max-cycles", "1200000000",
                "--screenshot", str(wrong_screen))
    if ("stop: breakpoint" in wrong or "resets: 0 " not in wrong or
            Image.open(wrong_screen).convert("RGB").getpixel((100, 100)) !=
            (255, 0, 0) or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != negative_before):
        raise RuntimeError("wrong-type source reached OS assignment or wrote flash")
    run(output / "send-wrong-list.txt", str(sender), str(bundle), str(flash),
        str(WRONG_LIST), "EVLST", str(output / "wrong-list.state"),
        "--ram-list-file")
    wrong_list_screen = output / "wrong-list.png"
    wrong_list_report = run(output / "wrong-list.txt", str(cli), "run", str(bundle),
                            "--flash-file", str(flash), "--load-state",
                            str(output / "wrong-list.state"), "--keys",
                            "on wait=300 down down down down enter wait=300",
                            "--break", "0x0044c088", "--max-cycles",
                            "1200000000", "--screenshot", str(wrong_list_screen))
    if ("stop: breakpoint" in wrong_list_report or
            "resets: 0 " not in wrong_list_report or
            Image.open(wrong_list_screen).convert("RGB").getpixel((100, 100)) !=
            (255, 0, 0) or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != negative_before):
        raise RuntimeError("unexpected list content reached OS assignment")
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
              "wrong_type_source_guard_refused_without_reset": True,
              "unexpected_list_guard_refused_without_reset": True,
              "scope": "disposable v5 emulator new RAM list from caller values",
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
    exited = output / "after-key.state"
    exit_report = run(output / "exit.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(completed),
                      "--keys", "yequ wait=300", "--max-cycles", "400000000",
                      "--save-state", str(exited))
    result["key_stimulus_without_reset"] = "resets: 0 " in exit_report
    if not result["key_stimulus_without_reset"]:
        raise RuntimeError("guest reset after key stimulus")
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(exited),
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(directory))
    client = load_client()
    rows = client.cbor_loads(directory.read_bytes())["data"]
    names = [client.directory_display_name(row) for row in rows]
    result["os_directory_evls"] = names.count("EVLST") == 1
    result["os_directory_evsav"] = names.count("EVSAV") == 1
    if not result["os_directory_evls"] or not result["os_directory_evsav"]:
        raise RuntimeError("new RAM list not uniquely directory visible")
    evsav = rows[names.index("EVSAV")]
    exported = output / "EVSAV.cbor"
    run(output / "export.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(exited),
        "--usb-get", "hh01/xfr/" + client.variable_resource_name(evsav),
        "--usb-out", str(exported))
    stock = client.cbor_loads(EXPECTED_FILE.read_bytes()[:-2])
    native = client.cbor_loads(exported.read_bytes())
    result["new_values_export_matches_stock"] = (
        native["data"] == stock["data"] and native["metaData"]["type"] == 1 and
        native["metaData"]["flags"] == 0)
    if not result["new_values_export_matches_stock"]:
        raise RuntimeError("new list values differ from stock-created bytes")
    source_row = rows[names.index("EVLST")]
    source_export = output / "EVLST.cbor"
    run(output / "source-export.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(exited),
        "--usb-get", "hh01/xfr/" + client.variable_resource_name(source_row),
        "--usb-out", str(source_export))
    source_native = client.cbor_loads(source_export.read_bytes())
    result["source_list_unchanged"] = (
        source_native["data"] == client.cbor_loads(LIST_FILE.read_bytes()[:-2])["data"])
    if not result["source_list_unchanged"]:
        raise RuntimeError("source list changed during target creation")
    again = output / "again.png"
    again_report = run(output / "again.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(flash), "--load-state", str(exited),
                       "--keys", "enter wait=300", "--max-cycles", "400000000",
                       "--break", "0x0044c088", "--save-state",
                       str(output / "again.state"), "--screenshot", str(again))
    result["later_key_did_not_call_assign"] = (
        "stop: breakpoint" not in again_report and "resets: 0 " in again_report)
    result["repeat_screen_rgb"] = Image.open(again).convert("RGB").getpixel((100, 100))
    if not result["later_key_did_not_call_assign"]:
        raise RuntimeError("later key stimulus called outer assignment or reset")
    repeated_directory = output / "repeat-directory.cbor"
    run(output / "repeat-directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(output / "again.state"),
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(repeated_directory))
    repeated_names = [client.directory_display_name(row) for row in
                      client.cbor_loads(repeated_directory.read_bytes())["data"]]
    result["repeat_directory_has_one_target"] = repeated_names.count("EVSAV") == 1
    if (not result["repeat_directory_has_one_target"] or
            tuple(result["repeat_screen_rgb"]) != (0, 0, 255) or
            flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != before):
        raise RuntimeError("later key stimulus changed list or persistent data")
    result["general_sdk_write_var_available"] = False
    result["app_exit_or_relaunch_proven"] = False
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
