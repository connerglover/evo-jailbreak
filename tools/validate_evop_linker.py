"""Check linked EVOP image boundaries before running code in the emulator."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from audit_launcher_registry import ROOT
from build_evo_program import build


CASES = {
    "orphan_alloc_section": (
        '__attribute__((section(".orphan"))) volatile unsigned bad = 1;\n'
        'int evo_entry(void) { return bad; }\n',
        "unloaded section .orphan",
    ),
    "oversized_zero_data": (
        'volatile unsigned char huge[33000];\n'
        'int evo_entry(void) { return huge[0]; }\n',
        "2..32768 bytes",
    ),
}


def main() -> None:
    output = Path(tempfile.mkdtemp(prefix="evop-linker-", dir=ROOT / ".build"))
    rejected = {}
    for name, (source, expected) in CASES.items():
        path = output / f"{name}.c"
        path.write_text(source, encoding="ascii")
        try:
            build(path, output / f"{name}.evop", linked=True)
        except ValueError as error:
            if expected not in str(error):
                raise RuntimeError(f"{name}: unexpected rejection: {error}") from error
            rejected[name] = str(error)
        else:
            raise RuntimeError(f"{name}: unsafe image was accepted")
    result = {"rejected": rejected,
              "scope": "host compiler and linker checks; no calculator",
              "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
