"""One-use GD19 physical entry after the reviewed GD18 boundary.

Default invocation prints status without opening a port. The physical writer
requires an exact token, port, reviewed parent, and fresh probes.
"""

from __future__ import annotations

from audit_launcher_registry import ROOT
import run_v7_data_stage_entry_core as core


CONFIG = core.StageConfig(
    stage=19,
    parent_sha256="9d15eab31f4cbaf48ea7bf14a3a6b986cb96bc5e84bcc49508aac2f6b63d211b",
    core_sha256="a8985c58f299641e641d7ade8b0b051fe469e1346cb8f486d82091bfbd2d0e2f",
    controller_sha256="4eb4cecd60c3d8a58fb29887b4e647ea498b99789573a66686e20f38252a2793",
    offline_validator=ROOT / "tools/validate_v7_gd19_after_gd18_offline.py",
    offline_validator_sha256="8bc27f7124a746a4ec43385b2c07452fe34c5d6389a8602ed1fde49860817a9c",
    guest_validator=ROOT / "tools/validate_gd19_physical_entry_guest.py",
    guest_validator_sha256="74e655327be9e4d06dc073d692f1daa76eee3f739f34186be44e412274db8fe9",
    physical_entry_enabled=True,
    physical_writer_enabled=True,
)


def main(argv: list[str] | None = None) -> None:
    core.main(CONFIG, argv)


if __name__ == "__main__":
    main()
