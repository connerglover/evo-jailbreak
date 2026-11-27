"""Archive a real pinned FlowCE session, boot fresh, and read it natively.

This is a transport and native read diagnostic, not FlowEVO's file adapter.
Requires sibling ti84evo-emu, Arm GNU tools, Cargo, mpy-cross v5, cbor2, Pillow.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
import urllib.parse

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

import cbor2
from PIL import Image, ImageChops

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEMO = pathlib.Path(__file__).resolve().parent
EMU = ROOT.parent / "ti84evo-emu"
BUNDLE = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
MPY = ROOT / ".build/mpy-v5-env/Lib/site-packages/mpy_cross/mpy-cross.exe"
SAMPLE = DEMO / "evidence/flowevo-session-record.bin"
SAMPLE_SHA256 = "fd6a8adf52cee01bf7590ad90c7da1e32308d26e3b0f78491da39f7a36481186"
NAME = "FESESS0"
TOKENS = [0xe805, 0xe804, 0xe812, 0xe804, 0xe812, 0xe812, 0xe401]
KEYS = "on wait=300 right right right down down enter wait=300 enter wait=600"
sys.path.insert(0, str(ROOT / "tools"))
from pack_module import package
from validate_launcher_hook import check_firmware


def run(args: list[str], cwd: pathlib.Path, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{' '.join(args)}\n{result.stdout}\n{result.stderr}")
    return result.stdout + result.stderr


def fnv32(data: bytes) -> int:
    value = 2166136261
    for item in data:
        value = ((value ^ item) * 16777619) & 0xffffffff
    return value


def same_screen(actual: pathlib.Path, reference: pathlib.Path) -> None:
    with Image.open(actual) as a, Image.open(reference) as b:
        if a.size != b.size or ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox():
            raise RuntimeError(f"guest screen changed from verified {reference.name}: {actual}")


def main() -> None:
    check_firmware(BUNDLE)
    if not MPY.is_file():
        raise RuntimeError("prepare mpy-cross v5 as described in docs/flowce/phase-3.md")
    session = SAMPLE.read_bytes()
    digest = hashlib.sha256(session).hexdigest()
    if digest != SAMPLE_SHA256 or len(session) != 123:
        raise RuntimeError("pinned upstream session sample changed")
    out = pathlib.Path(tempfile.mkdtemp(prefix="session-archive-", dir=ROOT / ".build/flowce"))
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(EMU / "target")
    run(["cargo", "build", "--release", "-p", "evo-cli"], EMU, env)
    run(["cargo", "build", "--release", "--bin", "evo-jailbreak"], ROOT, env)
    cli = str(EMU / "target/release/evo-cli.exe")
    sender = str(EMU / "target/release/evo-jailbreak.exe")

    # The first four bytes are a versioned, scan-friendly magic. SHA-256 is
    # stored with the exact upstream session; the native diagnostic also
    # checks a fixed FNV32 so its result can be verified on the screen.
    record = b"FEVS" + struct.pack("<II", 1, len(session)) + hashlib.sha256(session).digest() + session
    carrier_source = out / f"{NAME}.py"
    carrier_source.write_text("# FlowEVO session carrier; do not import.\n", encoding="ascii")
    compiled = out / f"{NAME}.mpy"
    run([str(MPY), "-mcache-lookup-bc", "-msmall-int-bits=31", "-s",
         f"{NAME}.py", "-o", str(compiled), str(carrier_source)], ROOT)
    inner = cbor2.loads(package(NAME, compiled.read_bytes() + b"\0\0" + record))["data"]
    if len(inner) > 65535:
        raise RuntimeError("diagnostic module body exceeds Thumb movw length")
    (out / "module-inner.bin").write_bytes(inner)
    byte_lines = "".join("    .byte " + ",".join(str(b) for b in inner[i:i + 16]) + "\n"
                         for i in range(0, len(inner), 16))
    assembly = (DEMO / "archive_module_writer.S.in").read_text(encoding="ascii")
    assembly = assembly.replace("@INNER_LEN@", str(len(inner))).replace("@INNER_BYTES@", byte_lines)
    writer_source = out / "session_writer.S"
    writer_source.write_text(assembly, encoding="ascii")
    reader_source = out / "session_reader.c"
    reader = (DEMO / "archive_session_reader.c.in").read_text(encoding="ascii")
    reader = reader.replace("@SESSION_LEN@", str(len(session))).replace("@FNV32@", f"0x{fnv32(session):08x}")
    reader_source.write_text(reader, encoding="ascii")
    for source, target in ((writer_source, out / "SESWRITE.py"),
                           (reader_source, out / "SESREAD.py")):
        run([sys.executable, "tools/build.py", str(source), "--output", str(target)], ROOT)

    flash = out / "calc.flash"
    run([cli, "provision", "--flash-file", str(flash), str(BUNDLE)], ROOT)
    run([sender, str(BUNDLE), str(flash), str(out / "SESWRITE.py"),
         "SESWRITE", str(out / "write-sent.state")], ROOT)
    write_log = run([cli, "run", str(BUNDLE), "--flash-file", str(flash),
                     "--load-state", str(out / "write-sent.state"), "--keys", KEYS,
                     "--trace-range", "0044bc9e..0044bce0",
                     "--screenshot", str(out / "write.png"),
                     "--save-state", str(out / "write.state"),
                     "--max-cycles", "2000000000"], ROOT)
    (out / "write-trace.txt").write_text(write_log, encoding="utf-8")
    if not re.search(r"resets: 0 \(system resets", write_log):
        raise RuntimeError("native writer reset guest")
    calls = {"create": write_log.count("N 0044bcc6:"),
             "write": write_log.count("N 0044bcbc:")}
    if calls != {"create": 1, "write": 2}:
        raise RuntimeError(f"unexpected Archive service trace: {calls}")
    same_screen(out / "write.png", DEMO / "evidence/session-archive-native-write.png")
    if flash.read_bytes().count(record) != 1:
        raise RuntimeError("exact versioned FlowCE session record missing or duplicated in flash")

    # Both USB requests start the OS from flash without loading a RAM state.
    run([cli, "run", str(BUNDLE), "--flash-file", str(flash),
         "--usb-get", "hh01/inf/res?name=directory&gotohome=1",
         "--usb-out", str(out / "fresh-directory.cbor")], ROOT)
    directory = cbor2.loads((out / "fresh-directory.cbor").read_bytes())
    entries = [x for x in directory["data"] if x.get("dispName") == NAME.encode("ascii")]
    if len(entries) != 1 or entries[0].get("mem") is not True or entries[0].get("size") != len(inner):
        raise RuntimeError(f"fresh boot did not list the session carrier in Archive: {entries}")
    token_name = urllib.parse.quote("".join(chr(token) for token in TOKENS))
    uri = f"hh01/xfr/var?name={token_name}&type=18"
    run([cli, "run", str(BUNDLE), "--flash-file", str(flash),
         "--usb-get", uri, "--usb-out", str(out / "fresh-variable.cbor")], ROOT)
    variable = cbor2.loads((out / "fresh-variable.cbor").read_bytes())
    if variable.get("data") != inner:
        raise RuntimeError("fresh-boot session carrier readback differs")

    # Sending the reader starts another fresh OS boot. The reader's C/Thumb
    # code scans mapped Archive and returns the fixed sample's length only
    # after matching its version, length, and checksum.
    run([sender, str(BUNDLE), str(flash), str(out / "SESREAD.py"),
         "SESREAD", str(out / "read-sent.state")], ROOT)
    read_log = run([cli, "run", str(BUNDLE), "--flash-file", str(flash),
                    "--load-state", str(out / "read-sent.state"), "--keys", KEYS,
                    "--screenshot", str(out / "read.png"),
                    "--save-state", str(out / "read.state"),
                    "--max-cycles", "2000000000"], ROOT)
    (out / "read-log.txt").write_text(read_log, encoding="utf-8")
    if not re.search(r"resets: 0 \(system resets", read_log):
        raise RuntimeError("native reader reset guest")
    same_screen(out / "read.png", DEMO / "evidence/session-archive-native-read.png")
    summary = {"os_version": "7.1.0.4421", "diagnostic_only": True,
               "upstream_session_bytes": len(session), "upstream_session_sha256": digest,
               "archive_module_bytes": len(inner), "native_service_calls": calls,
               "fresh_boot_archive_readback": True, "native_fresh_boot_read": True,
               "guest_resets": 0, "flowevo_file_adapter_connected": False,
               "physical_hardware": "untested", "evidence_dir": str(out)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
