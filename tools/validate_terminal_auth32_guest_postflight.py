"""Run GC/App/icon postflight on a copy of autonomous guest activation.

The activation validator's output is the only accepted input. The existing
combined-v2 postflight checks run on an independent disposable flash copy.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

from audit_launcher_registry import ROOT
from validate_combined_hook_install_guest import sha
from validate_fallback_combined_v2_postflight import main as postflight


ACTIVATED_SHA256 = "b67c0c951fa6572ff5f29b1812381dae76e5038163c15bb72442f2deb71bf2a0"


def main(activation_dir: Path) -> dict:
    activation = json.loads((activation_dir / "summary.json").read_text("utf-8"))
    if (not activation.get("autonomous_first_home_magic") or
            activation.get("host_or_python_magic_stage") is not False or
            not activation.get("reset_ram_home") or
            not activation.get("signed_unchanged")):
        raise RuntimeError("input lacks validated autonomous guest activation")
    lineage = Path(activation["input_flash"])
    if (lineage.name != "terminal-word1.flash" or
            sha(lineage.read_bytes()) != activation["input_sha256"] or
            not all((lineage.parent / f"stage-{i:02d}-run.txt").is_file()
                    for i in range(42)) or
            not all((lineage.parent / f"slot-{i:02d}-run.txt").is_file()
                    for i in range(42)) or
            not (lineage.parent / "terminal-word0-run.txt").is_file() or
            not (lineage.parent / "terminal-word1-run.txt").is_file() or
            (lineage.parent / "terminal-activate-run.txt").exists()):
        raise RuntimeError("guest stage/slot/intent lineage is missing or was replayed")
    source = (activation_dir / "valid.flash").read_bytes()
    if sha(source) != ACTIVATED_SHA256:
        raise RuntimeError("saved autonomously activated flash fingerprint differs")
    plan_dir = Path(activation["plan"])
    plan = json.loads((plan_dir / "summary.json").read_text("utf-8"))
    c_header = plan["replacement_c"]["header"]
    if source[16 + c_header:16 + c_header + 4] != b"2TE#":
        raise RuntimeError("activation C magic is absent")
    installed = Path(tempfile.mkdtemp(prefix="terminal-auth32-postflight-input-",
                                       dir=ROOT / ".build"))
    print("INPUT", installed, flush=True)
    shutil.copyfile(activation_dir / "valid.flash", installed / "working.flash")
    # These flags are backed by the activation and full guest trial evidence;
    # the final magic was guest-written by fallback E at first Home.
    (installed / "summary.json").write_text(json.dumps({
        "host_plan": str(plan_dir),
        "stages_0_to_41_guest_run_once_across_lineage": True,
        "slots_0_to_41_guest_committed_across_lineage": True,
        "terminal_word0_word1_magic_guest_written": True,
        "terminal_magic_writer": "authenticated GCFIXE first Home",
        "activation_evidence": str(activation_dir / "summary.json"),
        "activation_flash_sha256": sha(source),
    }, indent=2) + "\n")
    result = postflight(installed)
    result["autonomous_activation_evidence"] = str(activation_dir / "summary.json")
    result["source_sha256"] = sha(source)
    output = Path(installed / next(p.name for p in installed.iterdir()
                                   if p.name.startswith("fallback-postflight-v2-")))
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("activation_dir", type=Path)
    print(json.dumps(main(parser.parse_args().activation_dir), indent=2))
