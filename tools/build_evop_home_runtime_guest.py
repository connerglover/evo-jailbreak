"""Build a disposable GCFIXC whose Home art loads archived EVIC/1 at boot.

The two source-built fallback icons remain available if the active Archive
records are missing or invalid. This builder has no transfer or hardware mode.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import compile_payload
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from build_gc_boot_record import build as build_boot_record
from evop_home_evic import convert


PHYSICAL_DATA_SHA = "bfc9624bc997d9a5e4c32fcc44a8c7ea72968eb91b069c3b40513fd5a0a913ba"
LOADER_OFFSET = 10272


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def build(output: Path, sources: tuple[bytes, bytes], *,
          tick_words: int | None = None,
          extra_hook_defines: tuple[str, ...] = (),
          retire_old_e: bool = True) -> tuple[bytes, bytes, dict]:
    if output.exists():
        raise RuntimeError("use a fresh disposable build directory")
    output.mkdir(parents=True)
    options = dict(runner=True, restore_15=True,
                   checkpoint_manifest=FIXTURE_MANIFEST, stub_gcfixc=True,
                   retire_gcfixe_prefix_fnv=0x1bf73b83)
    physical, _, _ = build_boot_record(output / "physical", **options)
    physical = physical[:20] + b"GCFIXC\0\0" + physical[28:]
    if sha(physical) != PHYSICAL_DATA_SHA:
        raise RuntimeError("pinned physical GCFIXC bytes changed")
    base, header, prior = build_boot_record(
        output / "base", home18_guest=True, home18_guest_icons=sources,
        home18_guest_titles=("COLOR TOGGLE", "GREEN PANEL"), **options)
    hover = tuple(convert(source)[2] for source in sources)
    defines = []
    for index, label in enumerate(("FIRST", "SECOND")):
        for name in ("corner", "selected", "idle", "palette_offset"):
            macro = f"EVIC_FALLBACK_{label}_{name.upper()}"
            defines.append(f"{macro}={hover[index][name]}")
    loader, _ = compile_payload(
        ROOT / "payload/archive_home_evic_runtime_guest.c",
        output / "loader", tuple(defines))
    provider, _ = compile_payload(
        ROOT / "payload/archive_gc_icon_provider.S", output / "provider",
        ("EVO_GC_RUNNER=1", "EVO_HOME18_GUEST=1",
         "EVO_HOME18_ASSETS_GUEST=1", "EVO_HOME18_RUNTIME_EVIC_GUEST=1"))
    provider_offset = (LOADER_OFFSET + len(loader) + 15) & ~15
    data_size = (provider_offset + len(provider) + 255) & ~255
    if (len(loader) > 2048 or len(provider) > 1024 or data_size > 16384 or
            provider_offset < LOADER_OFFSET + len(loader)):
        raise RuntimeError("runtime EVIC code exceeds guest record slots")
    tick_bytes = prior["tick_bytes"]
    hook, _ = compile_payload(
        ROOT / "payload/archive_gc_boot.S", output / "hook",
        (f"EVO_GC_TICK_WORDS={tick_words if tick_words is not None else tick_bytes // 4}",
         f"EVO_GC_PROVIDER_WORDS={len(provider) // 4}",
         "EVO_GC_TITLE_OFFSET=10240", "EVO_GC_TICK_OFFSET=5120",
         f"EVO_GC_PROVIDER_OFFSET={provider_offset}",
         f"EVO_GC_RUNNER_WORDS={prior['runner_bytes'] // 4}",
         "EVO_GC_APP_INFO_OFFSET=3856", "EVO_HOME18_GUEST=1",
         "EVO_HOME18_ASSETS_GUEST=1", "EVO_HOME18_RUNTIME_EVIC_GUEST=1",
         f"EVO_GC_EVIC_LOADER_OFFSET={LOADER_OFFSET}",
         "EVO_HOME_RESTORE_15=1",
         f"EVO_GC_SELECTOR_WORDS={prior['selector_bytes'] // 4}",
         "EVO_GC_SELECTOR_OFFSET=4096", "EVO_GC_SELECTOR_RAM=0x20170000",
         "EVO_GC_RETIRE_OLD_PREFIX_FNV=0x1bf73b83",
         *(("EVO_GC_RETIRE_OLD_GCFIXE=1",) if retire_old_e else ()),
         *extra_hook_defines))
    if (len(hook) > 1536 - 112 or len(hook) % 4 or len(provider) % 4):
        raise RuntimeError("runtime EVIC hook or provider exceeds RAM slot")
    data = bytearray(base + b"\xff" * (data_size - len(base)))
    data[112:1536] = b"\xff" * (1536 - 112)
    data[112:112 + len(hook)] = hook
    old_provider = prior["provider_offset"]
    data[old_provider:old_provider + prior["provider_bytes"]] = \
        b"\xff" * prior["provider_bytes"]
    data[LOADER_OFFSET:LOADER_OFFSET + len(loader)] = loader
    data[provider_offset:provider_offset + len(provider)] = provider
    meta = bytearray(header)
    struct.pack_into("<I", meta, 16, data_size)
    result = {"scope": "guest-only Archive EVIC runtime loader; no USB mode",
              "retire_old_e": retire_old_e,
              "data_sha256": sha(data), "data_bytes": len(data),
              "hook_bytes": len(hook), "loader_bytes": len(loader),
              "provider_bytes": len(provider), "provider_offset": provider_offset,
              "source_evic_sha256": [sha(x) for x in sources],
              "fallback_hover": hover, "physical_data_sha256": PHYSICAL_DATA_SHA}
    return bytes(data), bytes(meta), result
