"""Validate a layout-derived unsigned App installer and stale-layout refusal.

Input is completed probe_prefilled_archive_app.py evidence. All guest writes
use disposable emulator flash; physical installation is unverified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_layout_app_installer import build_installer, parse_layout
from validate_archive_wrap import HOME_SHA256, KEYS, run
from validate_unsigned_archive_app import SMARTPAD_OPEN_SHA256, launcher_pointer


INSTALL_SHA256 = "e8cb17a55e3ffdab703ddb05c9d328d5028ba6c37d3a4ee2c83c822fbf1e60e1"
STALE_SHA256 = "0d1f01554bc8f46faa4b143aca60fb75f4bb5ea55c2a649a60949e51e7c5b877"
SECOND_REFUSAL_SHA256 = "9dd9e9243a2cf0014a4c721c71748f0e39fc6cb6d19d896cf454cae3eeca98a1"
EVO_COLOR_SHA256 = "b80f44c8aab9d7d8dc28a155b20327e1b13ffd2b049a9803e72a469d20497ca0"
RAM_CLEARED_SHA256 = "bb283e691c89714d4daf16a01ebadd25ddbdd8e7eb6f3bbf847ffbe1d6a4db30"


def screenshot_matches(path: Path, expected: str) -> bool:
    return hashlib.sha256(path.read_bytes()).hexdigest() == expected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path)
    parser.add_argument("--stock-smartpad", action="store_true",
                        help="relocate stock SmartPad code from the supplied local OS bundle")
    parser.add_argument("--native-source", type=Path)
    parser.add_argument("--native-name", default="EvoColor")
    parser.add_argument("--holder-size", type=int, default=1536)
    parser.add_argument("--large-probe", action="store_true",
                        help="generate and validate a 3 KB EvoColor callback in a 4 KB holder")
    parser.add_argument("--expected-open-sha256",
                        help="required for a custom native source")
    parser.add_argument("--bundle", type=Path,
                        default=ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2")
    parser.add_argument("--target", type=Path,
                        default=ROOT.parent / "ti84evo-emu/target/release")
    args = parser.parse_args()
    if args.stock_smartpad and args.native_source:
        parser.error("choose either stock SmartPad or a native source")
    if args.large_probe and (args.stock_smartpad or args.native_source):
        parser.error("--large-probe supplies its own native source")
    if args.native_source and not args.expected_open_sha256:
        parser.error("a custom native source requires --expected-open-sha256")
    source, bundle, target = args.evidence_dir.resolve(), args.bundle.resolve(), args.target.resolve()
    audit(bundle)
    prior = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    names = prior["preexisting_archive_programs"]
    header = int(prior["shifted_holder_header_vma"], 16)
    if not 1 <= len(names) <= 3 or not prior["guest_reset_ram_preserved_archive_and_app"]:
        parser.error("input evidence lacks the guest prefilled Archive trial")
    layout = f"ARCHIVE 42 0 {len(names)} {header}"
    assert parse_layout(layout) == (len(names), header)
    for status in range(1, 6):
        try:
            parse_layout(f"ARCHIVE 42 {status} {len(names)} {header}")
        except ValueError:
            pass
        else:
            raise RuntimeError(f"builder accepted diagnostic refusal status {status}")
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    for binary in (cli, sender):
        if not binary.is_file():
            parser.error(f"missing emulator tool: {binary}")
    output = Path(tempfile.mkdtemp(prefix="layout-app-installer-", dir=ROOT / ".build"))
    native_source, native_name = args.native_source, args.native_name
    holder_size = args.holder_size
    if args.large_probe:
        source_text = (ROOT / "payload/evo_color_app.c").read_text(encoding="utf-8")
        needle = "    if (!event)\n        return 0;\n"
        if source_text.count(needle) != 1:
            raise RuntimeError("EvoColor fixture changed")
        native_source = output / "large_app.c"
        native_source.write_text(
            source_text.replace(needle, needle +
                                '    __asm__ volatile (".rept 1500\\n\\tnop\\n\\t.endr");\n'),
            encoding="utf-8")
        native_name = "EvoLarge"
        holder_size = max(holder_size, 4096)
    program = output / "INSTALL.py"
    manifest = build_installer(layout, bundle, program,
                               stock_smartpad=args.stock_smartpad,
                               source=native_source, name=native_name,
                               holder_size=holder_size)
    expected_open = (args.expected_open_sha256 or
                     (SMARTPAD_OPEN_SHA256 if args.stock_smartpad else EVO_COLOR_SHA256))
    record = int(manifest["app_record_vma"], 16)
    original = (source / "user-programs.flash").read_bytes()
    if original[:8] != b"EVOFLASH" or original[16 + header:16 + header + 4] != b"\xff" * 4:
        raise RuntimeError("source does not have the expected free Archive header")

    flash = output / "installed.flash"
    flash.write_bytes(original)
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(program), "INSTALL", str(output / "sent.state"))
    install_screen = output / "install.png"
    installed = run(output / "install.txt", str(cli), "run", str(bundle),
                    "--flash-file", str(flash), "--load-state", str(output / "sent.state"),
                    "--keys", KEYS, "--max-cycles", "650000000",
                    "--screenshot", str(install_screen))
    current = flash.read_bytes()
    if ("resets: 0" not in installed or not screenshot_matches(install_screen, INSTALL_SHA256) or
            current[16 + header + 44:16 + 0x1000000] !=
            original[16 + header + 44:16 + 0x1000000] or
            current[16 + 0x380000:16 + 0x680000] !=
            original[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("layout-derived App installer failed or damaged user/firmware bytes")
    holder_start = int(manifest["holder_start_vma"], 16)
    boot_start = int(manifest["boot_start_vma"], 16)
    if current[16 + boot_start:16 + header + 44] == b"\xff" * (header + 44 - boot_start):
        raise RuntimeError("installer reported success without writing the App records")

    cold_flash = output / "cold.flash"
    shutil.copyfile(flash, cold_flash)
    cold_state = output / "cold.state"
    cold_screen = output / "cold.png"
    cold = run(output / "cold.txt", str(cli), "run", str(bundle),
               "--flash-file", str(cold_flash), "--max-cycles", "700000000",
               "--save-state", str(cold_state), "--screenshot", str(cold_screen))
    if ("resets: 0" not in cold or not screenshot_matches(cold_screen, HOME_SHA256) or
            launcher_pointer(cli, bundle, cold_flash, cold_state) != record):
        raise RuntimeError("layout-derived App failed to register after fresh boot")
    directory_flash = output / "directory.flash"
    shutil.copyfile(cold_flash, directory_flash)
    directory = run(output / "directory.txt", str(sender), str(bundle),
                    str(directory_flash), str(output / "directory.cbor"),
                    "UNUSED", str(output / "directory.state"), "--app-directory")
    for name in [*names, "APPIMG"]:
        if directory.splitlines().count(f"{name} type=15 archived=true") != 1:
            raise RuntimeError(f"{name} missing from guest directory after installation")
    open_flash = output / "open.flash"
    shutil.copyfile(cold_flash, open_flash)
    open_screen = output / "open.png"
    opened = run(output / "open.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(open_flash), "--load-state", str(cold_state),
                 "--keys", "down down down down enter wait=300",
                 "--max-cycles", "300000000", "--screenshot", str(open_screen))
    if "resets: 0" not in opened or not screenshot_matches(open_screen, expected_open):
        raise RuntimeError("layout-derived App did not open")

    reset_flash = output / "reset.flash"
    shutil.copyfile(cold_flash, reset_flash)
    reset_state = output / "reset.state"
    cleared_screen = output / "cleared.png"
    reset = run(output / "reset.txt", str(cli), "run", str(bundle),
                "--flash-file", str(reset_flash), "--load-state", str(cold_state),
                "--keys", "2nd toggle wait=300 7 wait=300 1 wait=300 2 wait=1000",
                "--max-cycles", "800000000", "--save-state", str(reset_state),
                "--screenshot", str(cleared_screen))
    if ("resets: 1 " not in reset or
            not screenshot_matches(cleared_screen, RAM_CLEARED_SHA256) or
            reset_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            cold_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] or
            reset_flash.read_bytes()[16 + 0x380000:16 + 0x680000] !=
            cold_flash.read_bytes()[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("guest Reset RAM damaged the layout-derived App or user records")
    reset_home_state = output / "reset-home.state"
    reset_home = run(output / "reset-home.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(reset_flash), "--load-state", str(reset_state),
                     "--keys", "enter wait=300", "--max-cycles", "300000000",
                     "--save-state", str(reset_home_state),
                     "--screenshot", str(output / "reset-home.png"))
    if ("resets: 1 " not in reset_home or
            not screenshot_matches(output / "reset-home.png", HOME_SHA256) or
            launcher_pointer(cli, bundle, reset_flash, reset_home_state) != record):
        raise RuntimeError("layout-derived App failed to register after guest Reset RAM")
    reset_open_flash = output / "reset-open.flash"
    shutil.copyfile(reset_flash, reset_open_flash)
    reset_open = run(output / "reset-open.txt", str(cli), "run", str(bundle),
                     "--flash-file", str(reset_open_flash), "--load-state",
                     str(reset_home_state), "--keys", "down down down down enter wait=300",
                     "--max-cycles", "300000000",
                     "--screenshot", str(output / "reset-open.png"))
    if ("resets: 1 " not in reset_open or
            not screenshot_matches(output / "reset-open.png", expected_open)):
        raise RuntimeError("layout-derived App did not open after guest Reset RAM")

    stale_flash = output / "stale.flash"
    stale_flash.write_bytes(original)
    extra = output / "USERFOUR.py"
    extra.write_bytes(b"# USERFOUR DATA\nx=271828\n")
    run(output / "stale-extra.txt", str(sender), str(bundle), str(stale_flash),
        str(extra), "USERFOUR", str(output / "stale-extra.state"), "--archive")
    stale_before = stale_flash.read_bytes()
    run(output / "stale-send.txt", str(sender), str(bundle), str(stale_flash),
        str(program), "INSTALL", str(output / "stale-sent.state"))
    stale_screen = output / "stale.png"
    refused = run(output / "stale-run.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(stale_flash), "--load-state", str(output / "stale-sent.state"),
                  "--keys", KEYS, "--max-cycles", "650000000",
                  "--screenshot", str(stale_screen))
    if ("resets: 0" not in refused or not screenshot_matches(stale_screen, STALE_SHA256) or
            stale_flash.read_bytes()[16 + 0x680000:16 + 0x1000000] !=
            stale_before[16 + 0x680000:16 + 0x1000000] or
            stale_flash.read_bytes()[16 + 0x380000:16 + 0x680000] !=
            stale_before[16 + 0x380000:16 + 0x680000]):
        raise RuntimeError("stale-layout installer did not refuse without Archive writes")

    # A fresh status-0 physical layout can still contain a prior unsigned App.
    # The current hook supports one launcher; a second installer must refuse.
    second_flash = output / "second-app.flash"
    shutil.copyfile(flash, second_flash)
    second_before = second_flash.read_bytes()
    second_layout = f"ARCHIVE 42 0 {len(names) + 2} {boot_start - 44}"
    build_installer(second_layout, bundle, output / "SECOND.py",
                    source=ROOT / "payload/unsigned_app.c", name="EvoTwo")
    run(output / "second-app-send.txt", str(sender), str(bundle), str(second_flash),
        str(output / "SECOND.py"), "SECOND", str(output / "second-app.state"))
    second_screen = output / "second-app.png"
    second_report = run(output / "second-app-run.txt", str(cli), "run", str(bundle),
                        "--flash-file", str(second_flash), "--load-state",
                        str(output / "second-app.state"), "--keys", KEYS,
                        "--max-cycles", "650000000", "--screenshot", str(second_screen))
    if ("resets: 0" not in second_report or
            not screenshot_matches(second_screen, SECOND_REFUSAL_SHA256) or
            second_flash.read_bytes()[16 + 0x380000:16 + 0x1000000] !=
            second_before[16 + 0x380000:16 + 0x1000000]):
        raise RuntimeError("a second App installer did not refuse before writing flash")

    result = {"layout": layout, "preexisting_programs": names,
              "holder_size": holder_size, "large_probe": args.large_probe,
              "app_record_vma": f"0x{record:08x}",
              "holder_start_vma": f"0x{holder_start:08x}",
              "boot_start_vma": f"0x{boot_start:08x}",
              "app_source": manifest["app_source"],
              "guest_installed_unsigned_app": True,
              "app_open_sha256": expected_open,
              "guest_reset_ram_preserved_app": True,
              "stale_layout_refused_before_flash_write": True,
              "second_app_refused_before_flash_write": True,
              "installer_sha256": manifest["installer_sha256"],
              "evidence_dir": str(output),
              "scope": "one layout-specific unsigned App on disposable emulator flash; no hardware or OS updater"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
