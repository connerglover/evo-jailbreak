"""Compare Matrix E's pinned host assignment with the existing Evo guest replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)

ROOT = pathlib.Path(__file__).resolve().parents[2]
GUEST = ROOT / "demo/flowce/evidence/flowevo-native-os-matrix-E.json"
CASES = ("[[1,2],[3,4]]=>e", "e", "[[1,2],[3,4]]=>E", "E")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--driver", default="/home/conner/flowce-phase0-host/bin/hostgiac-phase0",
                        help="pinned hostgiac executable path inside WSL Ubuntu")
    parser.add_argument("--output", type=pathlib.Path,
                        default=ROOT / "demo/flowce/evidence/flowevo-matrix-e-host.json")
    args = parser.parse_args()
    # WSL interprets a literal > in a Windows command line as redirection.
    # Construct the assignment operator after crossing into Linux.
    linux_code = (
        "import os,subprocess,sys; "
        "xs=['[[1,2],[3,4]]='+chr(62)+'e','e',"
        "'[[1,2],[3,4]]='+chr(62)+'E','E']; "
        "cmd=[sys.argv[1],'-p','-k']+sum((['-e',x] for x in xs),[]); "
        "p=subprocess.run(cmd,env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0'),"
        "capture_output=True,text=True); "
        "sys.stdout.write(p.stdout);sys.stderr.write(p.stderr);sys.exit(p.returncode)"
    )
    command = ["wsl", "-d", "Ubuntu", "--", "python3", "-c", linux_code,
               args.driver]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"host Giac failed: {(result.stdout + result.stderr)[-800:]}")
    lines = result.stdout.splitlines()
    if (len(lines) < 6 or lines[0] != "[[1,2],[3,4]]=>e -> undef" or
            lines[1] != "e -> e  ~ 2.71828" or
            lines[2] != "[[1,2],[3,4]]=>E -> [[1, 2],  " or
            lines[3] != "[3, 4]]" or
            lines[4] != "E -> [[1, 2],  " or lines[5] != "[3, 4]]" or
            any(lines[6:])):
        raise RuntimeError(f"host Matrix E behavior changed: {lines}")
    guest = json.loads(GUEST.read_text())
    if (guest.get("imported_edit_text") != CASES[0] or
            guest.get("evaluated_history_tail") != [CASES[0], "undef"] or
            guest.get("zero_reset_guest_stages") != 12):
        raise RuntimeError("guest Matrix E replay does not match host assignment")
    checksum = subprocess.run(["wsl", "-d", "Ubuntu", "--", "sha256sum", args.driver],
                              cwd=ROOT, capture_output=True, text=True, check=True).stdout
    binary_hash = checksum.split()[0]
    if len(binary_hash) != 64:
        raise RuntimeError("could not hash pinned host driver")
    report = {
        "reference": "pinned FlowCE v2.4 host Giac build",
        "source_commit": "e84a621858cbcefb2637d165f119f9157f02df24",
        "host_binary_sha256": binary_hash,
        "host_expressions": list(CASES),
        "host_stdout": result.stdout,
        "guest_evidence_sha256": hashlib.sha256(GUEST.read_bytes()).hexdigest(),
        "guest_import_text": guest["imported_edit_text"],
        "guest_result": guest["evaluated_history_tail"][-1],
        "guest_reset_count": 0,
        "ce_hardware": "unmeasured",
        "evo_hardware": "unmeasured",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
