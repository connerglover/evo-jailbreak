"""Import a host-packed matrix through FlowCE's original File menu in the Evo guest."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, ROOT, dump_state
from demo.flowce.validate_xip_archive_named import named_records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest

NATIVE_SENDER = ROOT.parent / "ti84evo-emu/target/release/send_native.exe"
RAM_START, RAM_END = 0x200f0000, 0x20145000
MAX_EDIT_BYTES = 8192
MATRIX_RESULT_PIXELS = "10ec564c37297118dab236af272f38a20853aefff1373467dd2aab0da7187603"
MATRIX_EVO_RESULT_PIXELS = "7d6869312bb03fc94627d298168e1105d8014927101b3713f056091125f96c87"
MATRIX_EVO_DECIMAL_RESULT_PIXELS = "b93fcceacf770bb24a961c3daa81dbb2a2573efa0d8cea989985617f69a6d357"
MATRIX_EVO_B_RESULT_PIXELS = "51cf85823b06bf70f885e8eed10da87833872251044a438c8abdd48be6f340a0"
MATRIX_NATIVE_OS_A_PIXELS = "bcd2bec81f01f6867e44ed411c67572a0d0962cec330e974560dfbb73ccc6374"
MATRIX_ALPHA_KEYS = {
    "A": "r2c6", "B": "r3c6", "C": "r4c6", "D": "r2c5", "E": "r3c5",
    "F": "r4c5", "G": "r5c5", "H": "r6c5", "I": "r2c4",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    parser.add_argument("--evo-resource", type=pathlib.Path,
                        help="convert an archived OS matrix CBOR resource")
    parser.add_argument("--native-os-flash", type=pathlib.Path,
                        help="use a guest OS flash with that matrix already archived")
    parser.add_argument("--older-evo-resource", type=pathlib.Path,
                        help="assert an older record remains beside the selected OS matrix")
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not all(startup.get(key) for key in ("xip_scan_trial", "owned_work_trial",
                                                "xip_reloc_trial")):
        raise RuntimeError("requires OS-owned XIP scanner guest run")
    if args.native_os_flash and (not args.evo_resource or
                                 not startup.get("os_matrix_trial")):
        raise RuntimeError("native OS matrix replay needs --evo-resource and OS matrix trial")
    if args.older_evo_resource and not args.native_os_flash:
        raise RuntimeError("older OS record check requires --native-os-flash")
    image = (run / "attempt-0.bin").read_bytes()
    archive = int(startup["archive_address"], 16)
    carrier = run / "FEF9010.8mp2"
    if args.evo_resource:
        sys.path.insert(0, str(ROOT / "tools"))
        from convert_evo_matrix import read_matrix
        matrix_name, matrix_values = read_matrix(args.evo_resource)
        if matrix_name == "A" and matrix_values == [[1., 2.], [3., 4.]]:
            expected_edit = "[[1,2],[3,4]]=>a"
            expected_result = "[[1,2],[3,4]]"
            evo_pixels = MATRIX_EVO_RESULT_PIXELS
        elif matrix_name == "A" and matrix_values == [[1.5, 0.], [0., 0.]]:
            expected_edit = "[[3/2,0],[0,0]]=>a"
            expected_result = "[[3/2,0],[0,0]]"
            evo_pixels = MATRIX_EVO_DECIMAL_RESULT_PIXELS
        elif matrix_name == "A" and matrix_values == [[-1.5, 0.], [0., 0.]] and args.native_os_flash:
            expected_edit = "[[-3/2,0],[0,0]]=>a"
            expected_result = "[[-3/2,0],[0,0]]"
            evo_pixels = None
        elif matrix_name == "A" and matrix_values == [[0., 0.], [0., 0.]] and args.native_os_flash:
            expected_edit = "[[0,0],[0,0]]=>a"
            expected_result = "[[0,0],[0,0]]"
            evo_pixels = None
        elif matrix_name == "B" and matrix_values == [[1., 2.], [3., 4.]]:
            expected_edit = "[[1,2],[3,4]]=>b"
            expected_result = "[[1,2],[3,4]]"
            evo_pixels = MATRIX_EVO_B_RESULT_PIXELS
        elif (args.native_os_flash and matrix_name in MATRIX_ALPHA_KEYS and
              all(value.is_integer() and -1000000 <= value <= 1000000
                  for row in matrix_values for value in row)):
            expected_result = "[" + ",".join(
                "[" + ",".join(str(int(value)) for value in row) + "]"
                for row in matrix_values) + "]"
            expected_edit = expected_result + "=>" + matrix_name.lower()
            if matrix_name == "E":
                # This pinned Giac mode evaluates the lowercase e target as undef.
                expected_result = "undef"
            evo_pixels = None
        else:
            raise RuntimeError("guest replay expects a checked Matrix A-I sample")
        if not args.native_os_flash:
            checked([sys.executable, str(ROOT / "tools/convert_evo_matrix.py"),
                     str(args.evo_resource), "--output", str(carrier)],
                    run / "matrix-pack.log")
    else:
        matrix_name = "A"
        source = run / "matrix-source.csv"
        source.write_text("1,2.5\n-3,4\n", encoding="ascii")
        checked([sys.executable, str(ROOT / "tools/pack_flowevo_matrix.py"),
                 str(source), "--name", "A", "--output", str(carrier)],
                run / "matrix-pack.log")
        matrix_values = [[1., 2.5], [-3., 4.]]
        expected_edit = "[[1,5/2],[-3,4]]=>a"
        expected_result = "[[1,5/2],[-3,4]]"
    flash = run / "matrix-verify.flash"
    if args.native_os_flash:
        import cbor2
        os_data = cbor2.loads(args.evo_resource.read_bytes())["data"]
        source_flash = args.native_os_flash.resolve()
        if source_flash.read_bytes().count(os_data) != 1:
            raise RuntimeError("guest OS matrix payload missing or ambiguous in source flash")
        older_data = (cbor2.loads(args.older_evo_resource.read_bytes())["data"]
                      if args.older_evo_resource else None)
        if older_data and (older_data == os_data or
                           source_flash.read_bytes().count(older_data) != 1):
            raise RuntimeError("older OS matrix payload missing or ambiguous")
        sys.path.insert(0, str(ROOT / "tools"))
        from pack_module import package
        mpy = (run / "GIACTXT.mpy").read_bytes()
        selected = None
        padding = 2
        for _ in range(2):
            candidate = run / f"matrix-align-pad-{padding}.8mp2"
            candidate.write_bytes(package("GIACTXT", mpy + bytes(padding) +
                                          image + bytes(32 - padding)))
            shutil.copyfile(source_flash, flash)
            trial_state = run / "matrix-module-sent.state"
            checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(candidate),
                     str(trial_state)], run / "matrix-module-send.log")
            content = flash.read_bytes()[16:]
            position = content.find(image)
            if position < 0 or content.find(image, position + 1) >= 0:
                raise RuntimeError("native image absent or ambiguous after guest USB")
            if position % 16 == 0:
                selected = candidate
                archive = position
                sent = trial_state
                break
            padding += (-position) % 16
        if selected is None:
            raise RuntimeError("no existing carrier aligns the XIP image after OS matrix")
    else:
        shutil.copyfile(run / "main-direct-third.flash", flash)
        sent = run / "matrix-module-sent.state"
        checked([str(NATIVE_SENDER), str(BUNDLE), str(flash), str(carrier), str(sent)],
                run / "matrix-module-send.log")
    record_name = f"MAT{matrix_name}"
    matrix_rows = len(matrix_values)
    matrix_columns = len(matrix_values[0])
    flat_values = [value for row in matrix_values for value in row]
    expected = (struct.pack("<4sBBBB", b"EVM1", matrix_rows, matrix_columns, 0, 0) +
                struct.pack("<" + "d" * len(flat_values), *flat_values))
    if not args.native_os_flash:
        records = [r for r in named_records(flash.read_bytes()) if r["filename"] == record_name]
        if (len(records) != 1 or records[0]["id"] != 901 or
                records[0]["generation"] != 1 or records[0]["data"] != expected):
            raise RuntimeError("guest USB did not install the CRC-valid matrix carrier")
    scanner_sent = run / "matrix-scanner-sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(run / "XIPSCAN.py"),
             "XIPSCAN", str(scanner_sent)], run / "matrix-scanner-send.log")
    installed = guest(run, "matrix-installed", flash, scanner_sent,
                      "on wait=300 right right right down down enter wait=300 enter wait=500",
                      800_000_000)
    launched = guest(run, "matrix-smartpad", flash, installed,
                     "on wait=300 enter wait=300 down down down right right enter wait=500",
                     900_000_000)
    if args.native_os_flash:
        # A freshly provisioned OS matrix flash has no FlowEVO session yet.
        launched = guest(run, "matrix-os-first-key", flash, launched,
                         "5 wait=500", 850_000_000)
    menu = guest(run, "matrix-file-menu", flash, launched,
                 "graph " + "down " * 6 + "enter wait=300", 750_000_000)
    prompt = guest(run, "matrix-import-prompt", flash, menu,
                   "down " * 8 + "enter wait=300", 850_000_000)
    imported = guest(run, "matrix-imported", flash, prompt,
                     MATRIX_ALPHA_KEYS[matrix_name] + " wait=500",
                     850_000_000)

    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    actual_data = int(startup["actual_data_base"], 16)
    linked_data = int(startup["linked_data_base"], 16)
    symbols = {}
    counter_names = ("evo_named_read_calls", "evo_named_last_id",
                     "evo_diagnostic_file_reads")
    if args.native_os_flash:
        counter_names += ("evo_os_matrix_dim_hits", "evo_os_matrix_element_hits")
    for name in (*counter_names, "_ZL9Edit_Line", "Line", "Last_Line"):
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing native symbol {name}")
        symbols[name] = actual_data + int(match[1], 16) - linked_data
    ram = dump_state(imported, flash, RAM_START, RAM_END, run / "matrix-import-ram.bin")
    pointer = struct.unpack_from("<I", ram, symbols["_ZL9Edit_Line"] - RAM_START)[0]
    edit_text = (ram[pointer - RAM_START:pointer - RAM_START + MAX_EDIT_BYTES].split(b"\0", 1)[0]
                 .decode("latin1") if RAM_START <= pointer < RAM_END else "")
    counters = {name: struct.unpack_from("<I", ram, symbols[name] - RAM_START)[0]
                for name in counter_names}
    native_read = (counters["evo_diagnostic_file_reads"] >= 1 and
                   counters["evo_named_last_id"] == 0 and
                   counters.get("evo_os_matrix_dim_hits", 0) >= 1 and
                   counters.get("evo_os_matrix_element_hits", 0) >= len(flat_values))
    private_read = (counters["evo_named_read_calls"] >= 1 and
                    counters["evo_named_last_id"] == 901)
    if (not (native_read if args.native_os_flash else private_read) or
            edit_text != expected_edit):
        raise RuntimeError(f"upstream matrix import did not use Archive: {counters}, {edit_text!r}")
    if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
        raise RuntimeError("matrix transfer changed the XIP executable")
    evaluated = guest(run, "matrix-evaluated", flash, imported,
                      "enter wait=500", 850_000_000)
    evaluated_ram = dump_state(evaluated, flash, RAM_START, RAM_END,
                               run / "matrix-evaluated-ram.bin")

    def u32(memory: bytes, address: int) -> int:
        if address < RAM_START or address + 4 > RAM_END:
            raise RuntimeError(f"matrix state pointer outside audited RAM: {address:#x}")
        return struct.unpack_from("<I", memory, address - RAM_START)[0]

    def current_edit(memory: bytes) -> str:
        address = u32(memory, symbols["_ZL9Edit_Line"])
        if not RAM_START <= address < RAM_END:
            return ""
        return memory[address - RAM_START:address - RAM_START + MAX_EDIT_BYTES].split(b"\0", 1)[0].decode("latin1")

    line_count = u32(evaluated_ram, symbols["Last_Line"])
    line_base = u32(evaluated_ram, symbols["Line"])
    if line_count < 2:
        raise RuntimeError("matrix evaluation did not append console history")
    lines = []
    for index in (line_count - 2, line_count - 1):
        pointer = u32(evaluated_ram, line_base + 16 * index)
        if not RAM_START <= pointer < RAM_END:
            raise RuntimeError("matrix history points outside audited RAM")
        lines.append(evaluated_ram[pointer - RAM_START:pointer - RAM_START + MAX_EDIT_BYTES]
                     .split(b"\0", 1)[0].decode("latin1"))
    if lines[0] != expected_edit or lines[1].replace(" ", "") != expected_result:
        raise RuntimeError(f"native Giac matrix history differs: {lines}")
    with Image.open(run / "archive-xip-matrix-evaluated.png") as screen:
        result_pixels = hashlib.sha256(screen.convert("RGB").tobytes()).hexdigest()
    expected_pixels = (MATRIX_NATIVE_OS_A_PIXELS if args.native_os_flash and
                       matrix_name == "A" and matrix_values == [[1., 2.], [3., 4.]]
                       else None if args.native_os_flash else
                       evo_pixels if args.evo_resource else MATRIX_RESULT_PIXELS)
    if expected_pixels and result_pixels != expected_pixels:
        raise RuntimeError(f"reviewed matrix result pixels changed: {result_pixels}")

    # A fresh emulator boot must still find the downloaded matrix carrier.
    fresh_flash = run / "matrix-fresh.flash"
    shutil.copyfile(flash, fresh_flash)
    flash = fresh_flash
    fresh_sent = run / "matrix-fresh-scanner-sent.state"
    checked([str(SENDER), str(BUNDLE), str(flash), str(run / "XIPSCAN.py"),
             "XIPSCAN", str(fresh_sent)], run / "matrix-fresh-scanner-send.log")
    fresh_installed = guest(run, "matrix-fresh-installed", flash, fresh_sent,
                            "on wait=300 right right right down down enter wait=300 enter wait=500",
                            800_000_000)
    fresh_launched = guest(run, "matrix-fresh-smartpad", flash, fresh_installed,
                           "on wait=300 enter wait=300 down down down right right enter wait=500",
                           900_000_000)
    fresh_menu = guest(run, "matrix-fresh-file-menu", flash, fresh_launched,
                       "graph " + "down " * 6 + "enter wait=300", 750_000_000)
    fresh_prompt = guest(run, "matrix-fresh-import-prompt", flash, fresh_menu,
                         "down " * 8 + "enter wait=300", 850_000_000)
    fresh_imported = guest(run, "matrix-fresh-imported", flash, fresh_prompt,
                           MATRIX_ALPHA_KEYS[matrix_name] + " wait=500",
                           850_000_000)
    fresh_ram = dump_state(fresh_imported, flash, RAM_START, RAM_END,
                           run / "matrix-fresh-import-ram.bin")
    fresh_edit = current_edit(fresh_ram)
    fresh_record = (flash.read_bytes().count(os_data) == 1 if args.native_os_flash
                    else any(r["filename"] == record_name and r["data"] == expected
                             for r in named_records(flash.read_bytes())))
    fresh_id = u32(fresh_ram, symbols["evo_named_last_id"])
    if (fresh_edit != edit_text or
            fresh_id != (0 if args.native_os_flash else 901) or
            not fresh_record):
        raise RuntimeError(f"fresh boot did not reimport Archive matrix: {fresh_edit!r}")

    # Boundary of the private interchange carrier, not a 99x99 UI import.
    max_payload = b""
    if not args.native_os_flash:
        max_source = run / "matrix-99x99.csv"
        max_source.write_text((",".join(["0"] * 99) + "\n") * 99, encoding="ascii")
        max_carrier = run / "FEF9990.8mp2"
        checked([sys.executable, str(ROOT / "tools/pack_flowevo_matrix.py"),
                 str(max_source), "--name", "J", "--file-id", "999",
                 "--output", str(max_carrier)], run / "matrix-max-pack.log")
        max_flash = run / "matrix-max.flash"
        shutil.copyfile(run / "main-direct-third.flash", max_flash)
        checked([str(NATIVE_SENDER), str(BUNDLE), str(max_flash), str(max_carrier),
                 str(run / "matrix-max-sent.state")], run / "matrix-max-send.log")
        max_records = [r for r in named_records(max_flash.read_bytes())
                       if r["filename"] == "MATJ"]
        max_payload = b"EVM1" + bytes((99, 99, 0, 0)) + bytes(99 * 99 * 8)
        if (len(max_records) != 1 or max_records[0]["id"] != 999 or
                max_records[0]["data"] != max_payload):
            raise RuntimeError("guest USB did not retain the maximum EVM1 carrier")
    stage_logs = list(run.glob("archive-xip-matrix-*.log"))
    if not stage_logs or any(not re.search(r"^resets: 0 ",
                             log.read_text(encoding="utf-8"), re.M)
                             for log in stage_logs):
        raise RuntimeError("a matrix guest stage requested a system reset")
    report = {
        "diagnostic_only": True,
        "os_version": "7.1.0.4421",
        "physical_hardware_tested": False,
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "carrier_sha256": (None if args.native_os_flash else
                           hashlib.sha256(carrier.read_bytes()).hexdigest()),
        "native_os_matrix_read": bool(args.native_os_flash),
        "native_module_sha256": (hashlib.sha256(selected.read_bytes()).hexdigest()
                                 if args.native_os_flash else None),
        "matrix_name": matrix_name,
        "matrix_dimensions": [matrix_rows, matrix_columns],
        "matrix_values": matrix_values,
        "source_evo_resource_sha256": (hashlib.sha256(args.evo_resource.read_bytes()).hexdigest()
                                       if args.evo_resource else None),
        "older_evo_resource_sha256": (hashlib.sha256(args.older_evo_resource.read_bytes()).hexdigest()
                                      if args.older_evo_resource else None),
        "archive_record_id": None if args.native_os_flash else 901,
        "guest_usb_transfer": True,
        "upstream_file_menu_import": True,
        "native_counters": counters,
        "imported_edit_text": edit_text,
        "evaluated_history_tail": lines,
        "result_pixels_sha256": result_pixels,
        "fresh_boot_imported_edit_text": fresh_edit,
        "fresh_boot_archive_record_retained": True,
        "xip_image_unchanged": True,
        "max_private_payload_bytes": len(max_payload) if max_payload else None,
        "max_private_payload_guest_usb": not bool(args.native_os_flash),
        "max_private_payload_ui_import_tested": False,
        "zero_reset_guest_stages": len(stage_logs),
    }
    (run / "matrix-import-summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
