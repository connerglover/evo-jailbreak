"""Exercise same-name EVOP replacement and deletion on disposable emulator flash."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from package_resident_bundle_transfer import archived_wrapper, load_client
from probe_evop_runner import boot, launch
from validate_archive_wrap import run


SOURCE = ROOT / ".build/guest-resident-bundle-vrekj17a/working.flash"
NAME = "LIFETST"


def record_statuses(flash: bytes) -> list[int]:
    return [entry.status for entry in entries(flash) if entry.name == NAME]


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-lifecycle-", dir=ROOT / ".build"))
    client = load_client()
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    original = flash.read_bytes()
    original_signed = original[16 + 0x380000:16 + 0x680000]
    original_hooks = [(entry.name, entry.length, entry.status)
                      for entry in entries(original)
                      if entry.name in ("GCFIXC", "GCFIXD")]
    colors = []
    for index, (source, expected) in enumerate(
            (("color_toggle.c", (0, 0, 165)),
             ("green_panel.c", (0, 255, 0)))):
        carrier = output / f"carrier-{index}.py"
        build(ROOT / "sdk/examples" / source,
              output / f"program-{index}.evop", carrier)
        wrapper = output / f"carrier-{index}.8py2"
        wrapper.write_bytes(archived_wrapper(client, NAME,
                                             carrier.read_bytes()))
        run(output / f"send-{index}.txt", str(sender), str(bundle), str(flash),
            str(wrapper), NAME, str(output / f"send-{index}.state"),
            "--native-file")
        current = flash.read_bytes()
        expected_statuses = [255] if index == 0 else [0, 255]
        if (record_statuses(current) != expected_statuses or
                current[16 + 0x380000:16 + 0x680000] != original_signed):
            raise RuntimeError(f"transfer {index} did not replace one active carrier")
        home = boot(output, f"home-{index}", cli, bundle, flash)
        image = launch(output, f"open-{index}", cli, bundle, flash, home,
                       "down down down down enter wait=300")
        color = image.getpixel((10, 10))
        if color != expected:
            raise RuntimeError(f"transfer {index} opened {color}, expected {expected}")
        colors.append(color)
    before_delete = flash.read_bytes()
    run(output / "delete.txt", str(sender), str(bundle), str(flash),
        str(wrapper), NAME, str(output / "delete.state"), "--delete-native")
    deleted = flash.read_bytes()
    if (record_statuses(deleted) != [0, 0] or
            deleted[16 + 0x380000:16 + 0x680000] != original_signed or
            [(entry.name, entry.length, entry.status) for entry in entries(deleted)
             if entry.name in ("GCFIXC", "GCFIXD")] != original_hooks):
        raise RuntimeError("deletion changed the hook or left an active carrier")
    archive_before = before_delete[16 + 0x680000:16 + 0x1000000]
    archive_after = deleted[16 + 0x680000:16 + 0x1000000]
    if sum(a != b for a, b in zip(archive_before, archive_after)) != 1:
        raise RuntimeError("deletion changed more than one Archive status byte")
    home = boot(output, "home-deleted", cli, bundle, flash)
    fallback = launch(output, "fallback", cli, bundle, flash, home,
                      "down down down down enter wait=300")
    if fallback.getpixel((10, 10)) != (0, 0, 165):
        raise RuntimeError("removed carrier did not restore EvoColor fallback")
    run(output / "restore.txt", str(sender), str(bundle), str(flash),
        str(wrapper), NAME, str(output / "restore.state"), "--native-file")
    restored_flash = flash.read_bytes()
    if (record_statuses(restored_flash) != [0, 0, 255] or
            restored_flash[16 + 0x380000:16 + 0x680000] != original_signed):
        raise RuntimeError("restored carrier changed hooks or signed images")
    restored_home = boot(output, "home-restored", cli, bundle, flash)
    restored = launch(output, "open-restored", cli, bundle, flash,
                      restored_home, "down down down down enter wait=300")
    if restored.getpixel((10, 10)) != (0, 255, 0):
        raise RuntimeError("restored carrier did not reopen the saved program")
    result = {"output": str(output), "same_name_statuses": [0, 0],
              "first_and_updated_colors": colors,
              "fallback_after_remove": True,
              "guest_restored_after_remove": True,
              "hook_and_signed_images_unchanged": True,
              "scope": "guest USB on disposable emulator flash"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
