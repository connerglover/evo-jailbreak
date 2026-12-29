"""Exercise the EVOP carrier menu with two independently transferred programs."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from evo_sdk import menu as build_menu
from probe_evop_runner import boot, launch
from probe_gc_boot_app import active_payloads, fixture
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256


def pixel(path: Path, point: tuple[int, int]) -> tuple[int, int, int]:
    return Image.open(path).convert("RGB").getpixel(point)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed_flash", type=Path, nargs="?",
                        help="omit to build a disposable runner fixture")
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-menu-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    if args.installed_flash is None:
        fixture_flash, _ = fixture(output, runner=True)
        if fixture_flash != flash:
            shutil.copyfile(fixture_flash, flash)
    else:
        shutil.copyfile(args.installed_flash.resolve(), flash)
    signed = flash.read_bytes()[16 + 0x380000:16 + 0x680000]
    programs = (("COLTOG", "color_toggle.c"),
                ("NEWTEST", "green_panel.c"),
                ("EVOMENU", "program_menu.c"))
    for name, source in programs:
        if name == "EVOMENU":
            carrier = Path(build_menu(output)["file"])
            transfer_mode = "--native-file"
        else:
            carrier = output / f"{name}.py"
            build(ROOT / "sdk/examples" / source, output / f"{name}.evop",
                  carrier)
            transfer_mode = "--archive"
        run(output / f"send-{name}.txt", str(sender), str(bundle), str(flash),
            str(carrier), name, str(output / f"send-{name}.state"), transfer_mode)
    # A program transferred after EVOMENU must not replace the default picker.
    later = output / "LATER.py"
    build(ROOT / "sdk/examples/green_panel.c", output / "LATER.evop", later)
    run(output / "send-LATER.txt", str(sender), str(bundle), str(flash),
        str(later), "LATER", str(output / "send-LATER.state"), "--archive")
    if flash.read_bytes()[16 + 0x380000:16 + 0x680000] != signed:
        raise RuntimeError("carrier transfers changed signed images")
    home = boot(output, "home", cli, bundle, flash)
    launch(output, "menu-first", cli, bundle, flash, home,
           "down down down down enter wait=300")
    first_menu = output / "menu-first.png"
    menu_image = Image.open(first_menu).convert("RGB")
    if (menu_image.getpixel((10, 10)) != (0, 0, 165) or
            sum(menu_image.getpixel((x, y)) == (255, 255, 0)
                for y in range(48, 64) for x in range(20, 100)) < 20):
        raise RuntimeError("menu did not draw its program list")
    launch(output, "open-first", cli, bundle, flash,
           output / "menu-first.state", "up wait=300")
    if (pixel(output / "open-first.png", (10, 10)) != (0, 0, 165) or
            pixel(output / "open-first.png", (150, 80)) != (0, 255, 255)):
        raise RuntimeError("menu did not open the first independent program")
    launch(output, "exit-first", cli, bundle, flash,
           output / "open-first.state", "yequ wait=300")
    if hashlib.sha256((output / "exit-first.png").read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("first program did not return Home")
    launch(output, "menu-second", cli, bundle, flash,
           output / "exit-first.state", "down down down down enter wait=300")
    launch(output, "select-second", cli, bundle, flash,
           output / "menu-second.state", "down wait=300")
    launch(output, "open-second", cli, bundle, flash,
           output / "select-second.state", "up wait=300")
    if (pixel(output / "open-second.png", (10, 10)) != (0, 255, 0) or
            pixel(output / "open-second.png", (150, 100)) != (255, 255, 255)):
        raise RuntimeError("menu did not open the second independent program")
    launch(output, "exit-second", cli, bundle, flash,
           output / "open-second.state", "yequ wait=300")
    if hashlib.sha256((output / "exit-second.png").read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("second program did not return Home")
    before_gc = flash.read_bytes()
    gc_menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(flash), "--load-state",
                  str(output / "exit-second.state"),
                  "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                  "--max-cycles", "2400000000",
                  "--save-state", str(output / "gc-menu.state"),
                  "--screenshot", str(output / "gc-menu.png"))
    if ("resets: 0 " not in gc_menu or
            hashlib.sha256((output / "gc-menu.png").read_bytes()).hexdigest()
            != GC_MENU_SHA256):
        raise RuntimeError("menu fixture did not reach GC confirmation")
    gc_done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(flash), "--load-state",
                  str(output / "gc-menu.state"),
                  "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
                  "--screenshot", str(output / "gc-done.png"))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in gc_done or
            hashlib.sha256((output / "gc-done.png").read_bytes()).hexdigest()
            != GC_DONE_SHA256 or
            active_payloads(compacted) != active_payloads(before_gc) or
            compacted[16 + 0x380000:16 + 0x680000] != signed):
        raise RuntimeError("GC changed the menu, programs, or signed images")
    compacted_home = boot(output, "post-gc-home", cli, bundle, flash)
    launch(output, "post-gc-menu", cli, bundle, flash, compacted_home,
           "down down down down enter wait=300")
    launch(output, "post-gc-first", cli, bundle, flash,
           output / "post-gc-menu.state", "up wait=300")
    if pixel(output / "post-gc-first.png", (150, 80)) != (0, 255, 255):
        raise RuntimeError("first program did not open after GC")
    launch(output, "post-gc-exit", cli, bundle, flash,
           output / "post-gc-first.state", "yequ wait=300")
    launch(output, "post-gc-menu-second", cli, bundle, flash,
           output / "post-gc-exit.state", "down down down down enter wait=300")
    launch(output, "post-gc-select-second", cli, bundle, flash,
           output / "post-gc-menu-second.state", "down wait=300")
    launch(output, "post-gc-second", cli, bundle, flash,
           output / "post-gc-select-second.state", "up wait=300")
    if pixel(output / "post-gc-second.png", (150, 100)) != (255, 255, 255):
        raise RuntimeError("second program did not open after GC")
    launch(output, "post-gc-second-exit", cli, bundle, flash,
           output / "post-gc-second.state", "yequ wait=300")
    good_lines = (output / "COLTOG.py").read_text(encoding="ascii").splitlines()
    final = good_lines[-1]
    good_lines[-1] = final[:-1] + ("0" if final[-1] != "0" else "1")
    corrupt = output / "BADNEW.py"
    corrupt.write_text("\n".join(good_lines) + "\n", encoding="ascii")
    run(output / "send-BADNEW.txt", str(sender), str(bundle), str(flash),
        str(corrupt), "BADNEW", str(output / "send-BADNEW.state"), "--archive")
    run(output / "resend-EVOMENU.txt", str(sender), str(bundle), str(flash),
        str(output / "EVOMENU.8py2"), "EVOMENU",
        str(output / "resend-EVOMENU.state"), "--native-file")
    updated_home = boot(output, "updated-home", cli, bundle, flash)
    launch(output, "updated-menu", cli, bundle, flash, updated_home,
           "down down down down enter wait=300")
    launch(output, "select-bad", cli, bundle, flash,
           output / "updated-menu.state", "down down down wait=300")
    launch(output, "reject-bad", cli, bundle, flash,
           output / "select-bad.state", "up wait=300")
    if (pixel(output / "reject-bad.png", (10, 10)) != (0, 0, 165) or
            hashlib.sha256((output / "select-bad.png").read_bytes()).hexdigest() ==
            hashlib.sha256((output / "reject-bad.png").read_bytes()).hexdigest()):
        raise RuntimeError("menu did not reject the corrupt selected carrier")
    launch(output, "select-good", cli, bundle, flash,
           output / "reject-bad.state", "down wait=300")
    launch(output, "open-good-after-bad", cli, bundle, flash,
           output / "select-good.state", "up wait=300")
    if pixel(output / "open-good-after-bad.png", (150, 80)) != (0, 255, 255):
        raise RuntimeError("valid program did not open after corrupt carrier refusal")
    result = {"menu_drawn": True, "first_program_opened": True,
              "second_program_opened": True, "both_exited_home": True,
              "both_programs_opened_after_gc": True,
              "all_active_payloads_preserved_by_gc": True,
              "corrupt_program_rejected_and_valid_program_opened": True,
              "menu_retransfer_after_new_carrier": True,
              "menu_stays_default_after_later_carrier": True,
              "menu_archived_wrapper_transferred": True,
              "signed_images_preserved": True,
              "scope": "guest-transferred menu and programs in disposable emulator flash",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
