"""Guest-install the 32 KiB authenticated fallback on disposable OS 7.1 flash.

This installs only GCFIXE. The generated verifier is bound to the historical
old-C combined hook; this is not a complete EVJRNL2 or hardware package.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT, audit
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from probe_terminal_authenticated_first_home import E_BYTES, prepare
from probe_terminal_distinct_fallback import cold, reset_ram
from validate_archive_wrap import KEYS, run
from validate_combined_hook_install_guest import sha
from validate_combined_journal_first_guest import guest_stage
from validate_layout_app_installer import INSTALL_SHA256, screenshot_matches
from validate_terminal_fallback_guest_install import PERSISTENT, SIGNED, stages


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("pinned source differs")
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    emulator = ROOT.parent / "ti84evo-emu/target/release"
    cli, sender = emulator / "evo-cli.exe", emulator / "evo-jailbreak.exe"
    audit(bundle)
    if not cli.is_file() or not sender.is_file():
        raise RuntimeError("OS 7.1 emulator binaries unavailable")
    output = Path(tempfile.mkdtemp(prefix="terminal-auth-e-guest-", dir=ROOT / ".build"))
    print("OUTPUT", output, flush=True)
    candidate_dir = output / "candidate"
    candidate_dir.mkdir()
    host_seeded, info = prepare(candidate_dir)
    start, head = info["e_data"], info["e_header"]
    data = host_seeded[16 + start:16 + head]
    header = host_seeded[16 + head:16 + head + 44]
    if (len(data) != E_BYTES or len(header) != 44 or
            source[16 + start:16 + head + 44] != b"\xff" * (E_BYTES + 44)):
        raise RuntimeError("32 KiB E target is not erased or candidate differs")
    (output / "GCFIXE.data.bin").write_bytes(data)
    (output / "GCFIXE.header.bin").write_bytes(header)
    rows = stages(output / "stages", source, data, header,
                  {"new_e_data": start, "new_e_header": head}, expected_stages=29)
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    for row in rows:
        index = row["index"]
        program = Path(row["program"])
        if sha(program.read_bytes()) != row["program_sha256"]:
            raise RuntimeError(f"stage {index}: generated program hash differs")
        at, size = int(row["target_vma"], 16), row["bytes"]
        if row["label"] == "data":
            wanted = data[at - start:at - start + size]
        elif row["label"] == "header-tail":
            wanted = header[4:]
        else:
            wanted = header[:4]
        guest_stage(output, f"stage-{index:02d}", flash.read_bytes(), flash,
                    program, at, wanted, cli, sender, bundle)
        print("COMMITTED", index + 1, "of", len(rows), flush=True)
    installed = flash.read_bytes()
    expected = bytearray(source)
    expected[16 + start:16 + head + 44] = data + header
    live_e = [item for item in entries(installed)
              if item.name == "GCFIXE" and item.status == 255]
    if (installed[PERSISTENT] != expected[PERSISTENT] or
            installed[SIGNED] != source[SIGNED] or len(live_e) != 1 or
            (live_e[0].data, live_e[0].header, live_e[0].length) !=
            (start, head, E_BYTES)):
        raise RuntimeError("guest E install differs from independent host candidate")
    installed_case = cold(output, "installed", installed, cli, bundle)
    installed_case["reset_ram"] = reset_ram(output, "installed", installed,
                                              cli, bundle)
    selected = installed_case["selected_screen_sha256"]
    if (selected != "84f137678f0df1e8a612244e8148645d433b2c2ddc334442567191e66f2d0505" or
            installed_case["reset_ram"]["selected_screen_sha256"] != selected):
        raise RuntimeError("guest-installed E did not retain the EvoProbe tile")
    # A separate damaged input must refuse the first stage without a flash write.
    damaged = bytearray(source)
    old_c = next(item for item in entries(source)
                 if item.name == "GCFIXC" and item.status == 255)
    damaged[16 + old_c.data + 100] ^= 1
    negative = output / "negative.flash"
    negative.write_bytes(damaged)
    sent = output / "negative-sent.state"
    first = Path(rows[0]["program"])
    run(output / "negative-send.txt", str(sender), str(bundle), str(negative),
        str(first), "INSTALL", str(sent))
    if negative.read_bytes()[PERSISTENT] != bytes(damaged)[PERSISTENT]:
        raise RuntimeError("negative transfer changed persistent flash")
    screen = output / "negative.png"
    report = run(output / "negative-run.txt", str(cli), "run", str(bundle),
                 "--flash-file", str(negative), "--load-state", str(sent),
                 "--keys", KEYS, "--max-cycles", "650000000",
                 "--screenshot", str(screen))
    if ("resets: 0 " not in report or
            sha(screen.read_bytes()) !=
            "0d1f01554bc8f46faa4b143aca60fb75f4bb5ea55c2a649a60949e51e7c5b877" or
            negative.read_bytes()[PERSISTENT] != bytes(damaged)[PERSISTENT] or
            negative.read_bytes()[SIGNED] != source[SIGNED]):
        raise RuntimeError("damaged preexisting Archive did not refuse safely")
    result = {"scope": "29 guarded guest stages for 32 KiB E; emulator only",
              "source_sha256": SOURCE_SHA256, "output": str(output),
              "e_data_sha256": sha(data), "e_header_sha256": sha(header),
              "candidate_geometry": info, "stages_guest_run": len(rows),
              "guest_matches_host_candidate": True,
              "installed_cold_and_reset": installed_case,
              "damaged_archive_refused_without_write": True,
              "signed_unchanged": True,
              "limit": "E alone; old-C-bound read-only verifier; no journal or activation"}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
