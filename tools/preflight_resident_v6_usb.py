"""Read OS identity and export the visible v6 Archive baseline over USB.

No calculator program, key, screenshot, reset, or flash-write command is used.
The directory request may move the display to the Calculator screen.
Without --read-device this checks only the saved local baseline.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile

from audit_launcher_registry import ROOT
from usb_client import CONTROL, UsbTransport, load_client


BASELINE_INDEX = CONTROL / "pre-gc-backup/sha256.json"
BASELINE_INDEX_SHA256 = "70f544889da0a23b5e709ad8ae1a2a72e15562655e8169ba7559e5b8b7206bd2"
EXPECTED_OS = "7.1.0.4421"
EXPECTED_PRODUCT = 23  # TI-84 Evo, distinct from TI-83 Evo and Evo-T.
IDENTITY_FIELDS = ("product", "pkg-version", "id", "total-ram", "total-flash", "bsp-version")
ALLOWED = frozenset(("--get-info", "--list-files", "--get-file"))
DIRECTORY_LINE = re.compile(r"\s*(\S+)\s+type=\s*(\d+)\s+size=\s*(\d+)\s+(ARC|RAM)\s*")
INFO_LINE = re.compile(r"\s*([a-z][a-z0-9-]*):\s*(\S(?:.*\S)?)\s*")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def baseline(index: Path, client: object) -> dict[str, dict]:
    raw = index.read_bytes()
    if digest(raw) != BASELINE_INDEX_SHA256:
        raise RuntimeError("visible Archive baseline index differs from pinned bytes")
    rows = json.loads(raw)
    if not isinstance(rows, list) or len(rows) != 13:
        raise RuntimeError("visible Archive baseline does not contain 13 exports")
    expected = {}
    for row in rows:
        filename = row["name"]
        if (not re.fullmatch(r"[A-Za-z0-9_]+\.[A-Za-z0-9]+", filename) or
                filename in expected or not isinstance(row["bytes"], int) or
                row["bytes"] <= 2):
            raise RuntimeError("invalid or duplicate baseline filename")
        file = index.parent / filename
        contents = file.read_bytes()
        if len(contents) != row["bytes"] or digest(contents) != row["sha256"]:
            raise RuntimeError(f"baseline export differs: {filename}")
        if client.evo_checksum(contents[:-2]) != int.from_bytes(contents[-2:], "big"):
            raise RuntimeError(f"baseline export checksum differs: {filename}")
        parsed = client.cbor_loads(contents[:-2], reject_duplicate_keys=True)
        metadata = parsed.get("metaData", {})
        name = client.directory_display_name({"type": metadata.get("type"),
                                              "tokName": metadata.get("name")})
        if (name != Path(filename).stem or name in expected or
                not isinstance(parsed.get("data"), bytes) or
                not isinstance(metadata.get("type"), int)):
            raise RuntimeError(f"baseline wrapper metadata differs: {filename}")
        expected[name] = {"filename": filename, "type": metadata["type"],
                          "size": len(parsed["data"]), "bytes": len(contents),
                          "sha256": row["sha256"]}
    return expected


def parse_info(output: str) -> dict[str, str]:
    result = {}
    for line in output.splitlines():
        match = INFO_LINE.fullmatch(line)
        if not match or match[1] in result:
            raise RuntimeError("ambiguous or malformed device-info response")
        result[match[1]] = match[2]
    if result.get("pkg-version") != EXPECTED_OS:
        raise RuntimeError("connected OS version differs")
    product = result.get("product", "")
    if not re.fullmatch(rf"{EXPECTED_PRODUCT}(?:-[A-Za-z0-9]+)*", product):
        raise RuntimeError("connected product is not TI-84 Evo (prodnum 23)")
    if (any(key not in result for key in IDENTITY_FIELDS) or
            any(not result[key].isdigit() for key in ("id", "total-ram", "total-flash"))):
        raise RuntimeError("device identity fields are missing or malformed")
    return result


def identity(info: dict[str, str]) -> dict[str, str]:
    return {key: info[key] for key in IDENTITY_FIELDS}


def parse_directory(output: str) -> tuple[tuple[str, int, int, str], ...]:
    result = []
    seen = set()
    for line in output.splitlines():
        match = DIRECTORY_LINE.fullmatch(line)
        if not match:
            raise RuntimeError("ambiguous or malformed device directory")
        name, kind, size, location = match.groups()
        identity = (name.casefold(), int(kind))
        if identity in seen:
            raise RuntimeError(f"duplicate device directory entry: {name}")
        seen.add(identity)
        result.append((name, int(kind), int(size), location))
    if not result:
        raise RuntimeError("device directory is empty")
    return tuple(sorted(result))


def check_directory(rows: tuple, expected: dict[str, dict]) -> None:
    visible = {(name, kind, size) for name, kind, size, location in rows
               if location == "ARC"}
    required = {(name, item["type"], item["size"])
                for name, item in expected.items()}
    if visible != required:
        missing = sorted(required - visible)
        extra = sorted(visible - required)
        raise RuntimeError(f"visible Archive directory differs: missing={missing}, extra={extra}")


def read_device(transport: UsbTransport, output: Path, expected: dict[str, dict],
                client: object) -> dict:
    if output.exists():
        raise RuntimeError(f"refusing to overwrite USB evidence directory: {output}")
    output.mkdir(parents=True)
    exports = output / "exports"
    exports.mkdir()
    calls = []

    def call(*args: str) -> str:
        if args[0] not in ALLOWED:
            raise RuntimeError("USB preflight attempted an unapproved command")
        calls.append(args[0])
        return transport.call(*args)

    first_info = parse_info(call("--get-info"))
    first_directory = parse_directory(call("--list-files"))
    check_directory(first_directory, expected)
    exported = []
    for name, item in sorted(expected.items()):
        path = exports / item["filename"]
        call("--get-file", name, str(item["type"]), str(path))
        data = path.read_bytes()
        if (len(data) != item["bytes"] or digest(data) != item["sha256"] or
                client.evo_checksum(data[:-2]) != int.from_bytes(data[-2:], "big")):
            raise RuntimeError(f"visible Archive export differs: {name}")
        exported.append({"name": name, "bytes": len(data), "sha256": digest(data)})
    second_directory = parse_directory(call("--list-files"))
    second_info = parse_info(call("--get-info"))
    if first_directory != second_directory or identity(first_info) != identity(second_info):
        raise RuntimeError("device identity or directory changed during export")
    result = {"os": EXPECTED_OS, "product": "TI-84 Evo (23)",
              "device_identity_sha256": digest(json.dumps(identity(first_info), sort_keys=True).encode()),
              "visible_exports": exported,
              "total_export_bytes": sum(row["bytes"] for row in exported),
              "usb_commands": calls,
              "scope": "read-only visible Archive exports; hidden GCFIXB not backed up"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                         encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-index", type=Path, default=BASELINE_INDEX)
    parser.add_argument("--read-device", action="store_true",
                        help="read info, directory, and 13 exports over USB; no writes")
    parser.add_argument("--port", help="USB serial port; required with --read-device")
    parser.add_argument("--output", type=Path,
                        help="new evidence directory; default is a unique .build/usb-control path")
    args = parser.parse_args()
    client = load_client()
    expected = baseline(args.baseline_index.resolve(), client)
    if not args.read_device:
        if args.port or args.output:
            parser.error("--port and --output require --read-device")
        print(json.dumps({"mode": "offline baseline verification",
                          "visible_exports": len(expected),
                          "baseline_index_sha256": BASELINE_INDEX_SHA256}, indent=2))
        return
    if not args.port:
        parser.error("--port is required with --read-device")
    output = args.output or (Path(tempfile.mkdtemp(prefix="v6-readonly-",
                                                   dir=CONTROL)) / "device")
    transport = UsbTransport(args.port, output)
    print(json.dumps(read_device(transport, output, expected, client), indent=2))


if __name__ == "__main__":
    main()
