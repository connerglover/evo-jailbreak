"""Isolate the OS RAM AppVar allocation and assignment blocker in the emulator."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import struct
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from package_resident_bundle_transfer import load_client
from probe_evop_runner import boot
from validate_archive_wrap import run
import validate_evop_runner_read_var_capacity as v8
import validate_evop_v2_write_var as v2

DATA_TYPE_ERROR_SHA = "de06849f06eb7ad5da6bae8c16b4f8e41ebe443a939c7e3861cdc50fc2b4dcdb"

PROGRAM = r'''
#include "evo_program_v2_appvar.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    if (event && event[0])
        evo_fill_rect(api, 0, 0, api->width, api->height, 0xffe0u);
    if (evo_key_token(event) == 0xe004u) {
        if (*(volatile uint32_t *)0x00451020u != 0x460cb51cu ||
                *(volatile uint32_t *)0x0044c088u != 0x47f0e92du)
            return EVO_PROGRAM_UNAVAILABLE;
        uint32_t (*allocate)(uint32_t, uint32_t) =
            (uint32_t (*)(uint32_t, uint32_t))0x00451021u;
        uint32_t slot = allocate(10u, 496u);
        volatile uint32_t *probe = (volatile uint32_t *)0x20164500u;
        probe[0] = slot;
        if (slot >= 0x20100004u && slot < 0x2017fff8u && !(slot & 3u)) {
            probe[1] = *(volatile uint32_t *)(uintptr_t)slot;
            probe[2] = *(volatile uint32_t *)(uintptr_t)(slot + 4u);
        }
        if (slot < 0x20100004u || slot > 0x2017ff80u || (slot & 3u)) {
            evo_fill_rect(api, 0, 0, api->width, api->height, 0xf800u);
            return EVO_PROGRAM_CONTINUE;
        }
        uint32_t body = *(volatile uint32_t *)(uintptr_t)slot;
        if (body < 0x20100000u || body > 0x2017fe00u ||
                (body & 3u)) {
            evo_fill_rect(api, 0, 0, api->width, api->height, 0xf800u);
            return EVO_PROGRAM_CONTINUE;
        }
        volatile uint8_t *raw = (volatile uint8_t *)(uintptr_t)body;
        for (uint32_t at = 0; at < 496u; ++at) raw[at] = 0u;
        raw[0] = 8u; raw[1] = 'E'; raw[2] = 'Z'; raw[3] = 'D';
        raw[4] = 1u;
        raw[8] = 0xe8u; raw[9] = 1u;
        raw[12] = 24u;
        raw[16] = 0xd0u; raw[17] = 1u;
        raw[29] = 2u;
        /* BEFORE_ASSIGN */
        uint16_t name[8] = {
            0xe804u, 0x007au, 0xe803u, 0x0063u,
            0xe812u, 0x0061u, 0x0076u, 0x0065u
        };
        int32_t (*assign)(const uint16_t *, uint32_t, uint32_t) =
            (int32_t (*)(const uint16_t *, uint32_t, uint32_t))0x0044c089u;
        probe[3] = 0x45564152u;
        probe[4] = 0xffffffffu;
        int32_t assigned = assign(name, slot, 0u);
        probe[4] = (uint32_t)assigned;
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      assigned < 0 ? 0xf800u : 0x07e0u);
    }
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> None:
    kind = int(os.environ.get("EVO_APPVAR_ALLOC_KIND", "10"))
    if kind not in (8, 10):
        raise ValueError("EVO_APPVAR_ALLOC_KIND must be 8 or 10")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-v2-appvar-create-slot-", dir=ROOT / ".build"))
    runner, runner_meta = v2.build_runner(output)
    prior = v8.RECORD_BYTES
    try:
        v8.RECORD_BYTES = v2.RECORD_BYTES
        flash, layout = v8.build_flash(output, runner)
    finally:
        v8.RECORD_BYTES = prior
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    client = load_client()
    cases = {}
    for label, early in (("allocation", True), ("assignment", False)):
        case_flash = output / f"{label}.flash"
        shutil.copyfile(flash, case_flash)
        source = output / f"{label}.c"
        source.write_text(PROGRAM.replace("allocate(10u, 496u)",
                                          f"allocate({kind}u, 496u)").replace(
            "        /* BEFORE_ASSIGN */",
            "        evo_fill_rect(api, 0, 0, api->width, api->height, 0x07e0u);\n"
            "        return EVO_PROGRAM_CONTINUE;" if early else ""),
            encoding="ascii")
        carrier = output / f"{label}.py"
        build_program(source, output / f"{label}.evop", carrier, linked=True)
        run(output / f"{label}-send.txt", str(sender), str(bundle),
            str(case_flash), str(carrier), "AVCREA",
            str(output / f"{label}-send.state"), "--archive")
        before = case_flash.read_bytes()
        (output / f"{label}-before.flash").write_bytes(before)
        home = boot(output, f"{label}-home", cli, bundle, case_flash)
        opened = v2.step(output, f"{label}-open", cli, bundle, case_flash,
                         home, "down down down down enter wait=300",
                         (255, 255, 0))
        if early:
            state = v2.step(output, f"{label}-result", cli, bundle,
                            case_flash, opened, "up wait=300", (0, 255, 0))
        else:
            state = output / f"{label}-result.state"
            report = run(output / f"{label}-result.txt", str(cli), "run",
                         str(bundle), "--flash-file", str(case_flash),
                         "--load-state", str(opened), "--keys", "up wait=300",
                         "--max-cycles", "1200000000", "--save-state",
                         str(state), "--screenshot",
                         str(output / f"{label}-result.png"))
            if "resets: 0 " not in report:
                raise RuntimeError("assignment attempt reset guest")
        listing = output / f"{label}-directory.cbor"
        run(output / f"{label}-directory.txt", str(cli), "run", str(bundle),
            "--flash-file", str(case_flash), "--load-state", str(state),
            "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
            "--usb-out", str(listing))
        matches = [row for row in client.cbor_loads(listing.read_bytes())["data"] if
                   client.directory_display_name(row) == "EzDcSave"]
        current = case_flash.read_bytes()
        if matches or current[16 + 0x680000:16 + 0x1000000] != \
                before[16 + 0x680000:16 + 0x1000000] or \
                current[16 + 0x380000:16 + 0x680000] != signed:
            changed = [i for i, (a, b) in enumerate(zip(before, current)) if a != b]
            raise RuntimeError(f"{label}: variable count {len(matches)}; flash differences "
                               f"{changed[:12]}")
        ram = output / f"{label}-ram.bin"
        run(output / f"{label}-ram.txt",
            str(ROOT / "target/release/emu_dump_ram.exe"), str(case_flash),
            str(state), str(ram))
        data = ram.read_bytes()
        word = lambda address: struct.unpack_from("<I", data,
                                                   address - 0x20000000)[0]
        cases[label] = {"screen_sha256": v2.digest(
            (output / f"{label}-result.png").read_bytes()),
                        "slot": hex(word(0x20164500)),
                        "body": hex(word(0x20164504)),
                        "reached_assign": word(0x2016450c) == 0x45564152,
                        "assign_returned": None if early else
                        word(0x20164510) != 0xffffffff}
    if cases["allocation"]["reached_assign"] or \
            not cases["assignment"]["reached_assign"] or \
            cases["assignment"]["assign_returned"] or \
            cases["assignment"]["screen_sha256"] != DATA_TYPE_ERROR_SHA:
        raise RuntimeError("assignment boundary evidence differs")
    result = {**layout, **runner_meta, "allocation_kind": kind, "cases": cases,
              "no_archive_or_signed_changes": True,
              "status": "OS assignment route opens Data Type error; no AppVar created",
              "scope": "disposable emulator only",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
