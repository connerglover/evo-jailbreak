"""Emulator-only lifecycle control: exit in the callback that creates a list."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from package_resident_bundle_transfer import load_client
import probe_evop_ram_temp_create as base
from probe_saved_registers import read_saved
from validate_archive_wrap import HOME_SHA256, run


def main() -> dict:
    fixture = base.SOURCE_FLASH.read_bytes()
    if hashlib.sha256(fixture).hexdigest() != base.SOURCE_SHA256:
        raise RuntimeError("pinned flash fixture changed")
    source = base.PROBE
    guard = "if (event && event[0]) {"
    if source.count(guard) != 1:
        raise RuntimeError("source launch guard changed")
    source = source.replace(guard, "if (evo_key_token(event) == 0xe004u) {")
    marker = "result == 2 ? 0x001fu : 0xf800u);"
    if source.count(marker) != 1:
        raise RuntimeError("source result marker changed")
    source = source.replace(marker, marker + "\n        if (result == 1) return EVO_PROGRAM_EXIT;")

    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-ram-create-exit-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(fixture)
    c_file, carrier = output / "exit.c", output / "LEXIT.py"
    c_file.write_text(source, encoding="ascii")
    build(c_file, output / "LEXIT.evop", carrier, linked=True)
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "LEXIT", str(output / "sent.state"), "--archive")
    persistent = flash.read_bytes()[16 + 0x380000:16 + 0x1000000]

    after_create = output / "after-create.state"
    screen = output / "after-create.png"
    created = run(output / "create.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(flash), "--load-state", str(output / "sent.state"),
                  "--keys", base.LAUNCH_KEYS + " up wait=300",
                  "--max-cycles", "1200000000", "--save-state", str(after_create),
                  "--screenshot", str(screen))
    created_rgb = Image.open(screen).convert("RGB").getpixel((100, 100))
    directory = output / "directory.cbor"
    query = run(output / "directory.txt", str(cli), "run", str(bundle),
                "--flash-file", str(flash), "--load-state", str(after_create),
                "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
                "--usb-out", str(directory))
    client = load_client()
    rows = client.cbor_loads(directory.read_bytes())["data"]
    matches = [row for row in rows if client.directory_display_name(row) == "EVSAV"]
    export_match = False
    if len(matches) == 1:
        native = output / "EVSAV.cbor"
        run(output / "export.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(after_create),
            "--usb-get", "hh01/xfr/" + client.variable_resource_name(matches[0]),
            "--usb-out", str(native))
        export_match = (client.cbor_loads(native.read_bytes())["data"] ==
                        client.cbor_loads(base.EXPECTED_FILE.read_bytes()[:-2])["data"])

    relaunch = output / "relaunch.state"
    relaunch_png = output / "relaunch.png"
    launched = run(output / "relaunch.txt", str(cli), "run", str(bundle),
                   "--flash-file", str(flash), "--load-state", str(after_create),
                   "--keys", "down down down down enter wait=300",
                   "--max-cycles", "1200000000", "--save-state", str(relaunch),
                   "--screenshot", str(relaunch_png))
    second_active = output / "second-active.state"
    second_screen = output / "second-active.png"
    second = run(output / "second-active.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(relaunch),
                 "--keys", "up wait=300", "--max-cycles", "400000000",
                 "--save-state", str(second_active),
                 "--screenshot", str(second_screen))
    second_key = output / "second-key-break.state"
    second_key_report = run(output / "second-key-break.txt", str(cli), "run", str(bundle),
                            "--flash-file", str(flash), "--load-state", str(second_active),
                            "--keys", "yequ wait=300", "--break", "0x20173000",
                            "--max-cycles", "400000000", "--save-state", str(second_key))
    key_reached = "stop: breakpoint pc=0x20173000" in second_key_report
    key_token = read_saved(cli, bundle, flash, second_key)["registers"]["r9"] if key_reached else None
    second_home = output / "second-home.state"
    second_home_screen = output / "second-home.png"
    second_exit = run(output / "second-exit.txt", str(cli), "run", str(bundle),
                      "--flash-file", str(flash), "--load-state", str(second_active),
                      "--keys", "yequ wait=300", "--max-cycles", "400000000",
                      "--save-state", str(second_home), "--screenshot", str(second_home_screen))
    second_directory = output / "second-directory.cbor"
    run(output / "second-directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(second_home),
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(second_directory))
    second_rows = client.cbor_loads(second_directory.read_bytes())["data"]
    second_matches = [row for row in second_rows if client.directory_display_name(row) == "EVSAV"]
    second_export_match = False
    if len(second_matches) == 1:
        second_native = output / "EVSAV-after-relaunch.cbor"
        run(output / "second-export.txt", str(cli), "run", str(bundle),
            "--flash-file", str(flash), "--load-state", str(second_home),
            "--usb-get", "hh01/xfr/" + client.variable_resource_name(second_matches[0]),
            "--usb-out", str(second_native))
        second_export_match = (client.cbor_loads(second_native.read_bytes())["data"] ==
                               client.cbor_loads(base.EXPECTED_FILE.read_bytes()[:-2])["data"])
    created_sha = hashlib.sha256(screen.read_bytes()).hexdigest()
    second_sha = hashlib.sha256(second_screen.read_bytes()).hexdigest()
    second_home_sha = hashlib.sha256(second_home_screen.read_bytes()).hexdigest()
    result = {
        "create_no_reset": "resets: 0 " in created,
        "create_screen_rgb": created_rgb,
        "create_screen_sha256": created_sha,
        "directory_read_ok": "usb: hh01/inf/res?name=directory&gotohome=1" in query,
        "directory_evsav_count": len(matches),
        "export_matches_stock": export_match,
        "relaunch_no_reset": "resets: 0 " in launched,
        "relaunch_image_sha256": hashlib.sha256(relaunch_png.read_bytes()).hexdigest(),
        "second_active_no_reset": "resets: 0 " in second,
        "second_active_screen_sha256": second_sha,
        "second_y_key_no_reset": "resets: 0 " in second_key_report,
        "second_y_key_reached_evop_entry": key_reached,
        "second_y_key_token": key_token,
        "second_exit_no_reset": "resets: 0 " in second_exit,
        "second_home_image_sha256": second_home_sha,
        "second_directory_evsav_count": len(second_matches),
        "second_export_matches_stock": second_export_match,
        "protected_flash_unchanged": flash.read_bytes()[16 + 0x380000:16 + 0x1000000] == persistent,
        "scope": "disposable emulator; no physical calculator access",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if not all((result["create_no_reset"], created_sha == HOME_SHA256,
                result["directory_read_ok"],
                result["directory_evsav_count"] == 1, result["export_matches_stock"],
                result["relaunch_no_reset"],
                result["second_active_no_reset"],
                Image.open(second_screen).convert("RGB").getpixel((100, 100)) == (0, 0, 255),
                result["second_y_key_no_reset"], key_reached,
                key_token == "0x0000e0c8", result["second_exit_no_reset"],
                second_home_sha == HOME_SHA256,
                len(second_matches) == 1, second_export_match,
                result["protected_flash_unchanged"])):
        raise RuntimeError("same-callback exit lifecycle failed")
    return result


if __name__ == "__main__":
    main()
