"""Check callback theme saves, cold-boot reinstall, and CRC fallback."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from PIL import Image

from demo.flowce.audit_main_memory import BUNDLE, ROOT, dump_state
from demo.flowce.probe_main_session_archive import THEME_NAME, records
from demo.flowce.validate_xip_archive_session import SENDER, checked, guest
from demo.flowce.validate_xip_on_irq import symbol


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    startup = json.loads((run / "startup-summary.json").read_text())
    callback = json.loads((run / "callback-fiber-summary.json").read_text())
    if not (startup.get("callback_fiber_trial") and startup.get("xip_scan_trial")
            and callback.get("fresh_boot_session_restored")):
        raise RuntimeError("requires validated callback image and fresh boot")
    work = run / "callback-theme"
    work.mkdir(exist_ok=True)
    elf = run / "attempt-0.elf"
    archive = int(startup["archive_address"], 16)
    image = (run / "attempt-0.bin").read_bytes()
    data_delta = (int(startup["actual_data_base"], 16) -
                  int(startup["linked_data_base"], 16))

    def data(name: str) -> int:
        return symbol(elf, name) + data_delta

    def word(state: pathlib.Path, flash: pathlib.Path,
             address: int, label: str) -> int:
        raw = dump_state(state, flash, address, address + 4,
                         work / f"{label}.bin")
        return int.from_bytes(raw, "little")

    def screen_color(label: str) -> list[int]:
        with Image.open(work / f"archive-xip-{label}.png") as screenshot:
            return list(screenshot.convert("RGB").getpixel((100, 100)))

    def inspect(label: str, state: pathlib.Path, flash: pathlib.Path,
                theme: int, generation: int, saves: int) -> dict:
        if flash.read_bytes()[archive + 16:archive + 16 + len(image)] != image:
            raise RuntimeError(f"{label}: XIP image changed")
        archive_rows = records(flash.read_bytes(), THEME_NAME, 1)
        if not archive_rows:
            raise RuntimeError(f"{label}: no CRC-valid theme record")
        latest = max(archive_rows, key=lambda item: item["generation"])
        state_theme = word(state, flash, data("_ZL7theme_i"), f"{label}-theme")
        loaded = word(state, flash, data("evo_archive_theme_last_generation"),
                      f"{label}-generation")
        save_calls = word(state, flash, data("evo_archive_theme_save_calls"),
                          f"{label}-save-calls")
        save_failures = word(state, flash, data("evo_archive_theme_save_failures"),
                             f"{label}-save-failures")
        theme_bytes = dump_state(state, flash, data("evo_theme_bytes"),
                                 data("evo_theme_bytes") + 2,
                                 work / f"{label}-theme-bytes.bin")
        if (state_theme != theme or loaded != generation or
                save_calls != saves or save_failures != 0 or
                latest["generation"] != generation or
                latest["bytes"] != bytes((ord("0") + theme, 0)) or
                theme_bytes != latest["bytes"]):
            raise RuntimeError(f"{label}: theme or Archive state differs")
        return {
            "theme_index": state_theme, "archive_generation": generation,
            "archive_bytes_hex": latest["bytes"].hex(),
            "save_calls": save_calls, "save_failures": save_failures,
            "load_calls": word(state, flash, data("evo_archive_theme_load_calls"),
                               f"{label}-load-calls"),
            "background_rgb": screen_color(label),
            "screen_sha256": hashlib.sha256(
                (work / f"archive-xip-{label}.png").read_bytes()).hexdigest(),
        }

    flash = work / "theme.flash"
    shutil.copyfile(run / "before-smartpad.flash", flash)
    first = guest(work, "first", flash, run / "startup-progress-0.state",
                  "5 wait=300 graph wait=300 down down enter wait=300 2 wait=300",
                  900_000_000)
    night = inspect("first", first, flash, 1, 1, 1)
    second = guest(work, "second", flash, first,
                   "graph wait=300 enter wait=300 3 wait=300", 900_000_000)
    paper = inspect("second", second, flash, 2, 2, 2)
    saved = records(flash.read_bytes(), THEME_NAME, 1)
    if (sorted(item["generation"] for item in saved) != [1, 2] or
            night["background_rgb"] == paper["background_rgb"]):
        raise RuntimeError("distinct theme generations or pixels were not saved")
    quit_state = guest(work, "quit", flash, second, "yequ wait=300", 300_000_000)
    if (word(quit_state, flash, 0x2009c798, "quit-marker") != 0x71 or
            word(quit_state, flash, 0x200a75e0, "quit-slot") != 0x00674390 or
            word(quit_state, flash, 0x2009b21c, "quit-allocation") != 0):
        raise RuntimeError("Quit did not restore SmartPad and release OS RAM")

    def boot(label: str, source: pathlib.Path,
             theme: int, generation: int) -> dict:
        fresh_flash = work / f"{label}.flash"
        shutil.copyfile(source, fresh_flash)
        sent = work / f"{label}-scanner-sent.state"
        checked([str(SENDER), str(BUNDLE), str(fresh_flash),
                 str(run / "XIPSCAN.py"), "XIPSCAN", str(sent)],
                work / f"{label}-scanner-send.log")
        installed = guest(work, f"{label}-installed", fresh_flash, sent,
                          "on wait=300 right right right down down enter wait=300 enter wait=500",
                          800_000_000)
        splash = guest(work, f"{label}-splash", fresh_flash, installed,
                       "on wait=300 enter wait=300 down down down right right enter wait=500",
                       900_000_000)
        editor = guest(work, label, fresh_flash, splash, "5 wait=300",
                       300_000_000)
        result = inspect(label, editor, fresh_flash, theme, generation, 0)
        if result["load_calls"] != 1:
            raise RuntimeError(f"{label}: theme not loaded after explicit reinstall")
        return result

    fresh = boot("fresh", flash, 2, 2)
    damaged = bytearray(flash.read_bytes())
    latest = max(saved, key=lambda item: item["generation"])
    damaged[latest["data_offset"]] ^= 1
    corrupt = work / "corrupt-latest.flash"
    corrupt.write_bytes(damaged)
    if [item["generation"] for item in records(damaged, THEME_NAME, 1)] != [1]:
        raise RuntimeError("corruption did not leave only the older CRC-valid theme")
    fallback = boot("fallback", corrupt, 1, 1)
    if (fresh["background_rgb"] != paper["background_rgb"] or
            fallback["background_rgb"] != night["background_rgb"]):
        raise RuntimeError("fresh or fallback theme pixels differ")
    report = {
        "firmware_version": "7.1.0.4421", "emulator_only": True,
        "native_image_sha256": hashlib.sha256(image).hexdigest(),
        "night_saved": night, "paper_saved": paper,
        "fresh_boot_paper_restored_after_manual_reinstall": fresh,
        "crc_fallback_to_night_after_manual_reinstall": fallback,
        "normal_quit_released_allocation": True,
        "guest_resets_each_step": 0,
        "physical_hardware": "untested", "evidence_dir": str(run),
    }
    (run / "callback-theme-summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
