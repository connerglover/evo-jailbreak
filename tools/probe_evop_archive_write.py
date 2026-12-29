"""Probe a guarded four-byte Archive write from an EVOP App in the emulator."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from probe_evop_runner import boot, launch
from validate_archive_wrap import run


SOURCE_FLASH = ROOT / ".build/guest-resident-upgrade-lipt786_/working.flash"
PROBE = r'''
#include "evo_program.h"

#define MARKER 0x31535645u
#define FLASH_WRITE ((uint32_t (*)(uint32_t, const void *, uint32_t))0x001038a9u)

static int guarded_marker(void) {
    if (*(volatile uint32_t *)0x00382504u != 0xf0002500u ||
            *(volatile uint32_t *)0x00384a5cu != 0xb08db5f0u)
        return 0;
    uint32_t cursor = 0x00ffffd4u;
    for (uint32_t index = 0; index < 2048u; ++index) {
        if (cursor < 0x00680000u + 44u) return 0;
        const volatile uint32_t *header =
            (const volatile uint32_t *)(uintptr_t)cursor;
        if (header[0] == 0xffffffffu) break;
        uint32_t length = header[4];
        if (header[0] != 0x23455432u ||
                !length || length > cursor - 0x00680000u)
            return 0;
        uint32_t padded = (length + 3u) & ~3u;
        if (padded > cursor - 0x00680000u - 44u) return 0;
        cursor -= padded + 44u;
    }
    if (cursor < 0x00680000u + 512u ||
            *(volatile uint32_t *)(uintptr_t)cursor != 0xffffffffu)
        return 0;
    uint32_t target = cursor - 128u;
    for (uint32_t at = cursor - 512u; at < cursor; at += 4u) {
        uint32_t value = *(volatile uint32_t *)(uintptr_t)at;
        if (at == target && value == MARKER) continue;
        if (value != 0xffffffffu) return 0;
    }
    if (*(volatile uint32_t *)(uintptr_t)target == MARKER) return 1;
    uint32_t marker = MARKER;
    if (!FLASH_WRITE(target, &marker, 4u)) return 0;
    return *(volatile uint32_t *)(uintptr_t)target == MARKER;
}

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || api->magic != EVO_PROGRAM_API_MAGIC ||
            api->size < sizeof(evo_program_api_v1))
        return EVO_PROGRAM_BAD_ARGUMENT;
    if (event && event[0])
        evo_fill_rect(api, 0, 0, api->width, api->height,
                      guarded_marker() ? 0x07e0u : 0xf800u);
    if (evo_key_token(event) == 0xe0c8u) return EVO_PROGRAM_EXIT;
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-archive-write-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE_FLASH, flash)
    source = output / "probe.c"
    source.write_text(PROBE, encoding="ascii")
    carrier = output / "WRMARK.py"
    build(source, output / "WRMARK.evop", carrier, linked=True)
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "WRMARK", str(output / "sent.state"), "--archive")
    before = flash.read_bytes()
    home = boot(output, "home", cli, bundle, flash)
    try:
        screen = launch(output, "open", cli, bundle, flash, home,
                        "down down down down enter wait=300")
        rgb = screen.getpixel((100, 100))
        guest_reset = False
    except RuntimeError as exc:
        if "guest reset" not in str(exc):
            raise
        rgb = None
        guest_reset = True
    after = flash.read_bytes()
    changes = [at - 16 for at in range(16 + 0x680000, 16 + 0x1000000)
               if before[at] != after[at]]
    signed_same = before[16 + 0x380000:16 + 0x680000] == \
                  after[16 + 0x380000:16 + 0x680000]
    if (guest_reset or rgb != (0, 255, 0) or len(changes) != 4 or
            changes != list(range(changes[0], changes[0] + 4)) or not signed_same):
        raise RuntimeError("EVOP marker write exceeded its exact four-byte control")
    cold_home = boot(output, "after-write-home", cli, bundle, flash)
    retry = launch(output, "retry", cli, bundle, flash, cold_home,
                   "down down down down enter wait=300")
    retry_green = retry.getpixel((100, 100)) == (0, 255, 0)
    retried = flash.read_bytes()
    marker_at = 16 + changes[0]
    marker_survived = retried[marker_at:marker_at + 4] == after[marker_at:marker_at + 4]
    retry_archive_unchanged = retried[16 + 0x680000:16 + 0x1000000] == \
                              after[16 + 0x680000:16 + 0x1000000]
    retry_signed_unchanged = retried[16 + 0x380000:16 + 0x680000] == \
                             after[16 + 0x380000:16 + 0x680000]
    retry_other_changes = [at - 16 for at in range(16, len(after))
                           if after[at] != retried[at] and
                           not 0x380000 <= at - 16 < 0x1000000]
    if not retry_green or not marker_survived or not retry_archive_unchanged or not retry_signed_unchanged:
        raise RuntimeError("EVOP marker did not survive cold boot and retry")
    summary = {"screen_rgb": rgb, "guest_reset": guest_reset,
               "changed_archive_addresses": [f"0x{at:08x}" for at in changes],
               "cold_home": True, "retry_green": retry_green,
               "marker_survived": marker_survived,
               "retry_archive_unchanged": retry_archive_unchanged,
               "retry_signed_images_unchanged": retry_signed_unchanged,
               "retry_other_flash_change_count": len(retry_other_changes),
               "retry_other_flash_change_first": [f"0x{at:08x}" for at in retry_other_changes[:8]],
               "signed_images_unchanged": signed_same,
               "scope": "disposable emulator only; marker is not an Archive record",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
