"""Emulator-only experiment: guarded in-place edit of an OS-owned RAM list.

This is deliberately not an SDK write API. It tests whether the OS directory
and native export observe token edits to an existing, fixed-size list body.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT, audit
from archive_checkpoint_scan import entries
from build_evo_program import build
from package_resident_bundle_transfer import load_client
from probe_evop_runner import launch
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/dynamic-gc-one-reset-2yw0a9nk/working.flash"
SOURCE_SHA256 = "dd431b92fa06dc04079562c127247494c19f843aeb3720279aa295ec18e5cbc5"
RUNNER_SHA256 = "d85c0aa263ac51e35ffa1ddd29db67601c21fd77e661886decbf9cdac38369c7"
RUNNER_BYTES = 736
LIST_FILE = ROOT / ".build/ram-list-layout-xuzc_6o0/EVLST.8xl2"
LIST_SHA256 = "1ed446bbe23c5f6bb4d7258c5e924d99b995494b1c270812f3d74281ac796d75"
EXPECTED_FILE = ROOT / ".build/ram-list-layout-3_9odx09/EVLST.8xl2"
EXPECTED_SHA256 = "5cadacc3ec2428f8fc132a0d155ed0f4ce818dba5bebadd2aece244d632fd435"
WRONG_FILE = ROOT / ".build/ram-list-layout-t04k26qn/EVLST.8xl2"
WRONG_SHA256 = "34fcbc014ac968bf6ee0b7c55345cbd7219b1c17800c042a6606fa8e3b5054cb"
PROBE = r'''
#include "evo_program.h"

static const uint16_t updated[11] = {
    0xe5u, 66u, 1u, 31u, 55u, 1u, 31u, 44u, 1u, 31u, 0xd9u
};
static const uint16_t old_values[3] = {11u, 22u, 33u};
static const uint16_t new_values[3] = {44u, 55u, 66u};
static const uint16_t invalid_values[3] = {100u, 22u, 33u};

static int try_update(void) {
    uint16_t tokens[11], elements = 0;
    if (evo_ram_list_replace3_small("EVLST", invalid_values, new_values) !=
            EVO_PROGRAM_BAD_ARGUMENT) return 0;
    if (evo_ram_list_tokens("EVLST", tokens, 11u, &elements) != 11 ||
            elements != 3u) return 0;
    unsigned already = 1u;
    for (unsigned at = 0; at < 11u; ++at)
        already &= tokens[at] == updated[at];
    if (already) return 2;
    if (evo_ram_list_replace3_small("EVLST", old_values, new_values) != 3)
        return 0;
    if (evo_ram_list_tokens("EVLST", tokens, 11u, &elements) != 11 ||
            elements != 3u) return 0;
    for (unsigned at = 0; at < 11u; ++at)
        if (tokens[at] != updated[at]) return 0;
    return 1;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0])
        {
            int result = try_update();
            evo_fill_rect(api, 0, 0, api->width, api->height,
                          result == 1 ? 0x07e0u :
                          result == 2 ? 0x001fu : 0xf800u);
        }
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> None:
    fixture = SOURCE_FLASH.read_bytes()
    if hashlib.sha256(fixture).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("v5 fixture changed")
    records = [item for item in entries(fixture)
               if item.name == "GCFIXC" and item.status == 255]
    if len(records) != 1 or hashlib.sha256(
            fixture[16 + records[0].data + 3072:
                    16 + records[0].data + 3072 + RUNNER_BYTES]).hexdigest() != RUNNER_SHA256:
        raise RuntimeError("v5 relocated runner slot changed")
    for path, digest in ((LIST_FILE, LIST_SHA256),
                         (EXPECTED_FILE, EXPECTED_SHA256),
                         (WRONG_FILE, WRONG_SHA256)):
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"stock list fixture changed: {path}")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-ram-inplace-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(fixture)
    source = output / "probe.c"
    source.write_text(PROBE, encoding="ascii")
    carrier = output / "LUPDATE.py"
    build(source, output / "LUPDATE.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "LUPDATE", str(output / "probe.state"), "--archive")
    persistent = flash.read_bytes()[16 + 0x380000:16 + 0x1000000]
    absent = launch(output, "absent", cli, bundle, flash, output / "probe.state",
                    "on wait=300 down down down down enter wait=300")
    if absent.getpixel((100, 100)) != (255, 0, 0) or flash.read_bytes()[
            16 + 0x380000:16 + 0x1000000] != persistent:
        raise RuntimeError("missing-list negative control failed")
    run(output / "send-already-list.txt", str(sender), str(bundle), str(flash),
        str(EXPECTED_FILE), "EVLST", str(output / "wrong-list.state"),
        "--ram-list-file")
    already = launch(output, "already-list", cli, bundle, flash,
                   output / "wrong-list.state",
                   "on wait=300 down down down down enter wait=300")
    if already.getpixel((100, 100)) != (0, 0, 255) or flash.read_bytes()[
            16 + 0x380000:16 + 0x1000000] != persistent:
        raise RuntimeError("already-updated list idempotence control failed")
    run(output / "send-wrong-list.txt", str(sender), str(bundle), str(flash),
        str(WRONG_FILE), "EVLST", str(output / "unexpected-list.state"),
        "--ram-list-file")
    wrong = launch(output, "unexpected-list", cli, bundle, flash,
                   output / "unexpected-list.state",
                   "on wait=300 down down down down enter wait=300")
    if wrong.getpixel((100, 100)) != (255, 0, 0) or flash.read_bytes()[
            16 + 0x380000:16 + 0x1000000] != persistent:
        raise RuntimeError("unexpected-list negative control failed")
    run(output / "send-list.txt", str(sender), str(bundle), str(flash),
        str(LIST_FILE), "EVLST", str(output / "list.state"), "--ram-list-file")
    green = launch(output, "update", cli, bundle, flash, output / "list.state",
                   "on wait=300 down down down down enter wait=300")
    result = {"scope": "disposable v5 OS 7.1.0.4421 emulator only",
              "fixture_sha256": SOURCE_SHA256,
              "missing_list_refused": True,
              "already_updated_list_idempotent": True,
              "unexpected_list_refused": True,
              "update_screen_rgb": green.getpixel((100, 100)),
              "archive_and_signed_unchanged": flash.read_bytes()[
                  16 + 0x380000:16 + 0x1000000] == persistent,
              "evidence_dir": str(output)}
    if not result["archive_and_signed_unchanged"]:
        raise RuntimeError("persistent flash changed")
    if tuple(result["update_screen_rgb"]) != (0, 0, 255):
        raise RuntimeError("completed in-place update did not stay idempotent")
    launch(output, "exited", cli, bundle, flash, output / "update.state",
           "yequ wait=300")
    client = load_client()
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(output / "exited.state"),
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(directory))
    rows = client.cbor_loads(directory.read_bytes())["data"]
    matches = [row for row in rows if row.get("type") == 1 and
               client.directory_display_name(row) == "EVLST"]
    result["directory_has_one_list"] = len(matches) == 1
    if len(matches) == 1:
        native = output / "EVLST.cbor"
        run(output / "export.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(output / "exited.state"),
            "--usb-get", "hh01/xfr/" + client.variable_resource_name(matches[0]),
            "--usb-out", str(native))
        result["export_data_hex"] = client.cbor_loads(native.read_bytes())["data"].hex()
        result["expected_data_hex"] = client.cbor_loads(
            EXPECTED_FILE.read_bytes()[:-2])["data"].hex()
        result["directory_export_matches_stock_updated_list"] = (
            result["export_data_hex"] == result["expected_data_hex"])
    if not result.get("directory_export_matches_stock_updated_list"):
        raise RuntimeError("post-exit OS directory/export did not preserve edit")
    result["sdk_write_var_available"] = False
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
