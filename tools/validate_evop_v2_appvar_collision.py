"""Prove the v2 AppVar callback refuses a same-name active Archive record."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

import cbor2

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from package_resident_bundle_transfer import load_client
from probe_evop_runner import boot, launch
from validate_archive_wrap import HOME_SHA256, run
import validate_evop_runner_read_var_capacity as v8
import validate_evop_v2_appvar_byte as appvar
import validate_evop_v2_write_var as v2


PROGRAM = r'''
#include "evo_program_v2_appvar.h"
int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v2)) return EVO_PROGRAM_BAD_ARGUMENT;
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    if (event && event[0])
        evo_fill_rect(api, 0, 0, api->width, api->height, 0xffe0u);
    if (evo_key_token(event) == 0xe005u) {
        const uint8_t pair[2] = {0u, 0x5au};
        int32_t result = evo_write_appvar_byte200(api, "EzDcSave", pair);
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      result == 1 ? 0x001fu :
                      result == EVO_PROGRAM_UNAVAILABLE ? 0x07e0u : 0xf800u);
    }
    return EVO_PROGRAM_CONTINUE;
}
'''


def native_var(output: Path, label: str, cli: Path, bundle: Path,
               flash: Path, state: Path | None, archived: bool) -> bytes:
    client = load_client()
    args = [str(cli), "run", str(bundle), "--flash-file", str(flash)]
    if state is not None:
        args += ["--load-state", str(state)]
    directory = output / f"{label}-directory.cbor"
    run(output / f"{label}-directory.txt", *args,
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(directory))
    rows = client.cbor_loads(directory.read_bytes())["data"]
    found = [row for row in rows if
             client.directory_display_name(row) == "EzDcSave" and
             row["type"] == 8 and row["mem"] is archived]
    if len(found) != 1:
        raise RuntimeError(f"{label}: expected one {'Archive' if archived else 'RAM'} AppVar")
    native = output / f"{label}.cbor"
    run(output / f"{label}-export.txt", *args,
        "--usb-get", "hh01/xfr/" + client.variable_resource_name(found[0]),
        "--usb-out", str(native))
    actual = client.cbor_loads(native.read_bytes())
    if actual["metaData"]["type"] != 8 or len(actual["data"]) != 492:
        raise RuntimeError(f"{label}: native AppVar export differs")
    return actual["data"]


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    transfer = ROOT / "target/release/emu_ram_appvar_transfer.exe"
    reactivate = ROOT / "target/release/emu_reactivate_appvar_collision.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-v2-appvar-collision-", dir=ROOT / ".build"))
    helper = appvar.APPVAR_HELPER + v2.WRITE_HELPER.replace(
        "    uintptr_t n = (uintptr_t)name, p = (uintptr_t)data;",
        "    if (type_id == EVO_RAM_VAR_APPVAR)\n"
        "        return runner_write_appvar_byte200(name, type_id, data, size, operation);\n"
        "    uintptr_t n = (uintptr_t)name, p = (uintptr_t)data;")
    runner, runner_meta = v2.build_runner(output, write_helper=helper,
                                           capabilities=appvar.CAPABILITIES)
    old_size = v8.RECORD_BYTES
    try:
        v8.RECORD_BYTES = v2.RECORD_BYTES
        flash, layout = v8.build_flash(output, runner)
    finally:
        v8.RECORD_BYTES = old_size
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    source = output / "collision-probe.c"
    source.write_text(PROGRAM, encoding="ascii")
    carrier = output / "CVPROB.py"
    build_program(source, output / "CVPROB.evop", carrier, linked=True)
    run(output / "send-probe.txt", str(sender), str(bundle), str(flash),
        str(carrier), "CVPROB", str(output / "probe.state"), "--archive")
    native = appvar.appvar_fixture(output)
    archived = output / "EzDcSave-archive.8xv2"
    payload = cbor2.loads(native.read_bytes())
    payload["metaData"]["flags"] = 1
    archived.write_bytes(cbor2.dumps(payload))
    run(output / "send-archive.txt", str(sender), str(bundle), str(flash),
        str(archived), "EzDcSave", str(output / "archive.state"), "--native-file")
    archived_data = native_var(output, "original-archive", cli, bundle,
                               flash, None, True)
    if archived_data != payload["data"]:
        raise RuntimeError("OS-created Archive AppVar data differs")
    run(output / "send-ram.txt", str(transfer), str(bundle), str(flash),
        str(native), str(output / "ram.state"), str(output / "archive.state"))
    retired = [item for item in entries(flash.read_bytes()) if
               item.type_id == 10 and item.length == 500 and item.status == 0]
    if len(retired) != 1:
        raise RuntimeError("ordinary RAM transfer did not retire the OS Archive copy")
    original_ram = native_var(output, "original-ram", cli, bundle,
                              flash, output / "ram.state", False)
    if original_ram != payload["data"]:
        raise RuntimeError("RAM AppVar differs before collision")
    control_flash = output / "control.flash"
    shutil.copyfile(flash, control_flash)
    opened = v2.step(output, "control-open", cli, bundle, control_flash,
                     output / "ram.state", "on down down down down enter wait=300",
                     (255, 255, 0))
    control = v2.step(output, "control-write", cli, bundle, control_flash,
                      opened, "down wait=300", (0, 0, 255))
    control_data = native_var(output, "control-ram", cli, bundle,
                              control_flash, control, False)
    if control_data[200] != 0x5a or control_data[:200] != original_ram[:200] or \
            control_data[201:] != original_ram[201:]:
        raise RuntimeError("no-collision control did not update only byte 200")
    if control_flash.read_bytes() != flash.read_bytes():
        raise RuntimeError("no-collision guest changed Archive flash")
    old_flash = flash.read_bytes()
    run(output / "reactivate.txt", str(reactivate), str(flash),
        str(output / "ram.state"), hex(retired[0].header),
        str(output / "collision.state"))
    new_flash = flash.read_bytes()
    status_at = 16 + retired[0].header + 4
    if (len(old_flash) != len(new_flash) or old_flash[status_at] != 0 or
            new_flash[status_at] != 255 or
            old_flash[:status_at] != new_flash[:status_at] or
            old_flash[status_at + 1:] != new_flash[status_at + 1:]):
        raise RuntimeError("reactivation changed more than one status byte")
    active = [item for item in entries(new_flash) if
              item.type_id == 10 and item.length == 500 and item.status == 255]
    if len(active) != 1 or active[0].header != retired[0].header:
        raise RuntimeError("same-name Archive AppVar is not active")
    if native_var(output, "cold-archive", cli, bundle, flash, None, True) != archived_data:
        raise RuntimeError("cold OS export of active Archive AppVar differs")
    if native_var(output, "collision-ram-before", cli, bundle, flash,
                  output / "collision.state", False) != original_ram:
        raise RuntimeError("RAM AppVar changed during host reactivation")
    collision_before = flash.read_bytes()
    opened = v2.step(output, "collision-open", cli, bundle, flash,
                     output / "collision.state",
                     "on down down down down enter wait=300", (255, 255, 0))
    refused = v2.step(output, "collision-refused", cli, bundle, flash,
                      opened, "down wait=300", (0, 255, 0))
    if native_var(output, "collision-ram-after", cli, bundle, flash,
                  refused, False) != original_ram:
        raise RuntimeError("collision callback changed RAM AppVar")
    if flash.read_bytes() != collision_before:
        raise RuntimeError("collision callback changed Archive flash")
    if flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed:
        raise RuntimeError("collision fixture changed signed OS images")
    home = v2.step(output, "collision-exit", cli, bundle, flash,
                   refused, "yequ wait=300", screen_sha=HOME_SHA256)
    legacy = output / "COLTOG.py"
    build_program(ROOT / "sdk/examples/color_toggle.c",
                  output / "COLTOG.evop", legacy)
    run(output / "send-legacy.txt", str(sender), str(bundle), str(flash),
        str(legacy), "COLTOG", str(output / "legacy.state"), "--archive")
    legacy_home = boot(output, "legacy-home", cli, bundle, flash)
    screen = launch(output, "legacy-open", cli, bundle, flash,
                    legacy_home, "down down down down enter wait=300")
    if (screen.getpixel((10, 10)) != (0, 0, 165) or
            screen.getpixel((150, 80)) != (0, 255, 255)):
        raise RuntimeError("v1 Color Toggle no longer opens")
    launch(output, "legacy-exit", cli, bundle, flash,
           output / "legacy-open.state", "yequ wait=300")
    if v2.digest((output / "legacy-exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("v1 Color Toggle no longer exits")
    result = {**layout, **runner_meta,
              "ordinary_policy1_retires_archive_copy": True,
              "no_collision_updates_only_byte200": True,
              "os_created_archive_appvar_cold_exported": True,
              "collision_fixture_host_reactivated_one_status_byte": True,
              "active_archive_collision_refused": True,
              "collision_preserved_ram_archive_signed": True,
              "v1_color_toggle_open_and_exit": True,
              "scope": "disposable emulator; host-synthesized duplicate is not OS-normal",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
