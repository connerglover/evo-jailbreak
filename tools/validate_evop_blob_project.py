"""Build an SDK project that selects the banked save library and overlaps."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from evo_sdk import build, init
from build_evo_program import unpack
from audit_launcher_registry import ROOT


SOURCE = """#include \"evo_program.h\"
#include \"evo_save_blob.h\"

int32_t evo_entry(const evo_program_api_v1 *api, const uint8_t *event, void *out) {
    (void)event;
    (void)out;
    if (!api) return EVO_PROGRAM_BAD_ARGUMENT;
    return evo_save_blob_read(\"NOTES\", 0, 0) < 0 ?
           EVO_PROGRAM_CONTINUE : EVO_PROGRAM_EXIT;
}
"""


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="evop-blob-project-", dir=ROOT / ".build") as tmp:
        project = Path(tmp) / "BLOBLIB"
        init(project, "BLOBLIB")
        (project / "src/main.c").write_text(SOURCE, encoding="utf-8")
        manifest = project / "evo_project.json"
        settings = json.loads(manifest.read_text(encoding="utf-8"))
        settings["libraries"] = ["archive_write", "archive_save", "archive_blob_save"]
        manifest.write_text(json.dumps(settings), encoding="utf-8")
        info = build(project, linked=True)
        if info["libraries"] != settings["libraries"]:
            raise RuntimeError("SDK lost selected libraries")
        code = unpack((project / "build/BLOBLIB.evop").read_bytes())
        if info["abi"] != 1 or len(code) != info["code_bytes"]:
            raise RuntimeError("built blob program failed EVOP inspection")
        print("BLOBPROJECT", info["abi"], len(code))


if __name__ == "__main__":
    main()
