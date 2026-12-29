"""Match host-encoded Python records to two guest-created Archive records."""

from __future__ import annotations

import json
from pathlib import Path

from archive_python_record import encode
from audit_launcher_registry import ROOT
from probe_current_icon_gc import records


def main() -> None:
    source = ROOT / ".build/archived-stage-cleanup-m8qwdhe_/working.flash"
    image = source.read_bytes()
    archive = records(image)
    results = {}
    for index, name in enumerate(("STAGEA", "STAGEB"), 1):
        script = f"VALUE = {index}\nBLOCK = bytearray(4096)\n".encode("ascii")
        data, header = encode(name, script)
        item = archive[name]
        if (data != image[16 + item["data"]:16 + item["header"]] or
                header != image[16 + item["header"]:16 + item["header"] + 44]):
            raise RuntimeError(f"{name}: host record differs from guest Archive")
        results[name] = {"data_bytes": len(data), "header_bytes": len(header),
                         "byte_exact_guest_match": True}
    print(json.dumps({"records": results,
                      "scope": "host encoder compared with disposable guest transfers"},
                     indent=2))


if __name__ == "__main__":
    main()
