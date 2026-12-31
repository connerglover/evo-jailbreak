"""Disabled one-use GD15 physical entry after the reviewed GD14 boundary.

Default invocation prints status without opening a port. Physical entry and
writer flags both remain false pending independent review.
"""

from __future__ import annotations

from pathlib import Path

from audit_launcher_registry import ROOT
import run_v7_data_stage_entry_core as core


CONFIG = core.StageConfig(
    stage=15,
    parent_sha256="a5d3c08000d9f6de121eb123e76a09de32bfbb2f95419f39405fcd75c213a78c",
    core_sha256="a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f",
    controller_sha256="8219059b3b6f10490b05e3be309027b69178bcfeaebda0e193d38a3f5839076f",
    offline_validator=ROOT / "tools/validate_v7_gd15_after_gd14_offline.py",
    offline_validator_sha256="3e6d8911be08900e198f596662107aa9f4a5857137297bccd1d49fec8e360ac4",
    guest_validator=ROOT / "tools/validate_gd15_physical_entry_guest.py",
    guest_validator_sha256="3c466911b9c75dd683d6c80485e4bc93cd6d67ae21e45cc20379426fc8226db1",
    physical_entry_enabled=False,
    physical_writer_enabled=False,
)


def main(argv: list[str] | None = None) -> None:
    core.main(CONFIG, argv)


if __name__ == "__main__":
    main()
