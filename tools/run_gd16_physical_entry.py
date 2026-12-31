"""One-use GD16 physical entry after the reviewed GD15 boundary.

Default invocation prints status without opening a port. The physical writer
requires an exact token, port, reviewed parent, and fresh probes.
"""

from __future__ import annotations

from audit_launcher_registry import ROOT
import run_v7_data_stage_entry_core as core


CONFIG = core.StageConfig(
    stage=16,
    parent_sha256="cd4268223f3f59ee26b818340c7aee547481f0ca474c8d56c7d71f7f26477785",
    core_sha256="a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f",
    controller_sha256="dbc0d709c7948cefd4d6b3c3c0f9fec61de92bab5b72b093cac5d94a014b70df",
    offline_validator=ROOT / "tools/validate_v7_gd16_after_gd15_offline.py",
    offline_validator_sha256="93d5f6598623106e4f89270bca47382d8b1aa78fd9b0448a147e491c16005f87",
    guest_validator=ROOT / "tools/validate_gd16_physical_entry_guest.py",
    guest_validator_sha256="a0dd81b9b6b293efebc7d50ec577a79b02bdf1dc765f07abc87f921efd2b4cd6",
    physical_entry_enabled=True,
    physical_writer_enabled=True,
)


def main(argv: list[str] | None = None) -> None:
    core.main(CONFIG, argv)


if __name__ == "__main__":
    main()
