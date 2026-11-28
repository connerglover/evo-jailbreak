"""Verify named FlowEVO sessions through File menu, Archive, and fresh boot."""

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
import zlib

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, ROOT, dump_state
from demo.flowce.probe_main_session import parse_record
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest

RAM_START, RAM_END = 0x200f0000, 0x20145000
MAGIC = bytes.fromhex("32544523")
NAMES = ("evo_named_save_calls", "evo_named_save_failures",
         "evo_named_read_calls", "evo_named_list_calls",
         "evo_named_last_id", "evo_named_last_generation",
         "session_filename", "Last_Line", "Line")
FIRST_ROWS = ["1+1", "2", "2+3", "5", "(2+3)*2", "10"]
SECOND_ROWS = FIRST_ROWS + ["1+1", "2"]
ALL_CORRUPT_BROWSER_PIXELS = "098bedeb2d1bd2599528744f2fefd5bded2c6f35a38e0a21180b8c956bb85b9a"


def named_records(flash: bytes) -> list[dict]:
    """Independently parse CRC-valid FEFnnns modules in the flash image."""
    found = []
    at = 0
    while (at := flash.find(MAGIC, at)) >= 0:
        p = at
        at += 1
        if p & 3 or p + 44 > len(flash):
            continue
        status, _, kind, total, prefix, name_bytes = struct.unpack_from("<6I", flash, p + 4)
        if (status, kind, prefix, name_bytes) != (255, 19, 8, 14):
            continue
        tokens = struct.unpack_from("<7H", flash, p + 28)
        if (tokens[:3] != (0xe805, 0xe804, 0xe805) or any(
                not 0xe401 <= token <= 0xe40a for token in tokens[3:]) or
                tokens[6] not in (0xe401, 0xe402)):
            continue
        file_id = ((tokens[3] - 0xe401) * 100 +
                   (tokens[4] - 0xe401) * 10 + tokens[5] - 0xe401)
        slot = tokens[6] - 0xe401
        if not 96 <= total <= 8 + 52 + 32 + 32 + 1 + 78416 + 1:
            continue
        body = p - ((total + 3) & ~3)
        if body < 0 or flash[body:body + 8] != bytes.fromhex("0100000001130000"):
            continue
        marker = body + 8 + 52
        if flash[marker:marker + 4] != b"FEVN":
            continue
        version, generation, length, crc, stored_id, stored_slot, namelen = struct.unpack_from(
            "<7I", flash, marker + 4)
        if (version != 1 or not generation or not 1 <= length <= 78416 or
                not 1 <= namelen <= 32 or stored_id != file_id or stored_slot != slot or
                total != 8 + 52 + 32 + namelen + 1 + length + 1):
            continue
        name_at = marker + 32
        name = flash[name_at:name_at + namelen]
        data_at = name_at + namelen + 1
        data = flash[data_at:data_at + length]
        if (flash[name_at + namelen] != 0 or flash[data_at + length] != 0 or
                len(data) != length or zlib.crc32(name + data) != crc):
            continue
        try:
            filename = name.decode("ascii")
        except UnicodeDecodeError:
            continue
        found.append({"id": file_id, "slot": slot, "generation": generation,
                      "filename": filename, "data": data, "data_offset": data_at})
    return found


def session_records(flash: bytes) -> list[dict]:
    """Ignore FlowCE Y-variable records when checking session generations."""
    return [record for record in named_records(flash)
            if record["filename"].endswith(".xw")]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    if not (startup.get("xip_scan_trial") and startup.get("owned_work_trial") and
            startup.get("xip_reloc_trial")):
        raise RuntimeError("requires an OS-owned XIP scanner guest run")
    owned_record = run / "pic-owned-verify.json"
    if (not owned_record.is_file() or
            not json.loads(owned_record.read_text()).get("owned_work_trial")):
        raise RuntimeError("run validate_pic_owned_data.py on this guest run first")
    data_base = int(startup["linked_data_base"], 16)
    actual_data = int(startup["actual_data_base"], 16)
    archive = int(startup["archive_address"], 16)
    image = (run / "attempt-0.bin").read_bytes()
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-0.elf")],
                        cwd=ROOT, check=True, capture_output=True, text=True).stdout
    symbols = {}
    for name in NAMES:
        match = re.search(rf"^([0-9a-f]+) [A-Za-z] {re.escape(name)}$", nm, re.M)
        if not match:
            raise RuntimeError(f"missing linked named-file symbol {name}")
        symbols[name] = actual_data + int(match[1], 16) - data_base

    def inspect(label: str, flash: pathlib.Path, state: pathlib.Path) -> dict:
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"named file write changed the executable image: {label}")
        ram = dump_state(state, flash, RAM_START, RAM_END,
                         run / f"named-{label}-ram.bin")

        def word(address: int) -> int:
            return struct.unpack_from("<I", ram, address - RAM_START)[0]

        count = word(symbols["Last_Line"])
        base = word(symbols["Line"])
        if count > 100 or not RAM_START <= base < RAM_END - count * 16:
            raise RuntimeError(f"invalid history in {label}: {count}, {base:#x}")
        rows = []
        for index in range(count):
            address = word(base + index * 16)
            if not RAM_START <= address < RAM_END - 64:
                raise RuntimeError(f"history row pointer outside OS memory: {label}")
            rows.append(ram[address - RAM_START:address - RAM_START + 64]
                        .split(b"\0", 1)[0].decode("latin1"))
        filename_at = symbols["session_filename"] - RAM_START
        filename = ram[filename_at:filename_at + 33].split(b"\0", 1)[0].decode("ascii")
        return {"rows": rows, "active_filename": filename,
                **{name: word(symbols[name]) for name in NAMES[:6]}}

    flash = run / "named-verify.flash"
    shutil.copyfile(run / "main-direct-third.flash", flash)
    baseline = inspect("baseline", flash, run / "main-direct-third.state")
    menu = guest(run, "named-menu", flash, run / "main-direct-third.state",
                 "graph wait=300 down down down down down down enter wait=300",
                 700_000_000)
    first = guest(run, "named-first", flash, menu,
                  "down enter wait=300 alpha 1 wait=300 enter wait=300", 900_000_000)
    first_records = session_records(flash.read_bytes())
    first_result = inspect("first", flash, first)
    if (len(first_records) != 1 or first_records[0]["filename"] != "1.xw" or
            first_records[0]["generation"] != 1 or
            [row["text"] for row in parse_record(first_records[0]["data"])["rows"]] != FIRST_ROWS or
            first_result["evo_named_save_calls"] != baseline["evo_named_save_calls"] + 1 or
            first_result["evo_named_save_failures"] != 0 or
            first_result["active_filename"] != "1"):
        raise RuntimeError(f"Save as did not create the first named session: {first_result}")

    changed = guest(run, "named-changed", flash, first,
                    "1 add 1 enter wait=300", 600_000_000)
    changed_result = inspect("changed", flash, changed)
    second = guest(run, "named-second", flash, changed,
                   "graph enter wait=300 enter wait=300", 900_000_000)
    saved = session_records(flash.read_bytes())
    second_result = inspect("second", flash, second)
    if (len(saved) != 2 or sorted(row["generation"] for row in saved) != [1, 2] or
            len({row["id"] for row in saved}) != 1 or
            second_result["rows"] != SECOND_ROWS or
            second_result["evo_named_save_calls"] != changed_result["evo_named_save_calls"] + 1 or
            second_result["evo_named_save_failures"] != 0):
        raise RuntimeError(f"second named session generation failed: {second_result}")
    latest = max(saved, key=lambda row: row["generation"])
    older = min(saved, key=lambda row: row["generation"])
    if [row["text"] for row in parse_record(latest["data"])["rows"]] != SECOND_ROWS:
        raise RuntimeError("newest named record does not contain second calculation")

    multi_flash = run / "named-multiple.flash"
    shutil.copyfile(flash, multi_flash)
    multi = guest(run, "named-multiple", multi_flash, second,
                  "graph enter wait=300 down enter wait=300 alpha 2 enter wait=300",
                  900_000_000)
    multiple = session_records(multi_flash.read_bytes())
    multi_result = inspect("multiple", multi_flash, multi)
    second_file = next((row for row in multiple if row["filename"] == "2.xw"), None)
    if (sorted((row["filename"], row["id"], row["generation"])
               for row in multiple) !=
            [("1.xw", latest["id"], 1), ("1.xw", latest["id"], 2),
             ("2.xw", second_file["id"] if second_file else -1, 1)] or
            second_file is None or second_file["id"] == latest["id"] or
            multi_result["active_filename"] != "2" or
            multi_result["evo_named_save_calls"] != second_result["evo_named_save_calls"] + 1 or
            multi_result["evo_named_save_failures"] != 0):
        raise RuntimeError(f"second filename did not get a distinct Archive ID: {multi_result}")
    multi_browser = guest(run, "named-multiple-browser", multi_flash, multi,
                          "graph enter wait=300 down down enter wait=300",
                          900_000_000)
    multi_loaded = guest(run, "named-multiple-loaded", multi_flash, multi_browser,
                         "down enter wait=500", 900_000_000)
    multi_loaded_result = inspect("multiple-loaded", multi_flash, multi_loaded)
    if (multi_loaded_result["active_filename"] != "1" or
            multi_loaded_result["evo_named_last_id"] != latest["id"] or
            multi_loaded_result["evo_named_last_generation"] != 2 or
            multi_loaded_result["rows"] != SECOND_ROWS or
            multi_loaded_result["evo_named_list_calls"] < 1 or
            multi_loaded_result["evo_named_read_calls"] < 1):
        raise RuntimeError(f"File menu did not list both named sessions: {multi_loaded_result}")

    def boot_and_load(label: str, source: pathlib.Path,
                      expected: dict, expected_rows: list[str],
                      selection: str = "down enter wait=500") -> dict:
        fresh_flash = run / f"named-{label}.flash"
        shutil.copyfile(source, fresh_flash)
        sent = run / f"named-{label}-sent.state"
        checked([str(SENDER), str(BUNDLE), str(fresh_flash), str(run / "XIPSCAN.py"),
                 "XIPSCAN", str(sent)], run / f"named-{label}-send.log")
        installed = guest(run, f"named-{label}-installed", fresh_flash, sent,
                          "on wait=300 right right right down down enter wait=300 enter wait=500",
                          800_000_000)
        launched = guest(run, f"named-{label}-smartpad", fresh_flash, installed,
                         "on wait=300 enter wait=300 down down down right right enter wait=500",
                         900_000_000)
        menu_state = guest(run, f"named-{label}-menu", fresh_flash, launched,
                           "graph wait=300 down down down down down down enter wait=300",
                           700_000_000)
        browser = guest(run, f"named-{label}-browser", fresh_flash, menu_state,
                        "down down enter wait=300", 700_000_000)
        browser_state = inspect(f"{label}-browser", fresh_flash, browser)
        if browser_state["evo_named_list_calls"] < 1:
            raise RuntimeError(f"guest File menu did not enumerate named sessions: {label}")
        loaded = guest(run, f"named-{label}-loaded", fresh_flash, browser,
                       selection, 900_000_000)
        result = inspect(f"{label}-loaded", fresh_flash, loaded)
        if (result["active_filename"] != expected["filename"][:-3] or
                result["rows"] != expected_rows or
                result["evo_named_last_id"] != expected["id"] or
                result["evo_named_last_generation"] != expected["generation"] or
                result["evo_named_read_calls"] < 1 or
                result["evo_named_save_failures"] != 0):
            raise RuntimeError(f"fresh guest did not load named session: {label}: {result}")
        return result

    fresh = boot_and_load("fresh", flash, latest, SECOND_ROWS)
    multi_fresh = boot_and_load("multi-fresh", multi_flash, second_file,
                                SECOND_ROWS, "down down enter wait=500")
    damaged = bytearray(flash.read_bytes())
    damaged[latest["data_offset"]] ^= 1
    corrupt = run / "named-corrupt-source.flash"
    corrupt.write_bytes(damaged)
    remaining = session_records(damaged)
    if len(remaining) != 1 or remaining[0]["generation"] != 1:
        raise RuntimeError("damage did not leave the prior named-file generation")
    fallback = boot_and_load("fallback", corrupt, older, FIRST_ROWS)
    both_damaged = bytearray(flash.read_bytes())
    for record in saved:
        both_damaged[record["data_offset"]] ^= 1
    if session_records(both_damaged):
        raise RuntimeError("double damage left a valid named session")
    lost_flash = run / "named-all-corrupt.flash"
    lost_flash.write_bytes(both_damaged)
    lost_sent = run / "named-all-corrupt-sent.state"
    checked([str(SENDER), str(BUNDLE), str(lost_flash), str(run / "XIPSCAN.py"),
             "XIPSCAN", str(lost_sent)], run / "named-all-corrupt-send.log")
    lost_installed = guest(run, "named-all-corrupt-installed", lost_flash, lost_sent,
                           "on wait=300 right right right down down enter wait=300 enter wait=500",
                           800_000_000)
    lost_launched = guest(run, "named-all-corrupt-smartpad", lost_flash, lost_installed,
                          "on wait=300 enter wait=300 down down down right right enter wait=500",
                          900_000_000)
    lost_menu = guest(run, "named-all-corrupt-menu", lost_flash, lost_launched,
                      "graph wait=300 down down down down down down enter wait=300",
                      700_000_000)
    lost_before = inspect("all-corrupt-before", lost_flash, lost_menu)
    lost_browser = guest(run, "named-all-corrupt-browser", lost_flash, lost_menu,
                         "down down enter wait=300", 700_000_000)
    lost_after = inspect("all-corrupt-after", lost_flash, lost_browser)
    with Image.open(run / "archive-xip-named-all-corrupt-browser.png") as screen:
        browser_pixels = hashlib.sha256(screen.convert("RGB").crop(
            (40, 80, 280, 154)).tobytes()).hexdigest()
    lost_stages = ("installed", "smartpad", "menu", "browser")
    if (session_records(lost_flash.read_bytes()) or
            browser_pixels != ALL_CORRUPT_BROWSER_PIXELS or
            lost_after["evo_named_list_calls"] <= lost_before["evo_named_list_calls"] or
            lost_after["evo_named_read_calls"] != lost_before["evo_named_read_calls"] or
            any("resets: 0 (" not in (run / f"archive-xip-named-all-corrupt-{stage}.log")
                .read_text() for stage in lost_stages)):
        raise RuntimeError(f"all-corrupt file browser damaged active session: {lost_after}")
    quit_command = [sys.executable, str(ROOT / "demo/flowce/probe_main_quit.py"),
                    str(run), "--start-flash", str(multi_flash),
                    "--start-state", str(multi_loaded)]
    checked(quit_command, run / "named-quit.log")
    quit_report = json.loads((run / "quit-summary.json").read_text())
    lifecycle = quit_report.get("os_allocator_lifecycle")
    quit_records = session_records((run / "quit-home.flash").read_bytes())
    if (not quit_report["reopen_screen_matches"] or not lifecycle or
            not lifecycle["firmware_release_traced"] or
            lifecycle["before"] != lifecycle["after_quit"] or
            sorted((row["filename"], row["generation"]) for row in quit_records) !=
            [("1.xw", 2), ("1.xw", 3), ("2.xw", 1)]):
        raise RuntimeError("named-file Quit did not preserve Archive or release OS RAM")
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "image_bytes": len(image),
              "os_allocation_bytes": json.loads((run / "pic-owned-verify.json").read_text())[
                  "os_allocation_bytes"],
              "named_file": "1.xw", "file_id": latest["id"],
              "first_generation_rows": FIRST_ROWS,
              "second_generation_rows": SECOND_ROWS,
              "first_save": first_result, "second_save": second_result,
              "second_filename": multi_result,
              "multiple_file_browser_load": multi_loaded_result,
              "fresh_boot_loaded": fresh,
              "second_file_fresh_boot_loaded": multi_fresh,
              "corrupt_latest_fallback": fallback,
              "all_corrupt_session_not_listed": lost_after,
              "all_corrupt_browser_pixels_sha256": browser_pixels,
              "quit_preserved_files_and_released_os_ram": True,
              "executable_unchanged": True, "hardware_ready": False}
    (run / "named-archive-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
