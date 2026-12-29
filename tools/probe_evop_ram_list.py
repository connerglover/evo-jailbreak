"""Test the bounded RAM-list token reader from a guest EVOP program."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from package_resident_bundle_transfer import load_client
from probe_evop_runner import boot, launch
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"
PROBE = r'''
#include "evo_program.h"

static int list_matches(void) {
    uint16_t tokens[16];
    uint16_t elements = 0;
    uint16_t small = 0x5a5au;
    int32_t count = evo_ram_list_tokens("EVLST", 0, 0, &elements);
    if (count != 11 || elements != 3u ||
            evo_ram_list_tokens("EVLST", tokens, 11u, &elements) != 11 ||
            elements != 3u ||
            evo_ram_list_tokens("EVLST", &small, 1u, 0) !=
                EVO_PROGRAM_BAD_ARGUMENT || small != 0x5a5au ||
            evo_ram_list_tokens("EVMOD", tokens, 16u, 0) !=
                EVO_PROGRAM_UNAVAILABLE ||
            evo_ram_list_tokens("EVBAD", tokens, 16u, 0) !=
                EVO_PROGRAM_UNAVAILABLE ||
            evo_ram_list_tokens("MISSING", tokens, 16u, 0) !=
                EVO_PROGRAM_BAD_ARGUMENT ||
            evo_ram_list_tokens("evlst", tokens, 16u, 0) !=
                EVO_PROGRAM_BAD_ARGUMENT) return 0;
    const uint16_t expected[11] = {
        0xe5u, 33u, 1u, 0x1fu, 22u, 1u, 0x1fu,
        11u, 1u, 0x1fu, 0xd9u
    };
    for (uint32_t at = 0; at < 11u; ++at)
        if (tokens[at] != expected[at]) return 0;
    return 1;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0])
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      list_matches() ? 0x07e0u : 0xf800u);
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list-file", type=Path,
                        help="OS-exported RAM EVLST.8xl2; generate one if omitted")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    if args.list_file is None:
        generated = subprocess.run(
            [sys.executable, str(ROOT / "tools/probe_ram_list_layout.py")],
            check=True, capture_output=True, text=True)
        stock = json.loads(generated.stdout)
        if not (stock["guest_no_reset"] and stock["archive_unchanged"] and
                stock["signed_images_unchanged"]):
            raise RuntimeError("stock list export changed persistent guest data")
        list_file = Path(stock["native_export"])
    else:
        stock = None
        list_file = args.list_file
    raw_list = list_file.read_bytes()
    client = load_client()
    if len(raw_list) < 4 or int.from_bytes(raw_list[-2:], "big") != client.evo_checksum(raw_list[:-2]):
        raise RuntimeError("RAM list wrapper checksum differs")
    item = client.cbor_loads(raw_list[:-2])
    if (item["metaData"].get("type") != 1 or
            item["metaData"].get("flags") != 0 or
            not item["metaData"].get("name", b"").startswith(
                bytes.fromhex("36e804e815e80be812e813e8")) or
            item["data"] != bytes.fromhex(
                "e500210001001f00160001001f000b0001001f00d900000000")):
        raise RuntimeError("RAM list is not the expected OS-created EVLST fixture")
    output = Path(tempfile.mkdtemp(prefix="evop-ram-list-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE_FLASH, flash)
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    source = output / "probe.c"
    source.write_text(PROBE, encoding="ascii")
    carrier = output / "LISTLOOK.py"
    build(source, output / "LISTLOOK.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "LISTLOOK", str(output / "probe.state"), "--archive")
    archived = output / "EVMOD.py"
    archived.write_text("VALUE = 42\n", encoding="ascii")
    run(output / "send-archive.txt", str(sender), str(bundle), str(flash),
        str(archived), "EVMOD", str(output / "archive.state"), "--archive")
    cold = boot(output, "cold", cli, bundle, flash)
    negative = launch(output, "negative", cli, bundle, flash, cold,
                      "down down down down enter wait=300")
    if negative.getpixel((100, 100)) != (255, 0, 0):
        raise RuntimeError("cold EVOP did not report absent RAM list")
    state = output / "list-sent.state"
    run(output / "send-ram.txt", str(sender), str(bundle), str(flash),
        str(list_file), "EVLST", str(state), "--ram-list-file")
    positive = launch(output, "positive", cli, bundle, flash, state,
                      "on wait=300 down down down down enter wait=300")
    if positive.getpixel((100, 100)) != (0, 255, 0):
        raise RuntimeError("EVOP did not read the live RAM list tokens")
    if flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed:
        raise RuntimeError("guest transfer changed signed images")
    summary = {"absent_ram_list": "red", "present_ram_list": "green",
               "token_count": 11, "elements": 3,
               "bounded_read_and_name_guards": True,
               "list_file_sha256": hashlib.sha256(raw_list).hexdigest(),
               "stock_export": stock["evidence_dir"] if stock else None,
               "signed_images_unchanged": True,
               "scope": "guest EVOP in disposable emulator; no hardware API yet",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
