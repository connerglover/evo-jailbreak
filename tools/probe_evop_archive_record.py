"""Append one valid Archive record from EVOP on disposable emulator flash."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from archive_python_record import encode
from build_evo_program import build
from probe_current_icon_gc import records
from probe_evop_runner import boot, launch
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"
NAME = "EVSAVE"
SOURCE = b"#EVOP SAVE 1\n  "
GC_MENU_PIXELS = "0b683c4a6444fe7cfa001620c1134c8e09fe160f1e8436f3ea188ad38fe420d4"
GC_DONE_PIXELS = "5033667f02fb900766de6a5c3b5b36030de4c8088654c9eb946e71d14bd42dfc"


def screen_pixels(path: Path) -> str:
    image = Image.open(path).convert("RGB")
    # The battery indicator changes with guest run time; exclude those pixels.
    image.paste((0, 0, 0), (294, 0, 304, 11))
    return hashlib.sha256(image.tobytes()).hexdigest()
PROBE = r'''
#include "evo_program.h"

#define FLASH_WRITE ((uint32_t (*)(uint32_t, const void *, uint32_t))0x001038a9u)
#define ARCHIVE_FLOOR 0x00680000u
#define ARCHIVE_TOP 0x00ffffd4u
#define MAGIC 0x23455432u

static const uint32_t wanted_data[] = { @DATA@ };
static const uint32_t wanted_header[] = { @HEADER@ };

static int match(const volatile uint32_t *where, const uint32_t *wanted,
                 uint32_t count) {
    for (uint32_t at = 0; at < count; ++at)
        if (where[at] != wanted[at]) return 0;
    return 1;
}

/* Accept only an expected prefix and a completely erased remainder. */
static int stage(uint32_t target, const uint32_t *wanted, uint32_t count) {
    volatile uint32_t *where = (volatile uint32_t *)(uintptr_t)target;
    uint32_t first = 0;
    while (first < count && where[first] == wanted[first]) ++first;
    for (uint32_t at = first; at < count; ++at)
        if (where[at] != 0xffffffffu) return 0;
    if (first < count) {
        if (!FLASH_WRITE(target + first * 4u, wanted + first,
                         (count - first) * 4u)) return 0;
    }
    return match(where, wanted, count);
}

static int append(void) {
    if (*(volatile uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u) return 0;
    uint32_t cursor = ARCHIVE_TOP;
    for (uint32_t index = 0; index < 2048u; ++index) {
        if (cursor < ARCHIVE_FLOOR + 44u) return 0;
        const volatile uint32_t *header =
            (const volatile uint32_t *)(uintptr_t)cursor;
        if (header[0] == 0xffffffffu) break;
        if (header[0] != MAGIC) return 0;
        uint32_t length = header[4];
        uint32_t padded = (length + 3u) & ~3u;
        if (!length || padded > cursor - ARCHIVE_FLOOR - 44u) return 0;
        if (((const volatile uint8_t *)header)[4] == 255u &&
                match(header + 7u, wanted_header + 7u, 4u)) {
            if (length != sizeof(wanted_data) ||
                    !match(header, wanted_header, 11u) ||
                    !match((const volatile uint32_t *)(uintptr_t)(cursor - length),
                           wanted_data, sizeof(wanted_data) / 4u)) return 0;
            return 1;
        }
        cursor -= padded + 44u;
    }
    if (cursor < ARCHIVE_FLOOR + sizeof(wanted_data) + 44u ||
            *(volatile uint32_t *)(uintptr_t)cursor != 0xffffffffu) return 0;
    uint32_t target = cursor - sizeof(wanted_data);
    /* Verify all stages before programming any of them. */
    const volatile uint32_t *data = (const volatile uint32_t *)(uintptr_t)target;
    const volatile uint32_t *header = (const volatile uint32_t *)(uintptr_t)cursor;
    uint32_t data_prefix = 1u, tail_prefix = 1u;
    for (uint32_t at = 0; at < sizeof(wanted_data) / 4u; ++at)
        if (data[at] != wanted_data[at] && data[at] != 0xffffffffu) return 0;
    for (uint32_t at = 1u; at < 11u; ++at)
        if (header[at] != wanted_header[at] && header[at] != 0xffffffffu) return 0;
    for (uint32_t at = 0; at < sizeof(wanted_data) / 4u; ++at)
        data_prefix &= data[at] == wanted_data[at];
    for (uint32_t at = 1u; at < 11u; ++at)
        tail_prefix &= header[at] == wanted_header[at];
    if (!data_prefix && header[1] != 0xffffffffu) return 0;
    if (!tail_prefix && header[0] != 0xffffffffu) return 0;
    if (!stage(target, wanted_data, sizeof(wanted_data) / 4u)) return 0;
    if (!stage(cursor + 4u, wanted_header + 1u, 10u)) return 0;
    if (!stage(cursor, wanted_header, 1u)) return 0;
    return match((const volatile uint32_t *)(uintptr_t)cursor,
                 wanted_header, 11u);
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0])
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      append() ? 0x07e0u : 0xf800u);
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-archive-record-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE_FLASH, flash)
    data, header = encode(NAME, SOURCE)
    if len(data) % 4 or len(header) != 44:
        raise RuntimeError("record encoding is not word aligned")
    words = lambda raw: ", ".join(f"0x{word:08x}u" for word in
                                   struct.unpack(f"<{len(raw)//4}I", raw))
    source = output / "probe.c"
    source.write_text(PROBE.replace("@DATA@", words(data))
                      .replace("@HEADER@", words(header)), encoding="ascii")
    carrier = output / "WRSAVE.py"
    build(source, output / "WRSAVE.evop", carrier, linked=True)
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "WRSAVE", str(output / "sent.state"), "--archive")
    before = flash.read_bytes()
    prior = records(before)
    home = boot(output, "home", cli, bundle, flash)
    opened = launch(output, "open", cli, bundle, flash, home,
                    "down down down down enter wait=300")
    after = flash.read_bytes()
    now = records(after)
    entry = now.get(NAME)
    if opened.getpixel((100, 100)) != (0, 255, 0) or not entry or \
            entry["status"] != 255 or entry["length"] != len(data) or \
            after[16 + entry["data"]:16 + entry["header"]] != data or \
            after[16 + entry["header"]:16 + entry["header"] + 44] != header or \
            len(now) != len(prior) + 1:
        raise RuntimeError("EVOP did not append an exact active Archive record")
    signed = slice(16 + 0x380000, 16 + 0x680000)
    if after[signed] != before[signed]:
        raise RuntimeError("signed images changed during EVOP append")
    cold = boot(output, "cold", cli, bundle, flash)
    retry = launch(output, "retry", cli, bundle, flash, cold,
                   "down down down down enter wait=300")
    retried = flash.read_bytes()
    if retry.getpixel((100, 100)) != (0, 255, 0) or \
            retried[16 + 0x680000:16 + 0x1000000] != after[16 + 0x680000:16 + 0x1000000] or \
            retried[signed] != after[signed]:
        raise RuntimeError("Archive record did not survive cold boot without an Archive rewrite")
    menu = run(output / "gc-menu.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(output / "retry.state"),
               "--keys", "yequ wait=300 2nd 0 " + "down " * 94 + "enter enter wait=300",
               "--max-cycles", "2400000000", "--save-state", str(output / "gc-menu.state"),
               "--screenshot", str(output / "gc-menu.png"))
    if "resets: 0 " not in menu or \
            screen_pixels(output / "gc-menu.png") != GC_MENU_PIXELS:
        raise RuntimeError("GC confirmation did not open")
    previous_payloads = {(name, before[16 + info["data"]:16 + info["header"]])
                         for name, info in prior.items() if info["status"] == 255}
    done = run(output / "gc-done.txt", str(cli), "run", str(bundle),
               "--flash-file", str(flash), "--load-state", str(output / "gc-menu.state"),
               "--keys", "down enter wait=1000", "--max-cycles", "1000000000",
               "--save-state", str(output / "gc-done.state"),
               "--screenshot", str(output / "gc-done.png"))
    compacted = flash.read_bytes()
    moved = records(compacted).get(NAME)
    after_payloads = {(name, compacted[16 + info["data"]:16 + info["header"]])
                      for name, info in records(compacted).items() if info["status"] == 255}
    if "resets: 0 " not in done or \
            screen_pixels(output / "gc-done.png") != GC_DONE_PIXELS or \
            not moved or moved["status"] != 255 or \
            compacted[16 + moved["data"]:16 + moved["header"]] != data or \
            not previous_payloads <= after_payloads or compacted[signed] != after[signed]:
        raise RuntimeError("GC changed the EVOP record or a prior active payload")
    post_gc_home = boot(output, "post-gc-home", cli, bundle, flash)
    post_gc = launch(output, "post-gc-open", cli, bundle, flash, post_gc_home,
                     "down down down down enter wait=300")
    if post_gc.getpixel((100, 100)) != (0, 255, 0) or \
            flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != \
            compacted[16 + 0x680000:16 + 0x1000000]:
        raise RuntimeError("EVOP record did not survive GC and a fresh boot")
    directory = run(output / "directory.txt", str(sender), str(bundle), str(flash),
                    str(output / "directory.cbor"), "UNUSED",
                    str(output / "directory.state"), "--app-directory")
    if f"{NAME} type=15 archived=true" not in directory or \
            flash.read_bytes()[16 + 0x680000:16 + 0x1000000] != \
            compacted[16 + 0x680000:16 + 0x1000000]:
        raise RuntimeError("OS directory did not recognize the archived EVOP record")
    summary = {"record": NAME, "record_length": len(data),
               "record_header_before_gc": f"0x{entry['header']:08x}",
               "record_header_after_gc": f"0x{moved['header']:08x}",
               "cold_retry_without_archive_change": True,
               "gc_preserved_record_and_prior_active_payloads": True,
               "post_gc_cold_launch": True,
               "os_directory_lists_archived_python_record": True,
               "signed_images_unchanged": True,
               "scope": "disposable emulator only; fixed archived Python record, not a general save API",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
