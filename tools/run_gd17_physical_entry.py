"""Disabled one-use GD17 physical entry after the reviewed GD16 boundary.

Default invocation prints status without opening a port. The two physical
flags remain false pending independent review.
"""

from __future__ import annotations

from audit_launcher_registry import ROOT
import run_v7_data_stage_entry_core as core


CONFIG = core.StageConfig(
    stage=17,
    parent_sha256="fd44dabe18895cfa9f013b8e4a02a656434a5551156d4db60530c3cec3d1a8e7",
    core_sha256="a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f",
    controller_sha256="f17a4fc89f85d2ff22c36e512417aaee4493ad457b645a3bfd7a4e13a35d573c",
    offline_validator=ROOT / "tools/validate_v7_gd17_after_gd16_offline.py",
    offline_validator_sha256="5142649cf93ca2966f9fde7b1a257040ddda99f255dd99d4a13f44c86d21c6be",
    guest_validator=ROOT / "tools/validate_gd17_physical_entry_guest.py",
    guest_validator_sha256="ee3caa43c46df63f004a6abbe16a1468aac98371a18ba9ba7560d2001ecfc2ea",
    physical_entry_enabled=False,
    physical_writer_enabled=False,
)


def main(argv: list[str] | None = None) -> None:
    core.main(CONFIG, argv)


if __name__ == "__main__":
    main()
