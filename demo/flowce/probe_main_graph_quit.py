"""Check the graph path's heap and upstream FlowEVO Quit.

Supports the fixed-RAM Archive-file trial and the OS-owned work trial.
Both are emulator diagnostics, not hardware packages.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys

if sys.path and pathlib.Path(sys.path[0]).resolve() == pathlib.Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from demo.flowce.audit_main_memory import BUNDLE, CLI, ROOT, dump_state

HEAP_START, OLD_END, HEAP_END = 0x200c4c00, 0x200d0000, 0x200d5000
SCRATCH_START, SCRATCH_END = 0x20130000, 0x20143400


def guest(run: pathlib.Path, flash: pathlib.Path,
          state: pathlib.Path) -> pathlib.Path:
    result_state = run / "graph-quit-result.state"
    output = subprocess.run(
        [str(CLI), "run", str(BUNDLE), "--flash-file", str(flash),
         "--load-state", str(state), "--keys", "clear wait=300",
         "--max-cycles", "350000000", "--save-state", str(result_state),
         "--screenshot", str(run / "graph-quit-result.png")],
        cwd=ROOT, capture_output=True, text=True)
    log = output.stdout + output.stderr
    (run / "graph-quit-result.log").write_text(log, encoding="utf-8")
    if output.returncode or "resets: 0 (" not in log or not result_state.is_file():
        raise RuntimeError(f"graph did not return to the calculation: {log[-800:]}")
    return result_state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=pathlib.Path)
    args = parser.parse_args()
    run = args.evidence_dir.resolve()
    owned_record = run / "pic-owned-verify.json"
    if owned_record.is_file():
        owned = json.loads(owned_record.read_text(encoding="utf-8"))
        if owned.get("owned_work_trial"):
            source_flash = run / "before-smartpad.flash"
            graph = run / "main-direct-graph.state"
            if not source_flash.is_file() or not graph.is_file():
                raise RuntimeError("missing owned-work graph state or flash")
            flash = run / "graph-owned-quit.flash"
            shutil.copyfile(source_flash, flash)
            elf = (run / "attempt-1.elf" if (run / "attempt-1.elf").is_file()
                   else run / "attempt-0.elf")
            nm = subprocess.run(["arm-none-eabi-nm", str(elf)], cwd=ROOT,
                                capture_output=True, text=True, check=True).stdout
            match = re.search(r"^([0-9a-f]+) [A-Za-z] cursor\.0$", nm, re.M)
            if not match:
                raise RuntimeError("owned-work heap cursor symbol missing")
            linked = int(match[1], 16)
            data = int(owned["linked_data_base"], 16)
            actual = int(owned["os_data_base"], 16)
            address = actual + linked - data
            cursor = int.from_bytes(dump_state(graph, flash, address, address + 4,
                                               run / "graph-owned-cursor.bin"), "little")
            heap_base = int(owned["heap_base"], 16)
            heap_limit = int(owned["heap_limit"], 16)
            if not heap_base + 50000 < cursor <= heap_limit:
                raise RuntimeError(f"graph did not exercise OS heap: {cursor:#x}")
            cleared = guest(run, flash, graph)
            command = [sys.executable, str(ROOT / "demo/flowce/probe_main_quit.py"),
                       str(run), "--start-flash", str(flash),
                       "--start-state", str(cleared)]
            completed = subprocess.run(command, cwd=ROOT, capture_output=True,
                                       text=True)
            (run / "graph-owned-quit.log").write_text(completed.stdout + completed.stderr,
                                                       encoding="utf-8")
            if completed.returncode:
                raise RuntimeError(f"owned-work graph Quit failed: {completed.stderr[-800:]}")
            quit_report = json.loads((run / "quit-summary.json").read_text())
            lifecycle = quit_report.get("os_allocator_lifecycle")
            if not lifecycle or not lifecycle["firmware_release_traced"]:
                raise RuntimeError("owned-work release evidence missing")
            report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
                      "graph_heap_cursor": f"0x{cursor:08x}",
                      "graph_heap_used_bytes": cursor - heap_base,
                      "graph_clear_no_reset": True,
                      "smartpad_quit_and_reopen": quit_report["reopen_screen_matches"],
                      "allocator_lifecycle": lifecycle,
                      "aircr_resets": 0, "hardware_ready": False}
            (run / "graph-owned-quit-summary.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(report, indent=2))
            return
    candidates = list(run.glob("attempt-1-pad-*.flash"))
    prelaunch_flash = run / "main-direct-before-first.flash"
    prelaunch = run / "home.state"
    graph = run / "main-direct-graph.state"
    if not all(path.is_file() for path in (prelaunch_flash, prelaunch, graph)):
        raise RuntimeError("missing matching prelaunch and graph states")
    source_flash = []
    for candidate in candidates:
        try:
            dump_state(graph, candidate, HEAP_START, HEAP_START + 4,
                       run / "graph-flash-match.bin")
        except RuntimeError:
            continue
        source_flash.append(candidate)
    if len(source_flash) != 1:
        raise RuntimeError("expected one flash snapshot matching the graph state")
    flash = run / "graph-quit.flash"
    shutil.copyfile(source_flash[0], flash)
    nm = subprocess.run(["arm-none-eabi-nm", str(run / "attempt-1.elf")],
                        cwd=ROOT, capture_output=True, text=True, check=True).stdout
    cursor_symbol = re.search(r"^([0-9a-f]+) [A-Za-z] cursor\.0$", nm, re.M)
    if not cursor_symbol:
        raise RuntimeError("linked _sbrk cursor was not found")
    address = int(cursor_symbol[1], 16)
    cursor = int.from_bytes(dump_state(graph, flash, address, address + 4,
                                       run / "graph-heap-cursor.bin"), "little")
    if cursor != HEAP_END:
        raise RuntimeError(f"graph heap high-water changed: 0x{cursor:08x}")

    # The prelaunch upper heap was zero in the recorded run. The old Quit
    # backup stopped at OLD_END and left 1,597 modified bytes above it.
    before = dump_state(prelaunch, prelaunch_flash, OLD_END, HEAP_END,
                        run / "graph-upper-before.bin")
    if any(before):
        raise RuntimeError("upper heap is not zero before this diagnostic launch")
    graph_heap = dump_state(graph, flash, OLD_END, HEAP_END,
                            run / "graph-upper-live.bin")
    changed_live = sum(a != b for a, b in zip(before, graph_heap))
    if changed_live < 100:
        raise RuntimeError("graph did not exercise the upper trial heap")
    scratch_before = dump_state(prelaunch, prelaunch_flash, SCRATCH_START,
                                SCRATCH_END, run / "graph-scratch-before.bin")
    if any(scratch_before):
        raise RuntimeError("the enlarged scratch overlaps populated prelaunch RAM")

    result = guest(run, flash, graph)
    command = [sys.executable, str(ROOT / "demo/flowce/probe_main_quit.py"),
               str(run), "--start-flash", str(flash), "--start-state", str(result)]
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    (run / "graph-quit.log").write_text(completed.stdout + completed.stderr,
                                        encoding="utf-8")
    if completed.returncode:
        raise RuntimeError(f"normal Quit/reopen failed: {completed.stderr[-800:]}")
    quit_report = json.loads((run / "quit-summary.json").read_text(encoding="utf-8"))
    after_state, after_flash = run / "quit-smartpad.state", run / "quit-smartpad.flash"
    after = dump_state(after_state, after_flash, OLD_END, HEAP_END,
                       run / "graph-upper-after.bin")
    if after != before:
        raise RuntimeError(f"upper trial heap was not restored: {sum(a != b for a, b in zip(after, before))} bytes differ")
    scratch_after = dump_state(after_state, after_flash, SCRATCH_START,
                               SCRATCH_END, run / "graph-scratch-after.bin")
    if scratch_after != scratch_before:
        raise RuntimeError("temporary backup was not cleared on Quit")

    # Count prelaunch bytes in the full backed-up region. This is not an
    # ownership test: the host may use apparently empty SRAM later.
    full_before = dump_state(prelaunch, prelaunch_flash, HEAP_START, HEAP_END,
                             run / "graph-full-heap-before.bin")
    full_after = dump_state(after_state, after_flash, HEAP_START, HEAP_END,
                            run / "graph-full-heap-after.bin")
    full_difference = sum(a != b for a, b in zip(full_before, full_after))
    report = {"diagnostic_only": True, "os_version": "7.1.0.4421",
              "graph_sbrk_cursor": f"0x{cursor:08x}",
              "graph_upper_heap_live_modified_bytes": changed_live,
              "upper_heap_restored_after_quit": True,
              "scratch_zero_before_and_after": True,
              "full_heap_home_vs_quit_different_bytes": full_difference,
              "smartpad_quit_and_reopen": quit_report["reopen_screen_matches"],
              "aircr_resets": 0, "hardware_ready": False,
              "evidence_dir": str(run)}
    (run / "graph-quit-summary.json").write_text(json.dumps(report, indent=2) + "\n",
                                                 encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
