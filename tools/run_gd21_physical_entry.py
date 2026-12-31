"""One-use GD21 physical entry after the reviewed GD20 boundary.

Default invocation prints status without opening a port. The physical writer
requires an exact token, port, reviewed parent, and fresh probes.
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
    guest_validator_sha256="81406882a81d6de0c4b49b24f2be5ae1434d2c9e3bded97589d165627f7cf825",
    physical_entry_enabled=True,
    physical_writer_enabled=True,
)


def main(argv: list[str] | None = None) -> None:
    core.main(CONFIG, argv)


if __name__ == "__main__":
    main()
