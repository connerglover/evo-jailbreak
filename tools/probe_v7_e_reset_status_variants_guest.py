"""Trace status 11/12 reset routing on disposable one-use guest flash.

The two variants independently guest-transfer the same guarded Python program
to a fresh EVRST=1 fixture. The only native change is the argument to the OS
deferred status writer at 0x00118725. Breakpoints distinguish the OS RAM
clearer from the later secure reset, which otherwise produces the same prompt.
No physical USB is opened.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from build_resident_reset_once import NAME, TRANSFER_SOURCE, build
from validate_archive_wrap import run
from validate_v7_physical_e_reset_handoff import (
    SOURCE, SOURCE_SHA256, PACKAGE, PROTECTED, PYTHON_KEYS,
)


STATUSES = (11, 12)
DEFERRED_WRITER = "0x00118724"
RAM_CLEARER = "0x0038089c"
SECURE_RESET = "0x100b2642"


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> dict:
    source = SOURCE.read_bytes()
    if digest(source) != SOURCE_SHA256:
        raise RuntimeError("E-bound GCFIXC source differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="v7-E-reset-status-", dir=ROOT / ".build"))
    fresh = output / "fresh-marker.flash"
    shutil.copyfile(SOURCE, fresh)
    carrier = output / f"{NAME}.py"
    carrier.write_bytes(TRANSFER_SOURCE)
    run(output / "send-marker.txt", str(sender), str(bundle), str(fresh),
        str(carrier), NAME, str(output / "marker-sent.state"), "--archive")
    marker = [item for item in entries(fresh.read_bytes())
              if item.name == NAME and item.status == 255]
    if len(marker) != 1 or fresh.read_bytes()[16 + 0x380000:16 + 0x680000] != \
            source[16 + 0x380000:16 + 0x680000]:
        raise RuntimeError("fresh marker transfer changed signed or user source")
    built = build(output / "RSTONCE.py", fresh, PACKAGE)
    native = (output / "native/reset-once.c").read_text(encoding="utf-8")
    old_call = "((void (*)(uint32_t))0x00118725u)(12u);"
    if native.count(old_call) != 1:
        raise RuntimeError("deferred status call anchor changed")
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    before = fresh.read_bytes()
    marker_at = 16 + marker[0].data + built["marker_offset"]
    if before[marker_at] != ord("1"):
        raise RuntimeError("fresh one-use marker is already consumed")
    expected = bytearray(before)
    expected[marker_at] = ord("0")
    cases = {}
    for status in STATUSES:
        label = f"status-{status:08x}"
        flash = output / f"{label}.flash"
        flash.write_bytes(before)
        source_file = output / f"{label}.c"
        source_file.write_text(native.replace(old_call,
                               f"((void (*)(uint32_t))0x00118725u)({status}u);"),
                               encoding="utf-8")
        payload, _ = compile_payload(source_file, output / f"{label}-native")
        program = output / f"{label}.py"
        program.write_text("# Disposable one-use reset status probe.\n" +
                           loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                           encoding="utf-8")
        sent = output / f"{label}-sent.state"
        run(output / f"{label}-send.txt", str(sender), str(bundle), str(flash),
            str(program), "GCRESET", str(sent))
        before_writer = output / f"{label}-writer.state"
        writer = run(output / f"{label}-writer.txt", str(cli), "run",
                     str(bundle), "--flash-file", str(flash), "--load-state",
                     str(sent), "--keys", PYTHON_KEYS, "--break",
                     DEFERRED_WRITER[2:], "--max-cycles", "900000000",
                     "--save-state", str(before_writer))
        if f"stop: breakpoint pc={DEFERRED_WRITER}" not in writer:
            raise RuntimeError(f"{label} did not reach deferred status writer")
        route = run(output / f"{label}-route.txt", str(cli), "run",
                    str(bundle), "--flash-file", str(flash), "--load-state",
                    str(before_writer), "--break", RAM_CLEARER[2:],
                    "--break", SECURE_RESET[2:], "--max-cycles",
                    "900000000")
        first_stop = (RAM_CLEARER if f"stop: breakpoint pc={RAM_CLEARER}" in route
                      else SECURE_RESET if
                      f"stop: breakpoint pc={SECURE_RESET}" in route else None)
        if first_stop is None:
            raise RuntimeError(f"{label} did not reach a bounded reset route")
        final = flash.read_bytes()
        if final[PROTECTED] != bytes(expected)[PROTECTED]:
            raise RuntimeError(f"{label} changed protected bytes beyond one EVRST bit")
        if final[marker_at] != ord("0"):
            raise RuntimeError(f"{label} did not consume one-use marker")
        cases[f"0x{status:08x}"] = {
            "deferred_writer_reached": True,
            "first_route_breakpoint": first_stop,
            "only_marker_bit_changed": True,
        }
    if cases["0x0000000c"]["first_route_breakpoint"] != RAM_CLEARER or \
            cases["0x0000000b"]["first_route_breakpoint"] != SECURE_RESET:
        raise RuntimeError("status 11/12 control route changed")
    result = {
        "scope": "disposable E-bound GCFIXC guest, one-use marker, no physical USB",
        "source_sha256": SOURCE_SHA256,
        "cases": cases,
        "finding": "Only status 12 reaches the OS RAM clearer in this bounded pair; "
                   "status 11 reaches secure reset first. This does not establish "
                   "a no-prompt OS Reset RAM mode.",
        "evidence_dir": str(output),
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n",
                                            encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
