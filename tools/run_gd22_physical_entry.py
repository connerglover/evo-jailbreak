"""One-use GD22 physical entry after the reviewed GD21 boundary.

Default invocation prints status without opening a port. The physical writer
requires an exact token, port, reviewed parent, and fresh probes.
"""

from __future__ import annotations

from audit_launcher_registry import ROOT
import run_v7_data_stage_entry_core as core


CONFIG = core.StageConfig(
    stage=22,
    parent_sha256="d6b3f683c51749fb77971de57488db3e901be785ef447c82a998fcf463fc5e85",
    core_sha256="a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f",
    controller_sha256="2b8eb72f2322f67e3f543dcc30d04befeaa7e2dc3e7d6c3246ecd614ca565867",
    offline_validator=ROOT / "tools/validate_v7_gd22_after_gd21_offline.py",
    offline_validator_sha256="69d5968aa3ddfe6ba87e805fb666437de5f91de11c78bddaede6af6c14a6e4ef",
    guest_validator=ROOT / "tools/validate_gd22_physical_entry_guest.py",
    guest_validator_sha256="04480ab7e8f1578352fffb822c54abc50ed816b9788ec48f3d7fc73a2826a722",
    physical_entry_enabled=True,
    physical_writer_enabled=True,
)


def main(argv: list[str] | None = None) -> None:
    core.main(CONFIG, argv)


if __name__ == "__main__":
    main()
