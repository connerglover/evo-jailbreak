"""EVOP/1 format and callback conformance on guest-installed combined hook.

All carrier transfers and launches use disposable emulator flash copies. No
physical USB port is opened, and the sibling emulator source is not edited.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_evo_program import build as build_program, unpack
from build_v7_auto_evop_hook_guest import SOURCE
from probe_evop_home18_dispatch_guest import send
from validate_evop_max_image import PAD_SIZE, program_source as max_image_source
from validate_evop_home18_persistent_guest import assert_home, guest_run
from validate_layout_gc_recovery import GC_DONE_SHA256, GC_MENU_SHA256
from validate_resident_stage_gc import active_hashes


BASE = ROOT / ".build/journal-first-install-wahdqwgc/working.flash"
BASE_SHA256 = "d9e524c517e7a6d16ea610eea06b1e28fc218a82ca226c8fa66a89388587934f"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
LAUNCH = "down down down down enter wait=300"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def carrier(container: bytes) -> bytes:
    encoded = container.hex()
    return ("#EVOP1\n" + "".join("#" + encoded[at:at + 64] + "\n"
                              for at in range(0, len(encoded), 64))).encode("ascii")


def program_source() -> str:
    return '''#include "evo_program.h"
int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
        api->size < sizeof(evo_program_api_v1) || !event)
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event[0]) evo_fill_rect(api, 0, 0, api->width, api->height, 0x07e0u);
    if (evo_key_token(event) == 0xe004u) return EVO_PROGRAM_BAD_ARGUMENT;
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def launch(output: Path, label: str, cli: Path, bundle: Path, flash: Path,
           home: Path) -> tuple[Path, Path]:
    state, screen = guest_run(output, label, cli, bundle, flash, home,
                              keys=LAUNCH, cycles=400000000)
    return state, screen


def malformed(good: bytes) -> dict[str, bytes]:
    def changed(offset: int, value: int) -> bytes:
        result = bytearray(good)
        result[offset] = value
        return bytes(result)

    return {
        "magic": changed(0, ord("X")),
        "version": changed(4, 2),
        "header-size": changed(8, 31),
        "length": changed(12, 255),
        "oversize": changed(13, 0x80),
        "crc": changed(24, good[24] ^ 1),
        "flags": changed(28, 1),
        "truncated": good[:-2],
    }


def main() -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    base = BASE.read_bytes()
    hooks = [entry for entry in entries(base)
             if entry.name == "GCFIXC" and entry.status == 255]
    if (sha(base) != BASE_SHA256 or len(hooks) != 1 or hooks[0].length != 14080 or
            base[SIGNED] != SOURCE.read_bytes()[SIGNED]):
        raise RuntimeError("guest-installed combined hook or signed images differ")
    output = Path(tempfile.mkdtemp(prefix="evop-combined-abi-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    source = output / "probe.c"
    source.write_text(program_source(), encoding="ascii")
    built = build_program(source, output / "probe.evop", linked=True)
    good = (output / "probe.evop").read_bytes()
    if unpack(good) != good[32:] or built["code_bytes"] < 2:
        raise RuntimeError("independent EVOP/1 build differs")
    results = {}
    for label, contents in (("fallback", None), ("valid", good)):
        flash = output / f"{label}.flash"
        flash.write_bytes(base)
        if contents is not None:
            path = output / f"{label}.py"
            path.write_bytes(carrier(contents))
            send(output, label, sender, bundle, flash, path, "ABIGRD", "--archive")
        before = flash.read_bytes()
        home, _ = guest_run(output, f"{label}-home", cli, bundle, flash)
        assert_home(cli, bundle, flash, home)
        opened, screen = launch(output, f"{label}-open", cli, bundle, flash, home)
        pixel = Image.open(screen).convert("RGB").getpixel((100, 100))
        if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
            raise RuntimeError(f"{label}: launch changed persistent flash")
        results[label] = {"pixel": pixel, "screen_sha256": sha(screen.read_bytes())}
        if label == "valid":
            error_state, _ = guest_run(output, "callback-error", cli, bundle,
                                       flash, opened, keys="up wait=300",
                                       cycles=400000000)
            assert_home(cli, bundle, flash, error_state)
            if flash.read_bytes()[PERSISTENT] != before[PERSISTENT]:
                raise RuntimeError("callback error changed persistent flash")
            results["callback_error_to_home"] = True
            baseline_hashes = active_hashes(flash.read_bytes())
            gc_menu, gc_menu_screen = guest_run(
                output, "gc-menu", cli, bundle, flash, error_state,
                keys="2nd 0 " + "down " * 94 + "enter enter wait=300",
                cycles=2400000000)
            _, gc_done_screen = guest_run(output, "gc-done", cli, bundle, flash,
                                          gc_menu, keys="down enter wait=1000",
                                          cycles=1000000000)
            if (sha(gc_menu_screen.read_bytes()) != GC_MENU_SHA256 or
                    sha(gc_done_screen.read_bytes()) != GC_DONE_SHA256 or
                    active_hashes(flash.read_bytes()) != baseline_hashes or
                    flash.read_bytes()[SIGNED] != base[SIGNED]):
                raise RuntimeError("GC changed the valid EVOP carrier or signed images")
            post_home, _ = guest_run(output, "post-gc-home", cli, bundle, flash)
            assert_home(cli, bundle, flash, post_home)
            _, post_screen = launch(output, "post-gc-open", cli, bundle, flash,
                                    post_home)
            if Image.open(post_screen).convert("RGB").getpixel((100, 100)) != (0, 255, 0):
                raise RuntimeError("valid carrier did not relaunch after GC")
            results["post_gc_relaunch"] = True
    if results["valid"]["pixel"] != (0, 255, 0) or results["fallback"]["pixel"] == (0, 255, 0):
        raise RuntimeError("valid independent carrier or fallback did not dispatch")
    for label, contents in malformed(good).items():
        try:
            unpack(contents)
        except ValueError:
            pass
        else:
            raise RuntimeError(f"host accepted malformed EVOP {label}")
        flash = output / f"bad-{label}.flash"
        flash.write_bytes(base)
        path = output / f"bad-{label}.py"
        path.write_bytes(carrier(contents))
        send(output, f"bad-{label}", sender, bundle, flash, path,
             "ABIGRD", "--archive")
        before = flash.read_bytes()
        home, _ = guest_run(output, f"bad-{label}-home", cli, bundle, flash)
        assert_home(cli, bundle, flash, home)
        _, screen = launch(output, f"bad-{label}-open", cli, bundle, flash, home)
        if (sha(screen.read_bytes()) != results["fallback"]["screen_sha256"] or
                flash.read_bytes()[PERSISTENT] != before[PERSISTENT] or
                flash.read_bytes()[SIGNED] != base[SIGNED]):
            raise RuntimeError(f"malformed {label} ran or changed persistent flash")
        results[f"bad-{label}"] = {"fallback_sha256": sha(screen.read_bytes())}
    maximum = output / "maximum.c"
    maximum.write_text(max_image_source(PAD_SIZE), encoding="ascii")
    maximum_info = build_program(maximum, output / "MAXIMUM.evop", linked=True)
    if maximum_info["code_bytes"] != 32768 or len(unpack((output / "MAXIMUM.evop").read_bytes())) != 32768:
        raise RuntimeError("exact 32 KiB linked EVOP image differs")
    oversize = output / "oversize.c"
    oversize.write_text(max_image_source(33000), encoding="ascii")
    try:
        build_program(oversize, output / "oversize.evop", linked=True)
    except ValueError as exc:
        if "32768 bytes" not in str(exc):
            raise
    else:
        raise RuntimeError("builder accepted an oversized EVOP image")
    flash = output / "maximum.flash"
    flash.write_bytes(base)
    path = output / "maximum.py"
    path.write_bytes(carrier((output / "MAXIMUM.evop").read_bytes()))
    send(output, "maximum", sender, bundle, flash, path, "MAXIMUM", "--archive")
    max_before = flash.read_bytes()
    home, _ = guest_run(output, "maximum-home", cli, bundle, flash)
    assert_home(cli, bundle, flash, home)
    _, max_screen = launch(output, "maximum-open", cli, bundle, flash, home)
    if (Image.open(max_screen).convert("RGB").getpixel((100, 100)) != (0, 255, 0) or
            flash.read_bytes()[PERSISTENT] != max_before[PERSISTENT]):
        raise RuntimeError("exact 32 KiB image did not run safely")
    results["exact_32k"] = {"image_bytes": 32768,
                            "screen_sha256": sha(max_screen.read_bytes())}
    summary = {"scope": "guest-installed combined EVOP runner; emulator only",
               "source_flash_sha256": sha(base), "valid_code_bytes": built["code_bytes"],
               "results": results, "output": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
