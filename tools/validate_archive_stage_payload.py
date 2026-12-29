"""Validate host decoding of all 24 archived GCFIXC data modules."""

from __future__ import annotations

import hashlib
from pathlib import Path

from archive_checkpoint_scan import entries
from archive_stage_payload import decode_record, decode_source


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / ".build/dynamic-gc-one-reset-1oedglj2/paused.flash"


def validate(flash_path: Path = FIXTURE) -> None:
    flash = flash_path.read_bytes()
    stages = {entry.name: entry for entry in entries(flash)
              if entry.name.startswith("DYSTG")}
    expected = {f"DYSTG{block}" for block in range(24)}
    if set(stages) != expected:
        raise RuntimeError(f"stage set differs: {sorted(stages)}")
    for name in sorted(expected):
        actual = decode_record(flash, stages[name])
        source = (flash_path.parent / f"{name}.py").read_bytes()
        wanted = decode_source(source)
        if actual != wanted:
            raise RuntimeError(f"{name} payload differs from archived source")
        print(f"{name} {len(actual)} {hashlib.sha256(actual).hexdigest()[:16]}")
    sample = (flash_path.parent / "DYSTG0.py").read_bytes()
    for bad in (sample.replace(b"PAYLOAD =", b"EXEC =", 1),
                sample + b"print(1)\n",
                sample.replace(b"\\x", b"\\y", 1)):
        try:
            decode_source(bad)
        except ValueError:
            pass
        else:
            raise RuntimeError("malformed source was accepted")


if __name__ == "__main__":
    validate()
