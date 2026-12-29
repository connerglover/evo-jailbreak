"""Compare a two-letter checkpoint record with an OS-created Archive record."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from archive_python_record import encode
from audit_launcher_registry import ROOT, audit
from build_checkpoint_append_probe import FIXTURE_MANIFEST
from install_checkpoint import source as checkpoint_source
from probe_current_icon_gc import records
from validate_archive_wrap import run


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    target = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = target / "evo-cli.exe", target / "evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="short-checkpoint-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    run(output / "provision.txt", str(cli), "provision", str(bundle),
        "--flash-file", str(flash))
    name = "EA"
    script = output / f"{name}.py"
    script.write_bytes(checkpoint_source(FIXTURE_MANIFEST, 9, 25)
                       .replace(b"\n", b"\r\n"))
    run(output / "transfer.txt", str(sender), str(bundle), str(flash),
        str(script), name, str(output / "sent.state"), "--archive")
    image = flash.read_bytes()
    item = records(image)[name]
    actual_data = image[16 + item["data"]:16 + item["header"]]
    actual_header = image[16 + item["header"]:16 + item["header"] + 44]
    expected_data, expected_header = encode(name, checkpoint_source(FIXTURE_MANIFEST, 9, 25))
    cold_screen = output / "cold.png"
    report = run(output / "cold.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--max-cycles", "700000000",
                 "--screenshot", str(cold_screen))
    if (actual_data != expected_data or actual_header != expected_header or
            "resets: 0 " not in report):
        raise RuntimeError("short-name encoding differs from guest Archive")
    result = {"name": name, "guest_data_bytes": len(actual_data),
              "expected_data_bytes": len(expected_data),
              "data_equal": actual_data == expected_data,
              "header_equal": actual_header == expected_header,
              "guest_header_hex": actual_header.hex(),
              "expected_header_hex": expected_header.hex(),
              "guest_data_hex": actual_data.hex(),
              "expected_data_hex": expected_data.hex(),
              "cold_screen_sha256": hashlib.sha256(cold_screen.read_bytes()).hexdigest(),
              "cold_guest_resets_zero": "resets: 0 " in report,
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
