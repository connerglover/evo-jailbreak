"""Check that the optional recovery-copy branch leaves the old boot bytes intact."""

from __future__ import annotations

from pathlib import Path

from audit_launcher_registry import ROOT
from build import compile_payload


def word_count(path: Path) -> int:
    data = path.read_bytes()
    if len(data) % 4:
        raise RuntimeError(f"unaligned code: {path}")
    return len(data) // 4


def main() -> None:
    prior = ROOT / ".build/first-tile-restore-2x3wzttc"
    record = ROOT / ".build/dynamic-gc-one-reset-cs0du82e/record-build"
    defines = (
        f"EVO_GC_TICK_WORDS={word_count(prior / 'native-tick/payload.bin')}",
        f"EVO_GC_PROVIDER_WORDS={word_count(record / 'provider/payload.bin')}",
        "EVO_GC_TITLE_OFFSET=6900", "EVO_GC_TICK_OFFSET=5000",
        "EVO_GC_PROVIDER_OFFSET=1360",
        f"EVO_GC_RUNNER_WORDS={word_count(record / 'runner/payload.bin')}",
        "EVO_HOME_RESTORE_15=1",
        f"EVO_GC_SELECTOR_WORDS={word_count(record / 'selector/payload.bin')}",
        "EVO_GC_SELECTOR_OFFSET=5800", "EVO_GC_SELECTOR_RAM=0x20170000",
        "EVO_GC_RECOVERY_RESTORE_OFFSET=4096",
        "EVO_GC_RECOVERY_RESTORE_WORDS=98",
        "EVO_GC_RECOVERY_RESTORE_RAM=0x20171000",
        "EVO_GC_RECOVERY_WRAPPER_OFFSET=4552",
        "EVO_GC_RECOVERY_WRAPPER_WORDS=23",
        "EVO_GC_RECOVERY_WRAPPER_RAM=0x20171200",
    )
    actual, _ = compile_payload(ROOT / "payload/archive_gc_boot.S",
                                ROOT / ".build/boot-default-regression", defines)
    expected = (prior / "native-boot/payload.bin").read_bytes()
    if actual != expected:
        raise RuntimeError("optional copy changed the existing boot layout")
    print(f"default boot bytes unchanged: {len(actual)}")


if __name__ == "__main__":
    main()
