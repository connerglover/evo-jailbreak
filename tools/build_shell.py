"""Build an on-calculator menu that launches bundled native C and ASM apps."""

from __future__ import annotations

import argparse
import json
import pathlib

from build import MAX_PAYLOAD_BYTES, ROOT, bytes_literal, compile_payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=pathlib.Path, help="JSON app catalog")
    parser.add_argument("--output", type=pathlib.Path, default=ROOT / "deliver" / "EVOSHELL.py")
    args = parser.parse_args()
    manifest = args.manifest.resolve()
    data = json.loads(manifest.read_text(encoding="utf-8"))
    entries = data.get("apps")
    if not isinstance(entries, list) or not 1 <= len(entries) <= 9:
        parser.error("manifest must contain 1..9 apps")
    if len(args.output.stem) > 8 or not args.output.stem.isascii():
        parser.error("output stem must be at most eight ASCII characters")
    names: list[str] = []
    literals: list[str] = []
    total = 0
    for index, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            parser.error(f"app {index} must be an object")
        name = entry.get("name")
        source = entry.get("source")
        if not isinstance(name, str) or not 1 <= len(name) <= 20 or not name.isascii() or not name.isprintable():
            parser.error(f"app {index} needs a printable ASCII name of 1..20 characters")
        if not isinstance(source, str):
            parser.error(f"app {index} needs a source path")
        path = (manifest.parent / source).resolve()
        try:
            payload, _ = compile_payload(path, ROOT / ".build" / f"app{index}")
        except ValueError as exc:
            parser.error(f"app {index} ({name}): {exc}")
        names.append(name)
        literals.append(f"bytearray({bytes_literal(payload)})")
        total += len(payload)
        print(f"{index}. {name}: {len(payload)} Thumb bytes from {path}")
    if total > MAX_PAYLOAD_BYTES:
        parser.error(f"combined payloads exceed {MAX_PAYLOAD_BYTES // 1024} KiB")
    template = (ROOT / "loader" / "shell_template.py").read_text(encoding="utf-8")
    names_text = "(" + ", ".join(repr(name) for name in names) + ",)"
    apps_text = "(" + ", ".join(literals) + ",)"
    output = template.replace("__APP_NAMES__", names_text).replace("__APP_BYTES__", apps_text)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output, encoding="utf-8")
    print(f"wrote {args.output} ({args.output.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
