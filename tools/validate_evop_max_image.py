"""Exercise a near-limit linked EVOP image on disposable installed flash."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT, audit
from build_evo_program import build
from probe_evop_runner import boot, launch
from validate_archive_wrap import HOME_SHA256, run
from validate_evop_archive_replace import compact


DEFAULT_FLASH = ROOT / ".build/resident-gc-final-gc-h93hjir2/working.flash"
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
PAD_SIZE = 32564


def program_source(size: int) -> str:
    return (
        '#include "evo_program.h"\n'
        f'static volatile uint8_t pad[{size}];\n'
        'int32_t evo_entry(const evo_program_api_v1 *api, '
        'const uint8_t *event, void *out) {\n'
        '  (void)out;\n'
        '  if (!api || !event) return EVO_PROGRAM_BAD_ARGUMENT;\n'
        '  if (event[0]) {\n'
        f'    uint32_t clear = pad[0] | pad[{size - 1}];\n'
        '    pad[0] = 0x5a;\n'
        f'    pad[{size - 1}] = 0xa5;\n'
        '    evo_fill_rect(api, 0, 0, api->width, api->height, '
        'clear ? 0xf800u : 0x07e0u);\n'
        '    return EVO_PROGRAM_CONTINUE;\n'
        '  }\n'
        '  if (evo_key_token(event) == 0xe004u) {\n'
        f'    uint32_t kept = pad[0] == 0x5a && pad[{size - 1}] == 0xa5;\n'
        '    evo_fill_rect(api, 0, 0, api->width, api->height, '
        'kept ? 0x07ffu : 0xf800u);\n'
        '  }\n'
        '  return evo_key_token(event) == 0xe0c8u '
        '? EVO_PROGRAM_EXIT : EVO_PROGRAM_CONTINUE;\n'
        '}\n'
    )


def assert_green(image, label: str) -> None:
    if image.getpixel((100, 100)) != (0, 255, 0):
        raise RuntimeError(f"{label}: near-limit BSS did not start zeroed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-flash", type=Path, default=DEFAULT_FLASH)
    args = parser.parse_args()
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT / "target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="evop-max-image-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(args.installed_flash, flash)
    signed = flash.read_bytes()[SIGNED]

    source = output / "program.c"
    source.write_text(program_source(PAD_SIZE), encoding="ascii")
    carrier = output / "MAXIMAGE.py"
    built = build(source, output / "MAXIMAGE.evop", carrier, linked=True)
    if built["code_bytes"] != 32768:
        raise RuntimeError(f"maximum image size: {built['code_bytes']}")

    oversized = output / "oversized.c"
    oversized.write_text(program_source(33000), encoding="ascii")
    try:
        build(oversized, output / "oversized.evop", linked=True)
    except ValueError as exc:
        if "32768 bytes" not in str(exc):
            raise
    else:
        raise RuntimeError("builder accepted an image larger than 32 KiB")

    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "MAXIMAGE", str(output / "sent.state"), "--archive")
    home = boot(output, "home", cli, bundle, flash)
    assert_green(launch(output, "first", cli, bundle, flash, home,
                        "down down down down enter wait=300"), "first launch")
    up = launch(output, "up", cli, bundle, flash, output / "first.state",
                "up wait=300")
    if up.getpixel((100, 100)) != (0, 255, 255):
        raise RuntimeError("near-limit BSS did not persist across callbacks")
    launch(output, "exit", cli, bundle, flash, output / "up.state",
           "yequ wait=300")
    if hashlib.sha256((output / "exit.png").read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("near-limit program did not return to Home")
    cold = boot(output, "cold", cli, bundle, flash)
    assert_green(launch(output, "reopen", cli, bundle, flash, cold,
                        "down down down down enter wait=300"), "cold relaunch")
    compact(output, "near-limit", cli, bundle, flash,
            output / "reopen.state")
    after_gc = boot(output, "after-gc", cli, bundle, flash)
    assert_green(launch(output, "gc-reopen", cli, bundle, flash, after_gc,
                        "down down down down enter wait=300"), "post-GC relaunch")
    launch(output, "gc-exit", cli, bundle, flash, output / "gc-reopen.state",
           "yequ wait=300")
    if hashlib.sha256((output / "gc-exit.png").read_bytes()).hexdigest() != HOME_SHA256:
        raise RuntimeError("near-limit program did not return Home after GC")
    if flash.read_bytes()[SIGNED] != signed:
        raise RuntimeError("near-limit trial changed signed images")
    summary = {"image_bytes": built["code_bytes"],
               "max_supported_bytes": 32768,
               "oversized_build_refused": True,
               "last_bss_byte_retained_between_callbacks": True,
               "first_cold_and_post_gc_launches": True,
               "signed_images_unchanged": True,
               "scope": "disposable installed-hook emulator flash only",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
