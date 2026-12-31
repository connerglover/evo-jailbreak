"""Refuse an existing user Archive name before a banked EVOP blob write."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from evo_sdk import build, init
from probe_evop_runner import boot, launch
from validate_archive_wrap import run


SOURCE = r'''
#include "evo_program.h"
#include "evo_save.h"
#include "evo_save_blob.h"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)out;
    if (!api || !event) return EVO_PROGRAM_BAD_ARGUMENT;
    static const uint8_t value[1] = {0x42u};
    int32_t written = evo_save_blob_write("BLB", value, 1u);
    int32_t read = evo_save_blob_read("BLB", 0, 0);
    evo_fill_rect(api, 0, 0, api->width, api->height,
                  written == EVO_SAVE_CONFLICT && read == EVO_SAVE_CONFLICT ?
                  0x07e0u : 0xf800u);
    return EVO_PROGRAM_CONTINUE;
}
'''


def main() -> None:
    installed = ROOT / ".build/resident-gc-final-gc-h93hjir2/working.flash"
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    with tempfile.TemporaryDirectory(prefix="evop-blob-collision-", dir=ROOT / ".build") as raw:
        output = Path(raw)
        flash = output / "working.flash"
        shutil.copyfile(installed, flash)
        project = output / "BLCONF"
        init(project, "BLCONF")
        (project / "src/main.c").write_text(SOURCE, encoding="ascii")
        manifest = project / "evo_project.json"
        settings = json.loads(manifest.read_text(encoding="utf-8"))
        settings["libraries"] = ["archive_blob_save"]
        manifest.write_text(json.dumps(settings), encoding="utf-8")
        build(project, linked=True)
        run(output / "send-app.txt", str(sender), str(bundle), str(flash),
            str(project / "build/BLCONF.py"), "BLCONF",
            str(output / "sent-app.state"), "--archive")
        user = output / "BLBMA.py"
        user_bytes = b"# EXISTING USER BLBMA\r\n"
        user.write_bytes(user_bytes)
        run(output / "send-user.txt", str(sender), str(bundle), str(flash),
            str(user), "BLBMA", str(output / "sent-user.state"), "--archive")
        before = flash.read_bytes()
        matches = [record for record in entries(before)
                   if record.name == "BLBMA" and record.status == 255]
        if len(matches) != 1 or matches[0].type_id != 17:
            raise AssertionError("the user name collision was not installed")
        user_payload = before[16 + matches[0].data:16 + matches[0].header]
        home = boot(output, "home", cli, bundle, flash)
        after_boot = flash.read_bytes()
        screen = launch(output, "collision", cli, bundle, flash, home,
                        "down down down down enter wait=300")
        if screen.getpixel((100, 100)) != (0, 255, 0):
            raise AssertionError("the guest did not report a read/write conflict")
        after = flash.read_bytes()
        if after[16 + 0x380000:16 + 0x680000] != after_boot[16 + 0x380000:16 + 0x680000] or \
                after[16 + 0x680000:] != after_boot[16 + 0x680000:]:
            changed = [hex(i - 16) for i, (old, new) in enumerate(zip(after_boot, after))
                       if old != new and i >= 16 + 0x680000]
            raise AssertionError(f"collision attempt changed signed images or Archive: {changed[:16]}")
        if after[16 + matches[0].data:16 + matches[0].header] != user_payload:
            raise AssertionError("collision attempt changed user data")
        if any(record.name.startswith("BLBA") for record in entries(after)):
            raise AssertionError("collision attempt staged a blob chunk")
        print("existing BLBMA refused before write; user Archive and signed images unchanged")
        print("disposable emulator only")


if __name__ == "__main__":
    main()
