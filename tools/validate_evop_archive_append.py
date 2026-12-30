"""Exercise the experimental linked Archive append helper in the emulator."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from evo_sdk import build as build_project
from probe_current_icon_gc import records
from probe_evop_archive_record import (GC_DONE_PIXELS, GC_MENU_PIXELS,
                                       screen_pixels)
from probe_evop_runner import boot, launch
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/resident-gc-final-gc-h93hjir2/working.flash"
EXPECTED = {
    "EVSAVA": encode("EVSAVA", b"#EVOP SAVE 1\n  "),
    "EVSAVB": encode("EVSAVB", b"#EVOP SAVE 2\n  "),
}


def assert_records(image: bytes) -> dict:
    found = records(image)
    for name, (data, header) in EXPECTED.items():
        entry = found.get(name)
        if (not entry or entry["status"] != 255 or
                entry["length"] != len(data) or
                image[16 + entry["data"]:16 + entry["header"]] != data or
                image[16 + entry["header"]:16 + entry["header"] + 44] != header):
            raise RuntimeError(f"{name}: missing or mismatched Archive record")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path, default=SOURCE_FLASH)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-archive-api-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash, flash)
    project = output / "project"
    shutil.copytree(ROOT / "sdk/examples/archive_append_project", project)
    manifest = project / "evo_project.json"
    settings = json.loads(manifest.read_text(encoding="utf-8"))
    for candidate, linked in ((settings, False),
                              ({**settings, "libraries": ["unknown"]}, True),
                              ({**settings, "libraries": ["archive_write", "archive_write"]}, True)):
        manifest.write_text(json.dumps(candidate), encoding="utf-8")
        try:
            build_project(project, linked=linked)
        except ValueError:
            pass
        else:
            raise RuntimeError("unsafe Archive library manifest was accepted")
    manifest.write_text(json.dumps(settings), encoding="utf-8")
    built = build_project(project, linked=True)
    if built["libraries"] != ["archive_write"]:
        raise RuntimeError("Archive write library was not included in the project")
    carrier = project / "build/WRSAPI.py"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "WRSAPI", str(output / "sent.state"), "--archive")
    before = flash.read_bytes()
    prior = records(before)
    home = boot(output, "home", cli, bundle, flash)
    opened = launch(output, "open", cli, bundle, flash, home,
                    "down down down down enter wait=300")
    after = flash.read_bytes()
    first = assert_records(after)
    if opened.getpixel((100, 100)) != (0, 255, 0) or len(first) != len(prior) + 2:
        raise RuntimeError("linked Archive helper did not append two guarded records")
    signed = slice(16 + 0x380000, 16 + 0x680000)
    if after[signed] != before[signed]:
        raise RuntimeError("signed images changed during Archive append")
    allowed = set()
    for name in EXPECTED:
        entry = first[name]
        allowed.update(range(entry["data"], entry["header"] + 44))
    changes = {at for at in range(0x680000, 0x1000000)
               if before[16 + at] != after[16 + at]}
    if not changes or not changes <= allowed:
        raise RuntimeError("Archive append changed bytes outside its two records")
    cold = boot(output, "cold", cli, bundle, flash)
    retry = launch(output, "retry", cli, bundle, flash, cold,
                   "down down down down enter wait=300")
    retried = flash.read_bytes()
    assert_records(retried)
    if retry.getpixel((100, 100)) != (0, 255, 0) or \
            retried[16 + 0x680000:16 + 0x1000000] != after[16 + 0x680000:16 + 0x1000000]:
        raise RuntimeError("Archive append retry was not idempotent")
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(output / "retry.state"),
               "--keys", "yequ wait=300 2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(output / "gc-menu.state"),
               "--screenshot", str(output / "gc-menu.png"))
    if "resets: 0 " not in menu or screen_pixels(output / "gc-menu.png") != GC_MENU_PIXELS:
        raise RuntimeError("GC confirmation did not open")
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(output / "gc-menu.state"),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--save-state", str(output / "gc-done.state"),
               "--screenshot", str(output / "gc-done.png"))
    compacted = flash.read_bytes()
    moved = assert_records(compacted)
    if "resets: 0 " not in done or screen_pixels(output / "gc-done.png") != GC_DONE_PIXELS or \
            compacted[signed] != after[signed]:
        raise RuntimeError("GC did not preserve the two Archive records")
    prior_active = {(name, after[16 + entry["data"]:16 + entry["header"]])
                    for name, entry in first.items() if entry["status"] == 255}
    moved_active = {(name, compacted[16 + entry["data"]:16 + entry["header"]])
                    for name, entry in moved.items() if entry["status"] == 255}
    if prior_active != moved_active:
        raise RuntimeError("GC changed another active Archive payload")
    post_gc_home = boot(output, "post-gc-home", cli, bundle, flash)
    post_gc = launch(output, "post-gc-open", cli, bundle, flash, post_gc_home,
                     "down down down down enter wait=300")
    if post_gc.getpixel((100, 100)) != (0, 255, 0) or \
            flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != \
            compacted[16 + 0x680000:16 + 0x1000000]:
        raise RuntimeError("records did not survive GC and cold relaunch")
    directory = run(output / "directory.txt", str(sender), str(bundle), str(flash),
                    str(output / "directory.cbor"), "UNUSED",
                    str(output / "directory.state"), "--app-directory")
    if any(f"{name} type=15 archived=true" not in directory for name in EXPECTED):
        raise RuntimeError("OS directory did not list both records")
    summary = {"records": list(EXPECTED),
               "record_headers_before_gc": {n: f"0x{first[n]['header']:08x}" for n in EXPECTED},
               "record_headers_after_gc": {n: f"0x{moved[n]['header']:08x}" for n in EXPECTED},
               "exact_archive_delta": len(changes), "cold_retry_idempotent": True,
               "gc_preserved_all_active_payloads": True,
               "post_gc_cold_launch": True, "os_directory_lists_both": True,
               "signed_images_unchanged": True,
               "scope": "disposable emulator; experimental append-only Python source helper",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
