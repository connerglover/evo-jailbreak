"""Disabled one-use GD18 physical entry after the reviewed GD17 boundary.

Default invocation prints status without opening a port. The physical writer
and entry flags remain false pending independent review.
"""

from __future__ import annotations

from audit_launcher_registry import ROOT
import run_v7_data_stage_entry_core as core


CONFIG = core.StageConfig(
    stage=18,
    parent_sha256="5af47b8860b2613e9386404ccc94710044570750699c1c52a8c8ac3861916570",
    core_sha256="a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f",
    controller_sha256="fa4b312ff1aa50caa8601aa4bcad0608112db0457e570187e1ae5881dd32b8e5",
    offline_validator=ROOT / "tools/validate_v7_gd18_after_gd17_offline.py",
    offline_validator_sha256="21d1ced09081bbc4706fc4cf5d0f7165393550e35039b880b10def3f63caa997",
    guest_validator=ROOT / "tools/validate_gd18_physical_entry_guest.py",
    guest_validator_sha256="9aee538bfb17c396507c914cea909a86ded2180fea28f1515dc2374b11b88f71",
    physical_entry_enabled=False,
    physical_writer_enabled=False,
)


def main(argv: list[str] | None = None) -> None:
    core.main(CONFIG, argv)


if __name__ == "__main__":
    main()
