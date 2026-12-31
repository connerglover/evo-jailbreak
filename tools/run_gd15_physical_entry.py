"""One-use GD15 physical entry after the reviewed GD14 boundary.

Default invocation prints status without opening a port. The physical writer
requires an exact token, port, reviewed parent, and fresh probes.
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
    guest_validator_sha256="861eb63e55cb59d220b1bcfb6940aa05b5878f371cc7993b4501f9e3b811e375",
    physical_entry_enabled=True,
    physical_writer_enabled=True,
)


def main(argv: list[str] | None = None) -> None:
    core.main(CONFIG, argv)


if __name__ == "__main__":
    main()
