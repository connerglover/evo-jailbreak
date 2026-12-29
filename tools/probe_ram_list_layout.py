"""Inspect a Python-created RAM list in disposable stock emulator memory."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import tempfile

from analyze_ram_variable_table import analyze
from audit_launcher_registry import ROOT, audit
from package_resident_bundle_transfer import load_client
from probe_evop_ram_variable import hits, read_region
from validate_archive_wrap import KEYS, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--values", default="11,22,33",
                        help="comma-separated integers for the stock RAM list")
    args = parser.parse_args()
    values = [int(item) for item in args.values.split(",")]
    if not 1 <= len(values) <= 8 or any(not 0 <= value <= 999 for value in values):
        parser.error("provide 1..8 integers from 0 to 999")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="ram-list-layout-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(flash))
    before = flash.read_bytes()
    program = output / "MKLIST.py"
    program.write_text("from ti_system import store_list\n" +
                       f"store_list('EVLST',{values!r})\n" +
                       "print('LISTOK')\n", encoding="ascii")
    state = output / "program.state"
    run(output / "transfer.txt", str(sender), str(bundle), str(flash),
        str(program), "MKLIST", str(state))
    screen = output / "result.png"
    result_state = output / "result.state"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(state),
                 "--keys", KEYS, "--max-cycles", "800000000",
                 "--save-state", str(result_state), "--screenshot", str(screen))
    ram = read_region(flash, result_state)
    tokens = b"".join(struct.pack("<H", 0xe800 + ord(ch) - ord("A"))
                      for ch in "EVLST")
    token_hits = hits(ram, tokens)
    table = analyze(flash, result_state)
    if ("resets: 0 " not in report or not token_hits or
            not any(item["name"] == "EVLST" and
                    item["kind_word"] == "0x00000611"
                    for item in table["named_objects"])):
        raise RuntimeError("stock RAM list was not created in the live table")
    client = load_client()
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(result_state),
        "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
        "--usb-out", str(directory))
    matches = [item for item in client.cbor_loads(directory.read_bytes())["data"]
               if item.get("type") == 1 and
               client.directory_display_name(item) == "EVLST"]
    if len(matches) != 1:
        raise RuntimeError("stock directory did not expose one EVLST list")
    native_cbor = output / "EVLST.cbor"
    run(output / "export.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(result_state),
        "--usb-get", "hh01/xfr/" + client.variable_resource_name(matches[0]),
        "--usb-out", str(native_cbor))
    exported = native_cbor.read_bytes()
    item = client.cbor_loads(exported)
    exported_name = item["metaData"].get("name", b"")
    token_name = matches[0]["tokName"]
    if (item["metaData"].get("type") != 1 or
            item["metaData"].get("flags") != 0 or
            not exported_name.startswith(token_name) or
            any(exported_name[len(token_name):])):
        raise RuntimeError("stock RAM list export metadata differs")
    native_file = output / "EVLST.8xl2"
    native_file.write_bytes(exported + client.evo_checksum(exported).to_bytes(2, "big"))
    summary = {"values": values, "guest_no_reset": True,
               "screen_sha256": hashlib.sha256(screen.read_bytes()).hexdigest(),
               "screen": str(screen), "token_hits": token_hits,
               "ascii_hits": hits(ram, b"EVLST"),
               "table": table,
               "native_export": str(native_file),
               "native_data_bytes": len(item["data"]),
               "native_export_sha256": hashlib.sha256(native_file.read_bytes()).hexdigest(),
               "archive_unchanged": flash.read_bytes()[16 + 0x680000:16 + 0x1000000] ==
                                    before[16 + 0x680000:16 + 0x1000000],
               "signed_images_unchanged":
                   flash.read_bytes()[16 + 0x380000:16 + 0x680000] ==
                   before[16 + 0x380000:16 + 0x680000],
               "scope": "disposable stock emulator RAM; no calculator access",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
