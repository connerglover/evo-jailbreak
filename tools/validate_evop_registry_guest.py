"""Guest-test per-carrier metadata on a saved dual-hook EVOP runner image."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program
from build_evop_registry import build as build_registry, icon_pixels
from evo_sdk import menu as build_menu
from package_resident_bundle_transfer import archived_wrapper, load_client
from probe_evop_runner import boot, launch
from validate_archive_wrap import HOME_SHA256, run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_gated_order import reset_ram
from validate_resident_stage_gc import active_hashes


SOURCE = ROOT / ".build/guest-resident-bundle-_vrw0dtl/working.flash"
SOURCE_SHA256 = "25e6c9816166c7e81458c37b33e54856e11ee82e048dcd2b09426b8ab463a616"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rgb565(value: int) -> tuple[int, int, int]:
    return (((value >> 11) << 3) | ((value >> 11) >> 2),
            (((value >> 5) & 63) << 2) | (((value >> 5) & 63) >> 4),
            ((value & 31) << 3) | ((value & 31) >> 2))


def icon_png(path: Path, accent: int, corner: int) -> None:
    image = Image.new("RGB", (12, 12), rgb565(corner))
    for y in range(12):
        for x in range(12):
            if abs(x - 5) + abs(y - 5) <= 4:
                image.putpixel((x, y), rgb565(accent))
    image.save(path)


def send(output: Path, label: str, sender: Path, bundle: Path,
         flash: Path, file: Path, name: str, mode: str) -> None:
    run(output / f"send-{label}.txt", str(sender), str(bundle), str(flash),
        str(file), name, str(output / f"send-{label}.state"), mode)


def main() -> None:
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256 or not any(
            e.name == "GCFIXC" and e.status == 255 for e in entries(source)):
        raise RuntimeError("saved guest-installed dual-hook fixture changed")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-registry-guest-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    flash.write_bytes(source)
    for name, file in (("COLTOG", "color_toggle.c"),
                       ("NEWTEST", "green_panel.c")):
        build_program(ROOT / "sdk/examples" / file, output / f"{name}.evop",
                      output / f"{name}.py")
        send(output, name, sender, bundle, flash, output / f"{name}.py",
             name, "--archive")
    build_menu(output)
    send(output, "EVOMENU", sender, bundle, flash, output / "EVOMENU.8py2",
         "EVOMENU", "--native-file")
    legacy_home = boot(output, "legacy-home", cli, bundle, flash)
    legacy_menu = launch(output, "legacy-menu", cli, bundle, flash,
                         legacy_home, "down down down down enter wait=300")
    if legacy_menu.getpixel((10, 10)) != (0, 0, 165):
        raise RuntimeError("no-registry v1 menu fallback did not render")
    legacy_first = launch(output, "legacy-first", cli, bundle, flash,
                          output / "legacy-menu.state", "up wait=300")
    if legacy_first.getpixel((150, 80)) != (0, 255, 255):
        raise RuntimeError("no-registry v1 carrier did not launch")
    for name, selected_color, idle_color in (
            ("CTICON", 0x07ff, 0x035a),
            ("GPICON", 0x07e0, 0x03e0)):
        icon_png(output / f"{name}-selected.png", selected_color, 0x182d)
        icon_png(output / f"{name}-idle.png", idle_color, 0x182d)
    wrong_size = output / "wrong-size.png"
    Image.new("RGB", (13, 12)).save(wrong_size)
    try:
        icon_pixels(wrong_size)
    except ValueError as error:
        if "12x12" not in str(error):
            raise
    else:
        raise RuntimeError("wrong-size icon PNG was accepted")
    config = {"programs": [
        {"name": "COLTOG", "title": "COLOR TOGGLE", "icon": "CTICON",
         "selected_rgb565": "0x07ff", "idle_rgb565": "0x035a",
         "selected_icon": "CTICON-selected.png", "idle_icon": "CTICON-idle.png",
         "evop": "COLTOG.evop"},
        {"name": "NEWTEST", "title": "GREEN PANEL", "icon": "GPICON",
         "selected_rgb565": "0x07e0", "idle_rgb565": "0x03e0",
         "selected_icon": "GPICON-selected.png", "idle_icon": "GPICON-idle.png",
         "evop": "NEWTEST.evop"},
    ]}
    (output / "registry.json").write_text(json.dumps(config, indent=2) + "\n")
    manifest = build_registry(output / "registry.json", output)
    send(output, "EVOREG", sender, bundle, flash, output / "EVOREG.8py2",
         "EVOREG", "--native-file")
    for name in ("CTICON", "GPICON"):
        send(output, name, sender, bundle, flash, output / f"{name}.8py2",
             name, "--native-file")
    archived = flash.read_bytes()
    if archived[SIGNED] != source[SIGNED] or len([e for e in entries(archived)
                                                 if e.name == "EVOREG" and e.status == 255]) != 1:
        raise RuntimeError("registry transfer changed signed image or Archive identity")
    home = boot(output, "home", cli, bundle, flash)
    menu = launch(output, "menu", cli, bundle, flash, home,
                  "down down down down enter wait=300")
    if (menu.getpixel((29, 55)) != rgb565(0x07ff) or
            menu.getpixel((29, 79)) != rgb565(0x03e0) or
            menu.getpixel((24, 50)) != rgb565(0x182d)):
        raise RuntimeError("registered colors did not render for separate carriers")
    first = launch(output, "first", cli, bundle, flash, output / "menu.state",
                   "up wait=300")
    if first.getpixel((150, 80)) != (0, 255, 255):
        raise RuntimeError("first registered carrier did not launch")
    exited = launch(output, "first-exit", cli, bundle, flash,
                    output / "first.state", "yequ wait=300")
    if digest((output / "first-exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("first registered carrier did not exit Home")
    launch(output, "menu-again", cli, bundle, flash,
           output / "first-exit.state", "down down down down enter wait=300")
    second_menu = launch(output, "second-selected", cli, bundle, flash,
                         output / "menu-again.state", "down wait=300")
    if (second_menu.getpixel((29, 55)) != rgb565(0x035a) or
            second_menu.getpixel((29, 79)) != rgb565(0x07e0)):
        raise RuntimeError("registered selection colors did not change")
    second = launch(output, "second", cli, bundle, flash,
                    output / "second-selected.state", "up wait=300")
    if second.getpixel((150, 100)) != (255, 255, 255):
        raise RuntimeError("second registered carrier did not launch")
    launch(output, "second-exit", cli, bundle, flash,
           output / "second.state", "yequ wait=300")
    before_gc = flash.read_bytes()
    gc_menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(flash), "--load-state",
                  str(output / "second-exit.state"),
                  "--keys", "2nd 0 " + "down " * 94 + "enter enter wait=300",
                  "--max-cycles", "2400000000",
                  "--save-state", str(output / "gc-menu.state"),
                  "--screenshot", str(output / "gc-menu.png"))
    if ("resets: 0 " not in gc_menu or
            digest((output / "gc-menu.png").read_bytes()) != GC_MENU_SHA256):
        raise RuntimeError("GC confirmation changed")
    gc_done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
                  "--flash-file", str(flash), "--load-state",
                  str(output / "gc-menu.state"), "--keys", "down enter wait=1000",
                  "--max-cycles", "1000000000",
                  "--save-state", str(output / "gc-done.state"),
                  "--screenshot", str(output / "gc-done.png"))
    compacted = flash.read_bytes()
    if ("resets: 0 " not in gc_done or
            digest((output / "gc-done.png").read_bytes()) != GC_DONE_SHA256 or
            active_hashes(compacted) != active_hashes(before_gc) or
            compacted[SIGNED] != source[SIGNED]):
        raise RuntimeError("GC changed active Archive, signed images, or Home")
    post_home = boot(output, "post-gc-home", cli, bundle, flash)
    post_menu = launch(output, "post-gc-menu", cli, bundle, flash, post_home,
                       "down down down down enter wait=300")
    if (post_menu.getpixel((29, 55)) != rgb565(0x07ff) or
            post_menu.getpixel((29, 79)) != rgb565(0x03e0) or
            post_menu.getpixel((24, 50)) != rgb565(0x182d) or
            post_menu.getpixel((24, 74)) != rgb565(0x182d)):
        raise RuntimeError("GC changed registered menu metadata")
    reset_bytes, reset_home = reset_ram(output, "registry-after-gc", flash,
                                        post_home, bundle, cli)
    if (active_hashes(reset_bytes) != active_hashes(before_gc) or
            reset_bytes[SIGNED] != source[SIGNED]):
        raise RuntimeError("Reset RAM changed registered Archive or signed images")
    reset_report = run(output / "post-reset-menu.txt", str(cli), "run",
                       str(bundle), "--flash-file", str(flash), "--load-state",
                       str(reset_home), "--keys",
                       "down down down down enter wait=300", "--max-cycles",
                       "400000000", "--screenshot",
                       str(output / "post-reset-menu.png"))
    if "resets: 1 " not in reset_report:
        raise RuntimeError("post-reset menu changed reset count")
    reset_menu = Image.open(output / "post-reset-menu.png").convert("RGB")
    if (reset_menu.getpixel((29, 55)) != rgb565(0x07ff) or
            reset_menu.getpixel((29, 79)) != rgb565(0x03e0) or
            reset_menu.getpixel((24, 50)) != rgb565(0x182d) or
            reset_menu.getpixel((24, 74)) != rgb565(0x182d)):
        raise RuntimeError("Reset RAM changed registered menu metadata")
    client = load_client()
    bad_icon = output / "bad-CTICON.8py2"
    bad_icon.write_bytes(archived_wrapper(client, "CTICON", b"#EVIC1\n#00\n"))
    send(output, "bad-CTICON", sender, bundle, flash, bad_icon,
         "CTICON", "--native-file")
    bad_icon_home = boot(output, "bad-icon-home", cli, bundle, flash)
    bad_icon_menu = launch(output, "bad-icon-menu", cli, bundle, flash,
                           bad_icon_home, "down down down down enter wait=300")
    if (bad_icon_menu.getpixel((24, 50)) != rgb565(0x07ff) or
            bad_icon_menu.getpixel((24, 74)) != rgb565(0x182d)):
        raise RuntimeError("malformed icon did not use color fallback independently")
    stale = {"programs": [dict(row) for row in config["programs"]]}
    stale["programs"][0]["evop"] = "NEWTEST.evop"
    stale_dir = output / "stale-registry"
    stale_dir.mkdir()
    shutil.copyfile(output / "NEWTEST.evop", stale_dir / "NEWTEST.evop")
    for name in ("CTICON", "GPICON"):
        for focus in ("selected", "idle"):
            shutil.copyfile(output / f"{name}-{focus}.png",
                            stale_dir / f"{name}-{focus}.png")
    (stale_dir / "registry.json").write_text(json.dumps(stale) + "\n")
    build_registry(stale_dir / "registry.json", stale_dir)
    send(output, "stale-EVOREG", sender, bundle, flash,
         stale_dir / "EVOREG.8py2", "EVOREG", "--native-file")
    stale_home = boot(output, "stale-home", cli, bundle, flash)
    launch(output, "stale-menu", cli, bundle, flash, stale_home,
           "down down down down enter wait=300")
    refused = launch(output, "stale-first", cli, bundle, flash,
                     output / "stale-menu.state", "up wait=300")
    if (refused.getpixel((150, 80)) != (0, 0, 165) or
            digest((output / "stale-first.png").read_bytes()) ==
            digest((output / "stale-menu.png").read_bytes())):
        raise RuntimeError("stale registered carrier was not refused")
    launch(output, "stale-select-second", cli, bundle, flash,
           output / "stale-first.state", "down wait=300")
    still_valid = launch(output, "stale-second", cli, bundle, flash,
                         output / "stale-select-second.state", "up wait=300")
    if still_valid.getpixel((150, 100)) != (255, 255, 255):
        raise RuntimeError("valid registered carrier blocked by stale peer")
    rejected_screen = None
    for label, source_text in (
            ("malformed", "#EVREG1\n#0000\n"),
            ("oversized", "#EVREG1\n#" + "00" * 4000 + "\n")):
        package = output / f"{label}-EVOREG.8py2"
        package.write_bytes(archived_wrapper(client, "EVOREG",
                                             source_text.encode("ascii")))
        send(output, label, sender, bundle, flash, package,
             "EVOREG", "--native-file")
        invalid_home = boot(output, f"{label}-home", cli, bundle, flash)
        launch(output, f"{label}-menu", cli, bundle, flash, invalid_home,
               "down down down down enter wait=300")
        invalid_png = output / f"{label}-menu.png"
        no_launch = launch(output, f"{label}-up", cli, bundle, flash,
                           output / f"{label}-menu.state", "up wait=300")
        if (digest(invalid_png.read_bytes()) !=
                digest((output / f"{label}-up.png").read_bytes()) or
                no_launch.getpixel((150, 80)) != (0, 0, 165)):
            raise RuntimeError(f"{label} registry was not refused")
        if rejected_screen is not None and digest(invalid_png.read_bytes()) != rejected_screen:
            raise RuntimeError("malformed and oversized registry refusal differed")
        rejected_screen = digest(invalid_png.read_bytes())
    if flash.read_bytes()[SIGNED] != source[SIGNED]:
        raise RuntimeError("registry negative controls changed signed images")
    result = {"source_sha256": SOURCE_SHA256,
              "registered_names": [row["name"] for row in manifest["programs"]],
              "registry_sha256": manifest["wrapper_sha256"],
              "distinct_metadata_rendered": True,
              "both_v1_carriers_launched": True,
              "no_registry_v1_fallback_launched": True,
              "archived_selected_idle_icon_art_rendered": True,
              "malformed_icon_fell_back_without_affecting_peer": True,
              "gc_and_reset_preserved_registry_and_active_archive": True,
              "stale_registration_refused_valid_peer_launched": True,
              "malformed_and_oversized_registry_refused": True,
              "signed_images_unchanged": True,
              "scope": "saved guest-installed dual-hook runner; no physical USB",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
