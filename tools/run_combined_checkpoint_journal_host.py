"""Host-only, resumable controller for a combined-hook stage journal.

The callback models a stage program and mutates a synthetic flash bytearray.
This does not transfer programs, write a calculator, or validate OS Archive
acceptance of the journal carrier.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Callable

from build_combined_checkpoint_journal import action, binding, commit


Runner = Callable[[dict, bytes, bytearray], None]


@dataclass(frozen=True)
class StepResult:
    journal_data: bytes
    completed: int
    ran_program: bool
    done: bool


def step(manifest: dict, hook_data: bytes, hook_header: bytes,
         journal_data: bytes, journal_header: bytes, flash: bytearray,
         runner: Runner, *, flash_base: int = 16) -> StepResult:
    """Run one stage, or persist terminal intent before header magic."""
    _, targets = binding(manifest, hook_data, hook_header)
    progress, state = action(journal_data, journal_header, manifest, hook_data,
                             hook_header, bytes(flash), flash_base=flash_base)
    if progress.completed == len(targets):
        return StepResult(journal_data, progress.completed, False, True)
    index = progress.completed
    stage = manifest["stages"][index]
    program = Path(stage["program"]).read_bytes()
    if hashlib.sha256(program).hexdigest() != stage["program_sha256"]:
        raise ValueError(f"stage {index} program SHA-256 differs")
    if index == len(targets) - 1 and progress.pending != "terminal-intent":
        journal_data = commit(journal_data, journal_header, manifest, hook_data,
                              hook_header, bytes(flash), index, flash_base=flash_base)
        checked, output = action(journal_data, journal_header, manifest, hook_data,
                                 hook_header, bytes(flash), flash_base=flash_base)
        if checked.pending != "terminal-intent" or output != "erased":
            raise ValueError("terminal intent did not persist before header magic")
        return StepResult(journal_data, checked.completed, False, False)
    ran_program = False
    if state != "complete":
        address, wanted = targets[index]
        start, end = flash_base + address, flash_base + address + len(wanted)
        before = bytes(flash)
        runner(stage, program, flash)
        ran_program = True
        if len(flash) != len(before) or flash[:start] != before[:start] or flash[end:] != before[end:]:
            raise ValueError(f"stage {index} changed flash outside its target")
        if any((old & new) != new for old, new in zip(before[start:end], flash[start:end])):
            raise ValueError(f"stage {index} set a flash bit")
    after, output = action(journal_data, journal_header, manifest, hook_data,
                           hook_header, bytes(flash), flash_base=flash_base)
    if index == len(targets) - 1:
        if after.pending != "done" or output != "done":
            raise ValueError("terminal output is incomplete or differs")
        return StepResult(journal_data, after.completed, ran_program, True)
    if after.completed != index or output != "complete":
        raise ValueError(f"stage {index} output is incomplete or differs")
    journal_data = commit(journal_data, journal_header, manifest, hook_data,
                          hook_header, bytes(flash), index, flash_base=flash_base)
    final, _ = action(journal_data, journal_header, manifest, hook_data,
                      hook_header, bytes(flash), flash_base=flash_base)
    return StepResult(journal_data, final.completed, ran_program,
                      final.completed == len(targets))


def run(manifest: dict, hook_data: bytes, hook_header: bytes,
        journal_data: bytes, journal_header: bytes, flash: bytearray,
        runner: Runner, *, flash_base: int = 16, max_steps: int | None = None) -> StepResult:
    """Repeat verified single-stage steps until done or the caller's limit."""
    _, targets = binding(manifest, hook_data, hook_header)
    if max_steps is None:
        max_steps = len(targets) + 1
    if not 0 <= max_steps <= len(targets) + 1:
        raise ValueError("step limit differs")
    result = None
    for _ in range(max_steps):
        result = step(manifest, hook_data, hook_header, journal_data,
                      journal_header, flash, runner, flash_base=flash_base)
        journal_data = result.journal_data
        if result.done:
            return result
    progress, _ = action(journal_data, journal_header, manifest, hook_data,
                         hook_header, bytes(flash), flash_base=flash_base)
    return StepResult(journal_data, progress.completed,
                      result.ran_program if result else False,
                      progress.completed == len(targets))
