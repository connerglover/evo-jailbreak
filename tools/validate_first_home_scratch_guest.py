"""Disposable first-Home scratch/EVOP recopy control for OS 7.1.0.4421.

Only host-prepared emulator flash copies are used. The archived test function
returns a constant and never writes flash or installs a calculator-side stage.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import tempfile

from PIL import Image

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import compile_payload
from build_evo_program import build as build_program
from probe_evop_runner import boot, launch
from probe_gc_boot_app import fixture
from probe_launcher_capacity import read_ram
from probe_raw_archive_payload_loader_guest import carrier, harmless_payload
from validate_archive_wrap import HOME_SHA256, run


SCRATCH = 0x20173000
SCRATCH_SIZE = 4096
MARKER = 0x20164840
PERSISTENT = slice(16 + 0x380000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def scratch_ram(cli: Path, bundle: Path, flash: Path, state: Path) -> bytes:
    # The emulator RSP reply has a practical packet limit below 4 KiB.
    chunks = {f"part-{i}": (SCRATCH + i, 256)
              for i in range(0, SCRATCH_SIZE, 256)}
    read = read_ram(cli, bundle, flash, state, chunks)
    return b"".join(read[f"part-{i}"] for i in range(0, SCRATCH_SIZE, 256))


def append(image: bytearray, data: bytes, header: bytes) -> tuple[int, int]:
    chain = entries(image)
    free = chain[-1].data - 44
    padded = (len(data) + 3) & ~3
    start = free - padded
    if image[16 + start:16 + free + 44] != b"\xff" * (padded + 44):
        raise RuntimeError("disposable Archive append target occupied")
    tail = bytearray(header)
    struct.pack_into("<I", tail, 16, len(data))
    image[16 + start:16 + free] = data.ljust(padded, b"\xff")
    image[16 + free:16 + free + 44] = tail
    return start, free


def handler_source(hex_at: int, count: int, expected_fnv: int) -> str:
    return f'''#include <stdint.h>
uint32_t evo_entry(void) {{
    volatile uint32_t *marker=(volatile uint32_t *)0x{MARKER:08x}u;
    const volatile uint8_t *src=(const volatile uint8_t *)0x{hex_at:08x}u;
    volatile uint8_t *dst=(volatile uint8_t *)0x{SCRATCH:08x}u;
    uint32_t fnv=0x811c9dc5u;
    for (uint32_t i=0; i<{count}u; ++i) {{
        if (src[0]!=92u || src[1]!='x') {{ *marker=0xe1u; return 0xe1u; }}
        uint32_t hi=src[2],lo=src[3];
        hi=hi>='0'&&hi<='9' ? hi-'0' : hi>='a'&&hi<='f' ? hi-'a'+10u : 256u;
        lo=lo>='0'&&lo<='9' ? lo-'0' : lo>='a'&&lo<='f' ? lo-'a'+10u : 256u;
        if (hi>15u || lo>15u) {{ *marker=0xe2u; return 0xe2u; }}
        uint32_t value=(hi<<4)|lo;
        fnv=(fnv^value)*0x01000193u;
        dst[i]=(uint8_t)value;
        src+=4;
    }}
    if (fnv!=0x{expected_fnv:08x}u) {{ *marker=0xe3u; return 0xe3u; }}
    __asm volatile("dsb\\n\\tisb" ::: "memory");
    uint32_t result=((uint32_t (*)(void))0x{SCRATCH+1:08x}u)();
    *marker=result;
    return result;
}}
'''


def hook_source(handler_at: int) -> str:
    original = (ROOT / "payload/archive_gc_boot.S").read_text(encoding="utf-8")
    needle = "    ldr r1,=0x20160001\n    str r1,[r0]\n#endif"
    if original.count(needle) != 1:
        raise RuntimeError("GCBOOT first-Home runner copy site changed")
    return original.replace(needle,
        "    ldr r1,=0x20160001\n    str r1,[r0]\n"
        "    /* Emulator-only scratch call, after runner is copied, before Home. */\n"
        f"    ldr r3,=0x{handler_at | 1:08x}\n    blx r3\n#endif")


def prepare(output: Path) -> tuple[Path, bytes, bytes, dict]:
    (output / "base").mkdir()
    flash, manifest = fixture(output / "base", runner=True)
    original = flash.read_bytes()
    base_records = entries(original)
    old = [item for item in base_records if item.name == "GCBOOT" and item.status == 255]
    if len(old) != 1 or old[0].length != 4096:
        raise RuntimeError("base GCBOOT fixture differs")
    image = bytearray(original)
    payload = harmless_payload(output, 42)
    carrier_data, carrier_head, offset = carrier("COMBA", payload)
    carrier_start, _ = append(image, carrier_data, carrier_head)
    hex_at = carrier_start + offset
    fnv = 0x811c9dc5
    for value in payload:
        fnv = ((fnv ^ value) * 0x01000193) & 0xffffffff
    handler_file = output / "scratch-handler.c"
    handler_file.write_text(handler_source(hex_at, len(payload), fnv), encoding="ascii")
    handler, _ = compile_payload(handler_file, output / "handler-build")
    if len(handler) > 2048 or len(handler) % 4:
        raise RuntimeError("scratch handler exceeds disposable GCBOOT extension")
    new_data = bytearray(image[16 + old[0].data:16 + old[0].header])
    new_data.extend(handler.ljust(2048, b"\xff"))
    new_start = (entries(image)[-1].data - 44) - len(new_data)
    hook_file = output / "scratch-hook.S"
    hook_file.write_text(hook_source(new_start + 4096), encoding="ascii")
    defines = (f"EVO_GC_TICK_WORDS={manifest['tick_bytes']//4}",
               f"EVO_GC_PROVIDER_WORDS={manifest['provider_bytes']//4}",
               f"EVO_GC_TITLE_OFFSET={manifest['title_offset']}",
               f"EVO_GC_TICK_OFFSET={manifest['tick_offset']}",
               f"EVO_GC_PROVIDER_OFFSET={manifest['provider_offset']}",
               f"EVO_GC_RUNNER_WORDS={manifest['runner_bytes']//4}")
    hook, _ = compile_payload(hook_file, output / "hook-build", defines)
    if len(hook) > manifest["title_offset"] - 112:
        raise RuntimeError(f"first-Home scratch hook exceeds GCBOOT slot: {len(hook)}")
    new_data[112:manifest["title_offset"]] = hook.ljust(
        manifest["title_offset"] - 112, b"\xff")
    head = bytearray(image[16 + old[0].header:16 + old[0].header + 44])
    image[16 + old[0].header + 4] = 0
    actual_start, _ = append(image, new_data, head)
    if actual_start != new_start or image[SIGNED] != original[SIGNED]:
        raise RuntimeError("disposable hook geometry or signed images changed")
    if [item.length for item in entries(image)
            if item.name == "GCBOOT" and item.status == 255] != [6144]:
        raise RuntimeError("replacement GCBOOT did not become unique active record")
    working = output / "working.flash"
    working.write_bytes(image)
    return working, bytes(image), payload, {"handler_bytes": len(handler),
        "hook_bytes": len(hook), "carrier_data_vma": hex(carrier_start),
        "new_hook_data_vma": hex(new_start)}


def main() -> dict:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="first-home-scratch-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    flash, seeded, payload, geometry = prepare(output)
    baseline_flash = output / "base/working.flash"
    baseline_home = boot(output, "baseline-home", cli, bundle, baseline_flash)
    baseline_scratch = scratch_ram(cli, bundle, baseline_flash, baseline_home)
    if baseline_scratch != b"\0" * SCRATCH_SIZE:
        raise RuntimeError("baseline first-Home RAM already occupies scratch")
    home = boot(output, "scratch-home", cli, bundle, flash)
    ram = read_ram(cli, bundle, flash, home,
                   {"marker": (MARKER, 4), "runner": (0x20160000, 16)})
    first_scratch = scratch_ram(cli, bundle, flash, home)
    if (first_scratch[:len(payload)] != payload or
            first_scratch[len(payload):] != baseline_scratch[len(payload):] or
            int.from_bytes(ram["marker"], "little") != 85 or
            ram["runner"][:4] != b"\x2d\xe9\xf7\x4f"):
        raise RuntimeError("first-Home scratch copy, harmless call, or runner copy differs")
    if flash.read_bytes()[PERSISTENT] != seeded[PERSISTENT]:
        raise RuntimeError("first-Home scratch control changed persistent flash")
    carrier = output / "COLTOG.py"
    build_program(ROOT / "sdk/examples/color_toggle.c",
                  output / "color_toggle.evop", carrier)
    before_send = flash.read_bytes()
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(carrier), "COLTOG", str(output / "sent.state"), "--archive")
    after_send = flash.read_bytes()
    if after_send[SIGNED] != seeded[SIGNED] or after_send == before_send:
        raise RuntimeError("EVOP carrier transfer changed signed images")
    program_home = boot(output, "program-home", cli, bundle, flash)
    opened = launch(output, "program-open", cli, bundle, flash, program_home,
                    "down down down down enter wait=300")
    if opened.getpixel((10, 10)) != (0, 0, 165) or \
            opened.getpixel((150, 80)) != (0, 255, 255):
        raise RuntimeError("EVOP did not recopy into scratch and draw normally")
    running_scratch = scratch_ram(cli, bundle, flash,
                                  output / "program-open.state")
    evop = (output / "color_toggle.evop").read_bytes()
    if evop[:4] != b"EVOP" or len(evop) < 64:
        raise RuntimeError("EVOP package header differs")
    executable = evop[32:]
    if (running_scratch[:len(executable)] != executable or
            running_scratch[:len(payload)] == payload):
        raise RuntimeError("EVOP image did not replace harmless scratch payload")
    launch(output, "program-exit", cli, bundle, flash,
           output / "program-open.state", "yequ wait=300")
    if sha((output / "program-exit.png").read_bytes()) != HOME_SHA256:
        raise RuntimeError("EVOP did not return to Home")
    if (sha(flash.read_bytes()[PERSISTENT]) != sha(after_send[PERSISTENT]) or
            flash.read_bytes()[SIGNED] != seeded[SIGNED]):
        raise RuntimeError("guest run changed persistent or signed flash")
    result = {"scope": "disposable emulator first-Home scratch and EVOP recopy control",
              "output": str(output), "geometry": geometry,
              "scratch_bytes": SCRATCH_SIZE, "harmless_payload_bytes": len(payload),
              "baseline_scratch_sha256": sha(baseline_scratch),
              "first_home_marker": 85, "evop_bytes": len(evop),
              "evop_screen_sha256": sha((output / "program-open.png").read_bytes()),
              "persistent_after_send_unchanged_by_run": True,
              "signed_images_unchanged": True, "guest_resets": 0}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
