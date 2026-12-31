"""Disabled one-use GD20 physical entry after the reviewed GD19 boundary.

Default invocation prints status without opening a port. Physical entry and
writer flags remain false pending independent review.
"""

from __future__ import annotations

from audit_launcher_registry import ROOT
import run_v7_data_stage_entry_core as core


CONFIG = core.StageConfig(
    stage=20,
    parent_sha256="362d364ca6604894b93abd94a476229db555fc11199ad04146e74ebcbf4a342a",
    core_sha256="a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f",
    controller_sha256="b726fda478a5fb29bf81ce0241cb6a9fa1c9a4222e22e7a7d84a47008e97ed30",
    offline_validator=ROOT / "tools/validate_v7_gd20_after_gd19_offline.py",
    offline_validator_sha256="df67565a0975261aa225b16a0a2291776ba501aa22e874d6dd8d7aa76019e160",
    guest_validator=ROOT / "tools/validate_gd20_physical_entry_guest.py",
    guest_validator_sha256="dc4373a79bc28a24d2e6d5b66ec8d34072fb18c29f48cc90f28b1da2866354ac",
    physical_entry_enabled=False,
    physical_writer_enabled=False,
)


def main(argv: list[str] | None = None) -> None:
    core.main(CONFIG, argv)


if __name__ == "__main__":
    main()
