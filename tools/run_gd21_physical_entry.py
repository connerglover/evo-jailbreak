"""Disabled one-use GD21 physical entry after the reviewed GD20 boundary.

Default invocation prints status without opening a port. Physical entry and
writer flags remain false pending independent review.
"""

from __future__ import annotations

from audit_launcher_registry import ROOT
import run_v7_data_stage_entry_core as core


CONFIG = core.StageConfig(
    stage=21,
    parent_sha256="077118c8cbbc1c948cdc15f4bb594d3632c88f5d6426e0f277375bc6dbbd7fb7",
    core_sha256="a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f",
    controller_sha256="4f642c63c690f286cbde6a4f2606d7aaef599bb117bafe6e67876eeefa7aba3e",
    offline_validator=ROOT / "tools/validate_v7_gd21_after_gd20_offline.py",
    offline_validator_sha256="48611de8d080c99949814fb0e5940bd25f64c51902bdf774f360745b830ecd1a",
    guest_validator=ROOT / "tools/validate_gd21_physical_entry_guest.py",
    guest_validator_sha256="c13b9a1fe5cf27126a362a23ac42c1af8456d685334ad77f8e0fa97b151ee197",
    physical_entry_enabled=False,
    physical_writer_enabled=False,
)


def main(argv: list[str] | None = None) -> None:
    core.main(CONFIG, argv)


if __name__ == "__main__":
    main()
