"""Exercise the 255-byte EVOP save boundary on disposable installed flash."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from probe_evop_runner import boot, launch
from validate_archive_wrap import run
from validate_evop_archive_replace import compact
from validate_evop_save import check


DEFAULT_FLASH = ROOT / ".build/resident-gc-final-gc-h93hjir2/working.flash"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
VALUE_A = bytes((index ^ 0x5a) & 255 for index in range(255))
VALUE_B = bytes((index ^ 0xa5) & 255 for index in range(255))

SOURCE = r'''
#include "evo_program.h"
#include "evo_save.h"

static uint8_t value[256];

static void pattern(uint8_t mask) {
    for (uint32_t at = 0; at < EVO_SAVE_MAX_BYTES; ++at)
        value[at] = (uint8_t)at ^ mask;
}

static uint16_t state_color(void) {
    if (evo_save_read("BIGSAVE", 0, 0) != 255 ||
            evo_save_read("BIGSAVE", value, 254) != EVO_SAVE_INVALID ||
            evo_save_read("BIGSAVE", value, sizeof(value)) != 255)
        return 0xf800u;
    uint32_t first = 1, second = 1;
    for (uint32_t at = 0; at < EVO_SAVE_MAX_BYTES; ++at) {
        first &= value[at] == ((uint8_t)at ^ 0x5au);
        second &= value[at] == ((uint8_t)at ^ 0xa5u);
    }
    return first ? 0x07e0u : second ? 0x07ffu : 0xf800u;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1) || !event)
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event[0]) {
        if (evo_save_write("BIGSAVE", value, sizeof(value)) != EVO_SAVE_INVALID)
            return EVO_PROGRAM_BAD_ARGUMENT;
        if (evo_save_read("BIGSAVE", 0, 0) == EVO_SAVE_NOT_FOUND) {
            pattern(0x5au);
            if (evo_save_write("BIGSAVE", value, EVO_SAVE_MAX_BYTES) < 0)
                return EVO_PROGRAM_BAD_ARGUMENT;
        }
    } else if (evo_key_token(event) == 0xe004u ||
               evo_key_token(event) == 0xe005u) {
        pattern(evo_key_token(event) == 0xe004u ? 0xa5u : 0x5au);
        if (evo_save_write("BIGSAVE", value, EVO_SAVE_MAX_BYTES) < 0)
            return EVO_PROGRAM_BAD_ARGUMENT;
    } else if (evo_key_token(event) == 0xe0c8u) {
        return EVO_PROGRAM_EXIT;
    }
    evo_fill_rect(api, 0, 0, api->width, api->height, state_color());
    return EVO_PROGRAM_CONTINUE;
}
'''


def expect_color(image, rgb: tuple[int, int, int], label: str) -> None:
    if image.getpixel((100, 100)) != rgb:
        raise RuntimeError(f"{label}: saved bytes were not restored")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path, default=DEFAULT_FLASH)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-save-max-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash, flash)
    signed = flash.read_bytes()[SIGNED]
    source = output / "save.c"
    source.write_text(SOURCE, encoding="ascii")
    carrier = output / "BIGSAVE.py"
    built = build([source, ROOT / "sdk/evo_archive_write.c",
                   ROOT / "sdk/evo_archive_replace.c", ROOT / "sdk/evo_save.c"],
                  output / "BIGSAVE.evop", carrier, linked=True)
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "BIGSAVE", str(output / "sent.state"), "--archive")

    home = boot(output, "home", cli, bundle, flash)
    expect_color(launch(output, "first", cli, bundle, flash, home,
                        "down down down down enter wait=300"),
                 (0, 255, 0), "first save")
    check(flash.read_bytes(), "BIGSAVEA", 1, VALUE_A)
    cold = boot(output, "cold", cli, bundle, flash)
    expect_color(launch(output, "cold-open", cli, bundle, flash, cold,
                        "down down down down enter wait=300"),
                 (0, 255, 0), "cold read")
    expect_color(launch(output, "update", cli, bundle, flash,
                        output / "cold-open.state", "up wait=300"),
                 (0, 255, 255), "255-byte update")
    before_gc = flash.read_bytes()
    check(before_gc, "BIGSAVEA", 1, VALUE_A, status=0)
    check(before_gc, "BIGSAVEB", 2, VALUE_B)
    compact(output, "save-max", cli, bundle, flash, output / "update.state")
    check(flash.read_bytes(), "BIGSAVEB", 2, VALUE_B)
    gc_home = boot(output, "gc-home", cli, bundle, flash)
    expect_color(launch(output, "gc-open", cli, bundle, flash, gc_home,
                        "down down down down enter wait=300"),
                 (0, 255, 255), "post-GC read")
    expect_color(launch(output, "gc-update", cli, bundle, flash,
                        output / "gc-open.state", "down wait=300"),
                 (0, 255, 0), "post-GC update")
    after = flash.read_bytes()
    check(after, "BIGSAVEB", 2, VALUE_B, status=0)
    check(after, "BIGSAVEA", 3, VALUE_A)
    if after[SIGNED] != signed:
        raise RuntimeError("255-byte save trial changed signed images")
    summary = {"saved_bytes": 255, "first_cold_and_post_gc_reads": True,
               "two_slot_updates": 2, "signed_images_unchanged": True,
               "program_image_bytes": built["code_bytes"],
               "scope": "disposable installed-hook emulator flash only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
