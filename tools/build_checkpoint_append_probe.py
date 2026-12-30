"""Build an emulator-only dynamic checkpoint append payload.

Never transfer generated programs to physical hardware.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import struct

from audit_launcher_registry import ROOT
from build import bytes_literal, compile_payload
from install_checkpoint import record


FIXTURE_MANIFEST = hashlib.sha256(b"evo-jailbreak checkpoint fixture").digest()


def build(output: Path, *, name: str = "EVCKPA",
          manifest_sha256: bytes = FIXTURE_MANIFEST,
          next_stage: int = 7, sequence: int = 23,
          stop_after: str | None = None,
          module_only: bool = False,
          require_gcfixb: bool = False) -> tuple[int, str]:
    if stop_after not in (None, "data", "tail"):
        raise ValueError("stop_after must be data, tail, or None")
    data, header = record(name, manifest_sha256, next_stage, sequence)
    if len(data) % 4 or len(header) != 44:
        raise RuntimeError("checkpoint record alignment changed")
    def assignments(name: str, raw: bytes) -> str:
        values = struct.unpack(f"<{len(raw) // 4}I", raw)
        return "\n".join(f"    {name}[{index}] = 0x{value:08x}u;"
                         for index, value in enumerate(values))
    template = (ROOT / "payload/archive_checkpoint_append.c.in").read_text(
        encoding="utf-8")
    source = output.parent / f"{output.stem}-{stop_after or 'full'}.c"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(template.replace("@DATA_BYTES@", str(len(data)))
                              .replace("@DATA_COUNT@", str(len(data) // 4))
                              .replace("@WORD_ASSIGNMENTS@",
                                       assignments("data", data) + "\n" +
                                       assignments("header", header)),
                      encoding="utf-8")
    defines = (("EVO_STOP_AFTER_DATA=1",) if stop_after == "data" else
               ("EVO_STOP_AFTER_TAIL=1",) if stop_after == "tail" else ()) + \
              (("EVO_REQUIRE_GCFIXB=1",) if require_gcfixb else ())
    payload, _ = compile_payload(source, output.parent / f"native-{output.stem}-{stop_after or 'full'}",
                                 defines)
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    if loader.count("    print('NATIVE', entry())") != 1:
        raise RuntimeError("loader output line changed")
    program = ("PAYLOAD = " + bytes_literal(payload) + "\n" if module_only else
               loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload))
                     .replace("    print('NATIVE', entry())",
                              "    print('CHECKPOINT', entry())"))
    output.write_text("# Emulator-only checkpoint append trial; never use on hardware.\n" +
                      program,
                      encoding="utf-8")
    return len(payload), hashlib.sha256(output.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--name", default="EVCKPA")
    parser.add_argument("--manifest-sha256", default=FIXTURE_MANIFEST.hex())
    parser.add_argument("--next-stage", type=int, default=7)
    parser.add_argument("--sequence", type=int, default=23)
    parser.add_argument("--stop-after", choices=("data", "tail"))
    parser.add_argument("--module-only", action="store_true")
    parser.add_argument("--require-gcfixb", action="store_true")
    args = parser.parse_args()
    print(build(args.output.resolve(), name=args.name,
                manifest_sha256=bytes.fromhex(args.manifest_sha256),
                next_stage=args.next_stage, sequence=args.sequence,
                stop_after=args.stop_after,
                module_only=args.module_only,
                require_gcfixb=args.require_gcfixb))
