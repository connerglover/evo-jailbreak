"""One-use GD23 physical entry after the reviewed GD22 boundary.

Default invocation prints status without opening a port. The physical writer
requires an exact token, port, reviewed parent, and fresh probes.
"""

from __future__ import annotations

from audit_launcher_registry import ROOT
import run_v7_data_stage_entry_core as core


CONFIG = core.StageConfig(
    stage=23,
    parent_sha256="9229d5452033e0a469761177b98800d11fa9ecfc6db9145f49485ab9ec172ee6",
    core_sha256="a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f",
    controller_sha256="ad9b9e5b1661a72681efb2efaf047fbc56efe80fd4639f09a288b5d784d5b78e",
    offline_validator=ROOT / "tools/validate_v7_gd23_after_gd22_offline.py",
    offline_validator_sha256="133fc283d4e17e1523f4fa1dd97636a30d885a93ed78ebcf76efe1f554276b43",
    guest_validator=ROOT / "tools/validate_gd23_physical_entry_guest.py",
    guest_validator_sha256="a89cb168e0a29247c5d931747c62b4b84c47aef28259420492e5f9050c39cc10",
    physical_entry_enabled=True,
    physical_writer_enabled=True,
)


def main(argv: list[str] | None = None) -> None:
    core.main(CONFIG, argv)


if __name__ == "__main__":
    main()
