"""Restore the real archived installer controller on paused emulator flash."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

import cbor2

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build import bytes_literal, compile_payload
from validate_archive_wrap import KEYS, run


SOURCE = ROOT / ".build/dynamic-gc-one-reset-1oedglj2/paused.flash"
DEFINES = ("EVO_NAME_WORD0=0xe818e803u",  # DY
           "EVO_NAME_WORD1=0xe813e802u",  # CT
           "EVO_NAME_WORD2=0xe80be811u",  # RL
           "EVO_RECORD_LENGTH=1841u")


def main() -> None:
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    sender = ROOT.parent / "ti84evo-emu/target/release/evo-jailbreak.exe"
    audit(bundle)
    output = Path(tempfile.mkdtemp(prefix="archive-restore-controller-",
                                   dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    before = flash.read_bytes()
    matches = [item for item in entries(before) if item.name == "DYCTRL"]
    if len(matches) != 1 or matches[0].status != 255 or \
            matches[0].type_id != 17 or matches[0].length != 1841:
        raise RuntimeError("fixture lacks unique active DYCTRL")
    status_address = matches[0].header + 4
    payload, _ = compile_payload(ROOT / "payload/archive_restore_named.c",
                                 output / "native", DEFINES)
    loader = (ROOT / "loader/template.py").read_text(encoding="utf-8")
    script = output / "RESTCTRL.py"
    script.write_text("# Disposable emulator controller restore.\n" +
                      loader.replace("__PAYLOAD_BYTES__", bytes_literal(payload)),
                      encoding="ascii")
    sent = output / "sent.state"
    run(output / "send.txt", str(sender), str(bundle), str(flash),
        str(script), "RESTCTRL", str(sent))
    if flash.read_bytes()[16 + 0x380000:16 + 0x1000000] != \
            before[16 + 0x380000:16 + 0x1000000]:
        raise RuntimeError("RAM transfer changed flash")
    state = output / "run.state"
    screen = output / "run.png"
    report = run(output / "run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(flash), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "1200000000",
                 "--save-state", str(state), "--screenshot", str(screen))
    after = flash.read_bytes()
    changes = [at for at in range(0x380000, 0x1000000)
               if before[16 + at] != after[16 + at]]
    if "resets: 0 " not in report or changes != [status_address] or \
            after[16 + status_address] != 0:
        raise RuntimeError(f"restore changed unexpected flash: {changes}")
    directory = output / "directory.cbor"
    run(output / "directory.txt", str(cli), "run", str(bundle),
        "--flash-file", str(flash), "--load-state", str(state),
        "--usb-get", "hh01/inf/res?name=directory", "--usb-out", str(directory))
    listing = cbor2.loads(directory.read_bytes())["data"]
    controller = [item for item in listing if item.get("dispName") == b"DYCTRL"]
    summary = {"screen": str(screen), "guest_resets": 0,
               "changed_archive_byte": f"0x{status_address:08x}",
               "directory_controller_entries": [repr(item) for item in controller],
               "scope": "disposable paused installer emulator fixture",
               "evidence_dir": str(output)}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
