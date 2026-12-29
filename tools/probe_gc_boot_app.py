"""Host-append a movable EvoColor boot hook on disposable emulator flash."""

from __future__ import annotations

import hashlib
import json
import argparse
from pathlib import Path
import shutil
import struct
import tempfile
from collections import Counter

from audit_launcher_registry import ROOT, audit
from build_gc_boot_record import build
from probe_stacked_original_app import check_custom_icon
from probe_current_icon_gc import NAMES, records
from probe_launcher_capacity import read_ram
from validate_layout_app_installer import EVO_COLOR_SHA256
from validate_layout_app_installer import RAM_CLEARED_SHA256, screenshot_matches
from validate_multi_app_installer import screen_run
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256, launcher_pointer


SOURCE = ROOT / ".build/stacked-original-app-ptty5jpt/working.flash"
BOOT_NAMES = ("BOOTMARK", "BOOTEVCA", "BOOTICON")


def active_payloads(image: bytes) -> Counter[tuple[bytes, str]]:
    """Count exact active Archive headers and data, independent of location."""
    result: Counter[tuple[bytes, str]] = Counter()
    cursor = 0x00FFFFD4
    while image[16 + cursor:16 + cursor + 4] == b"2TE#":
        header = image[16 + cursor:16 + cursor + 44]
        length = struct.unpack_from("<I", header, 16)[0]
        data = image[16 + cursor - ((length + 3) & ~3):16 + cursor]
        if header[4] == 255:
            result[(header, hashlib.sha256(data).hexdigest())] += 1
        cursor -= ((length + 3) & ~3) + 44
    return result


def assert_ram_launchers(cli: Path, bundle: Path, flash: Path, state: Path) -> None:
    live = read_ram(cli, bundle, flash, state, {"slots": (0x200A75C0, 36)})
    slots = struct.unpack("<9I", live["slots"])
    if slots[0] != 0x20140600 or slots[8] != 0x20150040:
        raise RuntimeError("EvoColor or unsigned SmartPad does not use its RAM launcher")


def fixture(output: Path, *, retire: tuple[str, ...] = BOOT_NAMES,
            runner: bool = False) -> tuple[Path, dict]:
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    image = bytearray(flash.read_bytes())
    prior = records(image)
    if any(name not in prior or prior[name]["status"] != 255 for name in NAMES):
        raise RuntimeError("source fixture lacks the six installed App records")
    free_header = 0x00FC1290
    data, meta, manifest = build(output / "build", runner=runner)
    boot_data_start = free_header - len(data)
    if image[16 + boot_data_start:16 + free_header + 44] != b"\xff" * (len(data) + 44):
        raise RuntimeError("GCBOOT append target is occupied")
    image[16 + boot_data_start:16 + free_header] = data
    image[16 + free_header:16 + free_header + 44] = meta
    for name in retire:
        image[16 + prior[name]["header"] + 4] = 0
    # The sender accepts only letter-only Python names for deletion.
    for header, name in ((0x00FFFFD4, "USERAAAA"),
                         (0x00FF9FD0, "USERBBBB")):
        size = struct.unpack_from("<I", image, 16 + header + 16)[0]
        start = header - ((size + 3) & ~3)
        image[16 + start + 20:16 + start + 28] = name.encode("ascii")
        struct.pack_into("<8H", image, 16 + header + 28,
                         *(0xE800 + ord(char) - ord("A") for char in name))
    flash.write_bytes(image)
    manifest.update({"boot_data_vma": f"0x{boot_data_start:08x}",
                     "boot_header_vma": f"0x{free_header:08x}",
                     "retired_older_hooks": list(retire)})
    return flash, manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path,
                        help="already guest-installed, retired 16-record emulator flash")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="gc-boot-app-", dir=ROOT / ".build"))
    if args.installed_flash:
        flash = output / "working.flash"
        shutil.copyfile(args.installed_flash.resolve(), flash)
        manifest = {"fixture_source": str(args.installed_flash.resolve())}
    else:
        flash, manifest = fixture(output)
    boot_name = "GCFIXA" if "GCFIXA" in records(flash.read_bytes()) else "GCBOOT"
    state = output / "cold.state"
    screen = output / "cold.png"
    report = run(output / "cold.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--max-cycles", "700000000",
                 "--save-state", str(state), "--screenshot", str(screen))
    manifest.update({"cold_report": report.strip(),
                     "cold_screenshot_sha256": hashlib.sha256(screen.read_bytes()).hexdigest()})
    if "resets: 0 " in report and "stop: cycle-limit" in report:
        manifest["launcher_slot0"] = f"0x{launcher_pointer(cli, bundle, flash, state):08x}"
        manifest["stock_home_screen"] = (manifest["cold_screenshot_sha256"] == HOME_SHA256)
    if (manifest.get("launcher_slot0") != "0x20140600" or
            not manifest.get("stock_home_screen")):
        raise RuntimeError("relocatable prototype did not boot before GC")
    assert_ram_launchers(cli, bundle, flash, state)

    before_delete = flash.read_bytes()
    run(output / "delete.txt", str(sender), str(bundle), str(flash),
        "UNUSED", "USERAAAA", str(output / "deleted.state"), "--delete-python")
    deleted = flash.read_bytes()
    archive_changes = [i for i in range(0x680000, 0x1000000)
                       if before_delete[16 + i] != deleted[16 + i]]
    if archive_changes != [0x00FFFFD8] or deleted[16 + archive_changes[0]] != 0:
        raise RuntimeError(f"guest deletion changed unexpected bytes: {archive_changes[:8]}")
    deleted_home = run(output / "deleted-home.txt", str(cli), "run", str(bundle),
                       "--flash-file", str(flash), "--max-cycles", "700000000",
                       "--save-state", str(output / "deleted-home.state"),
                       "--screenshot", str(output / "deleted-home.png"))
    if ("resets: 0 " not in deleted_home or
            launcher_pointer(cli, bundle, flash, output / "deleted-home.state") !=
            0x20140600):
        raise RuntimeError("relocatable prototype failed after variable deletion")
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(output / "deleted-home.state"),
               "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(output / "gc-menu.state"),
               "--screenshot", str(output / "gc-menu.png"))
    if ("resets: 0 " not in menu or
            hashlib.sha256((output / "gc-menu.png").read_bytes()).hexdigest() != GC_MENU_SHA256):
        raise RuntimeError("guest GC menu did not reach the expected prompt")
    before_gc = flash.read_bytes()
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(output / "gc-menu.state"),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--save-state", str(output / "gc-done.state"),
               "--screenshot", str(output / "gc-done.png"))
    compacted = flash.read_bytes()
    (output / "first-compacted.flash").write_bytes(compacted)
    manifest["gc_report"] = done.strip()
    manifest["gc_done_sha256"] = hashlib.sha256((output / "gc-done.png").read_bytes()).hexdigest()
    manifest["gc_completed_without_reset"] = ("resets: 0 " in done and
        manifest["gc_done_sha256"] == GC_DONE_SHA256)
    manifest["signed_images_preserved"] = (
        compacted[16 + 0x380000:16 + 0x680000] ==
        before_gc[16 + 0x380000:16 + 0x680000])
    first_payloads = active_payloads(before_gc)
    if first_payloads != active_payloads(compacted):
        raise RuntimeError("guest GC changed an active Archive header or payload")
    manifest["all_active_records_preserved"] = sum(first_payloads.values())
    before_records, after_records = records(before_gc), records(compacted)
    manifest["record_moves"] = {
        name: {"before": before_records[name]["header"],
               "after": after_records[name]["header"],
               "delta": after_records[name]["header"] - before_records[name]["header"]}
        for name in ("APPIMG", "EVCAPP", "ICOAPP", boot_name)
        if name in after_records}
    for name in ("APPIMG", "EVCAPP", "ICOAPP", boot_name):
        old, new = before_records[name], after_records[name]
        if (old["length"] != new["length"] or
                before_gc[16 + old["data"]:16 + old["data"] + old["length"]] !=
                compacted[16 + new["data"]:16 + new["data"] + new["length"]]):
            raise RuntimeError(f"guest GC changed the {name} payload")
    manifest["active_app_payloads_preserved"] = True
    if manifest["gc_completed_without_reset"]:
        live = read_ram(cli, bundle, flash, output / "gc-done.state", {
            "launcher": (0x20140600, 20),
            "asset_and_header": (0x20140630, 12),
            "slot0": (0x200A75C0, 4),
            "slot8": (0x200A75E0, 4),
        })
        launcher = struct.unpack("<5I", live["launcher"])
        asset, provider, header = struct.unpack("<3I", live["asset_and_header"])
        delta = after_records["ICOAPP"]["data"] - before_records["ICOAPP"]["data"]
        if (launcher != (0xB9, *(value + delta for value in
                                  (0x00FC167C, 0x00FC15E5,
                                   0x00FC15E9, 0x00FC15E5))) or
                asset != after_records["ICOAPP"]["data"] + 2048 or
                provider != 0x20140521 or
                header != after_records["ICOAPP"]["header"] or
                struct.unpack("<I", live["slot0"])[0] != 0x20140600 or
                struct.unpack("<I", live["slot8"])[0] != 0x20150040):
            raise RuntimeError("live launcher pointers were not rebased after guest GC")
        manifest["post_gc_live_launcher_rebased"] = True
        immediate_flash = output / "post-gc-immediate-home.flash"
        shutil.copyfile(output / "first-compacted.flash", immediate_flash)
        immediate_home = run(output / "post-gc-immediate-home.txt", str(cli),
                             "run", str(bundle), "--flash-file",
                             str(immediate_flash), "--load-state",
                             str(output / "gc-done.state"), "--keys",
                             "on wait=300", "--max-cycles", "300000000",
                             "--save-state", str(output / "post-gc-immediate-home.state"),
                             "--screenshot", str(output / "post-gc-immediate-home.png"))
        if ("resets: 0 " not in immediate_home or
                hashlib.sha256((output / "post-gc-immediate-home.png").read_bytes()).hexdigest()
                != HOME_SHA256):
            raise RuntimeError("Home did not return in the live session after GC")
        assert_ram_launchers(cli, bundle, immediate_flash,
                             output / "post-gc-immediate-home.state")
        immediate_icon = json.loads((ROOT / "deliver/IconUpgrade14.json").read_text(
            encoding="utf-8"))["custom_icon"]
        immediate_icon["asset_vma"] = f"0x{after_records['ICOAPP']['data'] + 2048:08x}"
        check_custom_icon(output, "post-gc-immediate-icon", cli, bundle,
                          immediate_flash, output / "post-gc-immediate-home.state",
                          immediate_icon, 0)
        screen_run(output, "post-gc-immediate-color", cli, bundle,
                   immediate_flash, output / "post-gc-immediate-home.state",
                   "down down down down enter wait=300", EVO_COLOR_SHA256,
                   max_cycles=300000000)
        screen_run(output, "post-gc-immediate-smartpad", cli, bundle,
                   immediate_flash, output / "post-gc-immediate-home.state",
                   "down down down right right enter wait=300",
                   SMARTPAD_OPEN_SHA256, max_cycles=300000000)
        manifest["post_gc_immediate_both_unsigned_apps_and_icon_work"] = True
    if manifest["gc_completed_without_reset"]:
        cold_after = run(output / "post-gc-cold.txt", str(cli), "run", str(bundle),
                         "--flash-file", str(flash), "--max-cycles", "700000000",
                         "--save-state", str(output / "post-gc-cold.state"),
                         "--screenshot", str(output / "post-gc-cold.png"))
        manifest["post_gc_cold_report"] = cold_after.strip()
        if "resets: 0 " in cold_after:
            manifest["post_gc_launcher_slot0"] = f"0x{launcher_pointer(cli, bundle, flash, output / 'post-gc-cold.state'):08x}"
        if manifest.get("post_gc_launcher_slot0") == "0x20140600":
            assert_ram_launchers(cli, bundle, flash, output / "post-gc-cold.state")
            icon = json.loads((ROOT / "deliver/IconUpgrade14.json").read_text(encoding="utf-8"))["custom_icon"]
            icon["asset_vma"] = f"0x{after_records['ICOAPP']['data'] + 2048:08x}"
            manifest["post_gc_icon_sha256"] = check_custom_icon(
                output, "post-gc-icon", cli, bundle, flash,
                output / "post-gc-cold.state", icon, 0)
            screen_run(output, "post-gc-color", cli, bundle, flash,
                       output / "post-gc-cold.state",
                       "down down down down enter wait=300", EVO_COLOR_SHA256,
                       max_cycles=300000000)
            screen_run(output, "post-gc-smartpad", cli, bundle, flash,
                       output / "post-gc-cold.state",
                       "down down down right right enter wait=300",
                       SMARTPAD_OPEN_SHA256, max_cycles=300000000)
            manifest["post_gc_evocolor_and_smartpad_opened"] = True
            first_compacted = flash.read_bytes()
            run(output / "delete-second.txt", str(sender), str(bundle), str(flash),
                "UNUSED", "USERBBBB", str(output / "second-deleted.state"),
                "--delete-python")
            second_deleted = flash.read_bytes()
            second_changes = [i for i in range(0x680000, 0x1000000)
                              if first_compacted[16 + i] != second_deleted[16 + i]]
            if (len(second_changes) != 1 or
                    first_compacted[16 + second_changes[0]] != 255 or
                    second_deleted[16 + second_changes[0]] != 0):
                raise RuntimeError("second guest deletion changed unexpected bytes")
            second_home = run(output / "second-deleted-home.txt", str(cli), "run",
                              str(bundle), "--flash-file", str(flash),
                              "--max-cycles", "700000000", "--save-state",
                              str(output / "second-deleted-home.state"),
                              "--screenshot", str(output / "second-deleted-home.png"))
            if ("resets: 0 " not in second_home or
                    launcher_pointer(cli, bundle, flash,
                                     output / "second-deleted-home.state") != 0x20140600):
                raise RuntimeError("App hook failed after second guest deletion")
            second_menu = run(output / "second-gc-menu.txt", str(cli), "run",
                              str(bundle), "--flash-file", str(flash),
                              "--load-state", str(output / "second-deleted-home.state"),
                              "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                              "--max-cycles", "2400000000", "--save-state",
                              str(output / "second-gc-menu.state"),
                              "--screenshot", str(output / "second-gc-menu.png"))
            if ("resets: 0 " not in second_menu or
                    hashlib.sha256((output / "second-gc-menu.png").read_bytes()).hexdigest() !=
                    GC_MENU_SHA256):
                raise RuntimeError("second GC menu did not reach the expected prompt")
            second_before_gc = flash.read_bytes()
            second_done = run(output / "second-gc-done.txt", str(cli), "run",
                              str(bundle), "--flash-file", str(flash),
                              "--load-state", str(output / "second-gc-menu.state"),
                              "--keys", "down enter wait=1000",
                              "--max-cycles", "1000000000",
                              "--save-state", str(output / "second-gc-done.state"),
                              "--screenshot", str(output / "second-gc-done.png"))
            second_compacted = flash.read_bytes()
            (output / "second-compacted.flash").write_bytes(second_compacted)
            if ("resets: 0 " not in second_done or
                    hashlib.sha256((output / "second-gc-done.png").read_bytes()).hexdigest() !=
                    GC_DONE_SHA256 or
                    second_compacted[16 + 0x380000:16 + 0x680000] !=
                    second_before_gc[16 + 0x380000:16 + 0x680000]):
                raise RuntimeError("second guest GC did not finish cleanly")
            second_payloads = active_payloads(second_before_gc)
            if second_payloads != active_payloads(second_compacted):
                raise RuntimeError("second guest GC changed an active Archive header or payload")
            manifest["second_all_active_records_preserved"] = sum(second_payloads.values())
            manifest["second_gc_completed_without_reset"] = True
            second_before, second_after = records(second_before_gc), records(second_compacted)
            second_live = read_ram(cli, bundle, flash,
                                   output / "second-gc-done.state", {
                "launcher": (0x20140600, 20),
                "asset_and_header": (0x20140630, 12),
                "slot0": (0x200A75C0, 4),
                "slot8": (0x200A75E0, 4),
            })
            second_launcher = struct.unpack("<5I", second_live["launcher"])
            second_asset, second_provider, second_header = struct.unpack(
                "<3I", second_live["asset_and_header"])
            second_delta = second_after["ICOAPP"]["data"] - before_records["ICOAPP"]["data"]
            if (second_launcher != (0xB9, *(value + second_delta for value in
                                          (0x00FC167C, 0x00FC15E5,
                                           0x00FC15E9, 0x00FC15E5))) or
                    second_asset != second_after["ICOAPP"]["data"] + 2048 or
                    second_provider != 0x20140521 or
                    second_header != second_after["ICOAPP"]["header"] or
                    struct.unpack("<I", second_live["slot0"])[0] != 0x20140600 or
                    struct.unpack("<I", second_live["slot8"])[0] != 0x20150040):
                raise RuntimeError("live launcher pointers were not rebased after second GC")
            manifest["second_post_gc_live_launcher_rebased"] = True
            second_immediate_flash = output / "second-immediate-home.flash"
            shutil.copyfile(output / "second-compacted.flash", second_immediate_flash)
            second_immediate_home = run(output / "second-immediate-home.txt",
                                        str(cli), "run", str(bundle), "--flash-file",
                                        str(second_immediate_flash), "--load-state",
                                        str(output / "second-gc-done.state"), "--keys",
                                        "on wait=300", "--max-cycles", "300000000",
                                        "--save-state", str(output / "second-immediate-home.state"),
                                        "--screenshot", str(output / "second-immediate-home.png"))
            if ("resets: 0 " not in second_immediate_home or
                    hashlib.sha256((output / "second-immediate-home.png").read_bytes()).hexdigest()
                    != HOME_SHA256):
                raise RuntimeError("Home did not return after the second live GC")
            assert_ram_launchers(cli, bundle, second_immediate_flash,
                                 output / "second-immediate-home.state")
            second_immediate_icon = json.loads((ROOT / "deliver/IconUpgrade14.json").read_text(
                encoding="utf-8"))["custom_icon"]
            second_immediate_icon["asset_vma"] = f"0x{second_after['ICOAPP']['data'] + 2048:08x}"
            check_custom_icon(output, "second-immediate-icon", cli, bundle,
                              second_immediate_flash,
                              output / "second-immediate-home.state",
                              second_immediate_icon, 0)
            screen_run(output, "second-immediate-color", cli, bundle,
                       second_immediate_flash, output / "second-immediate-home.state",
                       "down down down down enter wait=300", EVO_COLOR_SHA256,
                       max_cycles=300000000)
            screen_run(output, "second-immediate-smartpad", cli, bundle,
                       second_immediate_flash, output / "second-immediate-home.state",
                       "down down down right right enter wait=300",
                       SMARTPAD_OPEN_SHA256, max_cycles=300000000)
            manifest["second_post_gc_immediate_both_unsigned_apps_and_icon_work"] = True
            manifest["second_record_moves"] = {
                name: second_after[name]["header"] - second_before[name]["header"]
                for name in ("APPIMG", "EVCAPP", "ICOAPP", boot_name)}
            for name in ("APPIMG", "EVCAPP", "ICOAPP", boot_name):
                old, new = second_before[name], second_after[name]
                if (old["length"] != new["length"] or
                        second_before_gc[16 + old["data"]:16 + old["data"] + old["length"]] !=
                        second_compacted[16 + new["data"]:16 + new["data"] + new["length"]]):
                    raise RuntimeError(f"second GC changed the {name} payload")
            second_cold = run(output / "second-post-gc-cold.txt", str(cli), "run",
                              str(bundle), "--flash-file", str(flash),
                              "--max-cycles", "700000000", "--save-state",
                              str(output / "second-post-gc-cold.state"),
                              "--screenshot", str(output / "second-post-gc-cold.png"))
            if ("resets: 0 " not in second_cold or
                    launcher_pointer(cli, bundle, flash,
                                     output / "second-post-gc-cold.state") != 0x20140600):
                raise RuntimeError("second GC cold boot did not register EvoColor")
            assert_ram_launchers(cli, bundle, flash,
                                 output / "second-post-gc-cold.state")
            icon["asset_vma"] = f"0x{second_after['ICOAPP']['data'] + 2048:08x}"
            manifest["second_post_gc_icon_sha256"] = check_custom_icon(
                output, "second-post-gc-icon", cli, bundle, flash,
                output / "second-post-gc-cold.state", icon, 0)
            screen_run(output, "second-post-gc-color", cli, bundle, flash,
                       output / "second-post-gc-cold.state",
                       "down down down down enter wait=300", EVO_COLOR_SHA256,
                       max_cycles=300000000)
            screen_run(output, "second-post-gc-smartpad", cli, bundle, flash,
                       output / "second-post-gc-cold.state",
                       "down down down right right enter wait=300",
                       SMARTPAD_OPEN_SHA256, max_cycles=300000000)
            manifest["second_post_gc_both_unsigned_apps_opened"] = True
            reset_flash = output / "post-gc-reset.flash"
            shutil.copyfile(flash, reset_flash)
            reset_before = reset_flash.read_bytes()
            reset_report = run(output / "post-gc-reset.txt", str(cli), "run",
                               str(bundle), "--flash-file", str(reset_flash),
                               "--load-state", str(output / "second-post-gc-cold.state"),
                               "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                               "--max-cycles", "800000000", "--save-state",
                               str(output / "post-gc-reset.state"),
                               "--screenshot", str(output / "post-gc-reset.png"))
            if ("resets: 1 " not in reset_report or
                    not screenshot_matches(output / "post-gc-reset.png",
                                           RAM_CLEARED_SHA256) or
                    reset_flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
                    reset_before[16 + 0x380000:16 + 0x1000000]):
                raise RuntimeError("guest Reset RAM changed compacted Archive or signed images")
            reset_home = run(output / "post-gc-reset-home.txt", str(cli), "run",
                             str(bundle), "--flash-file", str(reset_flash),
                             "--load-state", str(output / "post-gc-reset.state"),
                             "--keys", "enter wait=300", "--max-cycles", "300000000",
                             "--save-state", str(output / "post-gc-reset-home.state"),
                             "--screenshot", str(output / "post-gc-reset-home.png"))
            if ("resets: 1 " not in reset_home or
                    hashlib.sha256((output / "post-gc-reset-home.png").read_bytes()).hexdigest()
                    != HOME_SHA256):
                raise RuntimeError("Home did not return after post-GC Reset RAM")
            assert_ram_launchers(cli, bundle, reset_flash,
                                 output / "post-gc-reset-home.state")
            check_custom_icon(output, "post-gc-reset-icon", cli, bundle,
                              reset_flash, output / "post-gc-reset-home.state", icon, 1)
            screen_run(output, "post-gc-reset-color", cli, bundle, reset_flash,
                       output / "post-gc-reset-home.state",
                       "down down down down enter wait=300", EVO_COLOR_SHA256,
                       max_cycles=300000000, expected_resets=1)
            screen_run(output, "post-gc-reset-smartpad", cli, bundle, reset_flash,
                       output / "post-gc-reset-home.state",
                       "down down down right right enter wait=300",
                       SMARTPAD_OPEN_SHA256, max_cycles=300000000,
                       expected_resets=1)
            manifest["post_gc_reset_ram_preserved_both_unsigned_apps_and_icon"] = True
    manifest["scope"] = ("guest-installed migration on synthetic emulator flash; no hardware"
                         if args.installed_flash else
                         "host-appended prototype on synthetic emulator flash; no hardware")
    (output / "summary.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
