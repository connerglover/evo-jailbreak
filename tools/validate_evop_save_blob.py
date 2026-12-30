"""Exercise a banked 1,020-byte EVOP save on disposable emulator flash."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile
import zlib

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from probe_evop_runner import boot, launch
from validate_archive_wrap import run
from validate_evop_archive_replace import compact
from validate_evop_save import check, expected_record


DEFAULT_FLASH = ROOT / ".build/resident-gc-final-gc-h93hjir2/working.flash"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
ARCHIVE = slice(16 + 0x680000, 16 + 0x1000000)
MAX_BYTES = 1020
FIRST = bytes((index ^ 0x5a) & 255 for index in range(MAX_BYTES))
SECOND = bytes((index ^ 0xa5) & 255 for index in range(MAX_BYTES))
SHORT = bytes((index ^ 0x3c) & 255 for index in range(513))

SOURCE = r'''
#include "evo_program.h"
#include "evo_save.h"
#include "evo_save_blob.h"

static uint8_t value[EVO_SAVE_BLOB_MAX_BYTES + 1u];

static void pattern(uint8_t mask, uint32_t length) {
    for (uint32_t at = 0; at < length; ++at)
        value[at] = (uint8_t)at ^ mask;
}

static uint16_t state_color(void) {
    int32_t length = evo_save_blob_read("BLB", 0, 0);
    if (length == EVO_SAVE_CONFLICT) {
        value[0] = 0x77u;
        return evo_save_blob_read("BLB", value, sizeof(value)) ==
                   EVO_SAVE_CONFLICT && value[0] == 0x77u ? 0xf800u : 0xf81fu;
    }
    if (length != 1020 && length != 513) return 0xf800u;
    value[0] = 0x77u;
    if (evo_save_blob_read("BLB", value, (uint32_t)length - 1u) !=
            EVO_SAVE_INVALID || value[0] != 0x77u ||
            evo_save_blob_read("BLB", value, sizeof(value)) != length)
        return 0xf800u;
    uint32_t first = length == 1020, second = first, short_value = length == 513;
    for (uint32_t at = 0; at < (uint32_t)length; ++at) {
        first &= value[at] == ((uint8_t)at ^ 0x5au);
        second &= value[at] == ((uint8_t)at ^ 0xa5u);
        short_value &= value[at] == ((uint8_t)at ^ 0x3cu);
    }
    return first ? 0x07e0u : second ? 0x07ffu :
           short_value ? 0xffe0u : 0xf800u;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1) || !event)
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event[0]) {
        if (evo_save_blob_write("BLB", value,
                                EVO_SAVE_BLOB_MAX_BYTES + 1u) != EVO_SAVE_INVALID)
            return EVO_PROGRAM_BAD_ARGUMENT;
        if (evo_save_blob_read("BLB", 0, 0) == EVO_SAVE_NOT_FOUND) {
            pattern(0x5au, EVO_SAVE_BLOB_MAX_BYTES);
            if (evo_save_blob_write("BLB", value,
                                    EVO_SAVE_BLOB_MAX_BYTES) < 0)
                return EVO_PROGRAM_BAD_ARGUMENT;
        }
    } else if (evo_key_token(event) == 0xe004u) {
        pattern(0xa5u, EVO_SAVE_BLOB_MAX_BYTES);
        if (evo_save_blob_write("BLB", value,
                                EVO_SAVE_BLOB_MAX_BYTES) < 0)
            return EVO_PROGRAM_BAD_ARGUMENT;
    } else if (evo_key_token(event) == 0xe005u) {
        pattern(0x3cu, 513u);
        if (evo_save_blob_write("BLB", value, 513u) < 0)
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
        raise RuntimeError(f"{label}: blob read returned the wrong value")


def root(bank: int, value: bytes) -> bytes:
    return b"EVB1" + bytes((bank,)) + len(value).to_bytes(2, "little") + \
           zlib.crc32(value).to_bytes(4, "little")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path, default=DEFAULT_FLASH)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-save-blob-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash, flash)
    signed = flash.read_bytes()[SIGNED]
    source = output / "blob.c"
    source.write_text(SOURCE, encoding="ascii")
    carrier = output / "BLBAPP.py"
    built = build([source, ROOT / "sdk/evo_archive_write.c",
                   ROOT / "sdk/evo_archive_replace.c", ROOT / "sdk/evo_save.c",
                   ROOT / "sdk/evo_save_blob.c"], output / "BLBAPP.evop",
                  carrier, linked=True)
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "BLBAPP", str(output / "sent.state"), "--archive")
    home = boot(output, "home", cli, bundle, flash)
    expect_color(launch(output, "first", cli, bundle, flash, home,
                        "down down down down enter wait=300"),
                 (0, 255, 0), "first full bank")
    first = flash.read_bytes()
    for chunk in range(4):
        check(first, f"BLBA{chr(65 + chunk)}A", 1,
              FIRST[chunk * 255:(chunk + 1) * 255])
    check(first, "BLBMA", 1, root(0, FIRST))

    # Keep the EVS1 chunk checksum valid while changing its value. The blob
    # root CRC must reject the assembled value without touching the caller's
    # destination or changing flash on a read.
    corrupt_flash = output / "corrupt.flash"
    corrupt = bytearray(first)
    damaged = bytes((FIRST[0] ^ 1,)) + FIRST[1:255]
    damaged_data, damaged_header, _ = expected_record("BLBAAA", 1, damaged)
    chunk_entry = next(entry for entry in entries(corrupt)
                       if entry.name == "BLBAAA" and entry.status == 255)
    if (len(damaged_data) != chunk_entry.length or
            corrupt[16 + chunk_entry.header:16 + chunk_entry.header + 44] !=
            damaged_header):
        raise RuntimeError("corrupt-control chunk shape changed")
    corrupt[16 + chunk_entry.data:16 + chunk_entry.header] = damaged_data
    corrupt_flash.write_bytes(corrupt)
    corrupt_home = boot(output, "corrupt-home", cli, bundle, corrupt_flash)
    expect_color(launch(output, "corrupt-open", cli, bundle,
                        corrupt_flash, corrupt_home,
                        "down down down down enter wait=300"),
                 (255, 0, 0), "root CRC conflict")
    corrupt_after = corrupt_flash.read_bytes()
    if (corrupt_after[ARCHIVE] != corrupt[ARCHIVE] or
            corrupt_after[SIGNED] != corrupt[SIGNED]):
        raise RuntimeError("corrupt blob read changed Archive or signed images")

    # Model interruption after the first inactive-bank chunk but before the
    # root publication. A cold boot must still select the complete old bank;
    # the next guest write must finish the same new bank without conflict.
    interrupted_flash = output / "interrupted.flash"
    staged = bytearray(first)
    free = entries(staged)[-1].data - 44
    chunk_data, chunk_header, _ = expected_record("BLBBAA", 1, SECOND[:255])
    start = free - len(chunk_data)
    if staged[16 + start:16 + free + 44] != \
            b"\xff" * (len(chunk_data) + 44):
        raise RuntimeError("interrupted chunk target is not erased")
    staged[16 + start:16 + free] = chunk_data
    staged[16 + free:16 + free + 44] = chunk_header
    interrupted_flash.write_bytes(staged)
    check(staged, "BLBBAA", 1, SECOND[:255])
    interrupted_home = boot(output, "interrupted-home", cli, bundle,
                            interrupted_flash)
    expect_color(launch(output, "interrupted-open", cli, bundle,
                        interrupted_flash, interrupted_home,
                        "down down down down enter wait=300"),
                 (0, 255, 0), "old bank after interrupted new chunk")
    if interrupted_flash.read_bytes()[SIGNED] != signed:
        raise RuntimeError("interrupted-bank read changed signed images")
    expect_color(launch(output, "interrupted-resume", cli, bundle,
                        interrupted_flash, output / "interrupted-open.state",
                        "up wait=300"),
                 (0, 255, 255), "resume inactive-bank update")
    check(interrupted_flash.read_bytes(), "BLBMB", 2, root(1, SECOND))

    cold = boot(output, "cold", cli, bundle, flash)
    expect_color(launch(output, "cold-open", cli, bundle, flash, cold,
                        "down down down down enter wait=300"),
                 (0, 255, 0), "cold full-bank read")
    expect_color(launch(output, "update", cli, bundle, flash,
                        output / "cold-open.state", "up wait=300"),
                 (0, 255, 255), "second full bank")
    second = flash.read_bytes()
    for chunk in range(4):
        check(second, f"BLBB{chr(65 + chunk)}A", 1,
              SECOND[chunk * 255:(chunk + 1) * 255])
    check(second, "BLBMB", 2, root(1, SECOND))
    compact(output, "blob", cli, bundle, flash, output / "update.state")
    gc_home = boot(output, "gc-home", cli, bundle, flash)
    expect_color(launch(output, "gc-open", cli, bundle, flash, gc_home,
                        "down down down down enter wait=300"),
                 (0, 255, 255), "post-GC full-bank read")
    expect_color(launch(output, "short-update", cli, bundle, flash,
                        output / "gc-open.state", "down wait=300"),
                 (255, 255, 0), "shorter bank update")
    after = flash.read_bytes()
    check(after, "BLBMA", 3, root(0, SHORT))
    for chunk in range(3):
        check(after, f"BLBA{chr(65 + chunk)}B", 2,
              SHORT[chunk * 255:(chunk + 1) * 255])
    check(after, "BLBADA", 1, FIRST[765:1020])
    if after[SIGNED] != signed:
        raise RuntimeError("blob save changed signed images")
    summary = {"saved_bytes": MAX_BYTES, "bank_switches": 2,
               "shorter_update_bytes": len(SHORT),
               "interrupted_inactive_bank_preserved_old_value": True,
               "interrupted_inactive_bank_resumed": True,
               "corrupt_chunk_refused_without_flash_change": True,
               "cold_boot_and_post_gc_reads": True,
               "signed_images_unchanged": True,
               "program_image_bytes": built["code_bytes"],
               "scope": "disposable installed-hook emulator flash only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
