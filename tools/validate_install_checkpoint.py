"""Check checkpoint field roundtrip and refusal of a damaged stage field."""

from __future__ import annotations

import hashlib
import json

from install_checkpoint import decode_source, record, source


def main() -> None:
    manifest = hashlib.sha256(b"evo-jailbreak checkpoint fixture").digest()
    line = source(manifest, 7, 23).replace(b"\n", b"\r\n")
    if decode_source(line) != (manifest, 7, 23):
        raise RuntimeError("checkpoint roundtrip changed fields")
    data, header = record("EVCKPA", manifest, 7, 23)
    if len(data) % 4 or len(header) != 44 or header[:4] != b"2TE#":
        raise RuntimeError("checkpoint Archive record is malformed")
    stage_at = line.index(b" 07 ") + 1
    damaged = bytearray(line)
    damaged[stage_at:stage_at + 2] = b"08"
    try:
        decode_source(bytes(damaged))
    except ValueError:
        pass
    else:
        raise RuntimeError("damaged checkpoint stage was accepted")
    print(json.dumps({"checkpoint_data_bytes": len(data),
                      "checkpoint_header_bytes": len(header),
                      "manifest_sha256": manifest.hex(),
                      "roundtrip": True, "tampered_stage_refused": True,
                      "scope": "host-only checkpoint format"}, indent=2))


if __name__ == "__main__":
    main()
