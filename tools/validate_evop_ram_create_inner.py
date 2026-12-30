"""Emulator control: try the OS inner name assignment on an owned temporary."""

from __future__ import annotations

import contextlib
import io
import json

import probe_evop_ram_temp_create as trial


trial.OUTPUT_PREFIX = "evop-ram-create-inner-"
trial.SCOPE = "disposable v5 emulator; OS-owned temporary and inner assignment"
outer = "0x0044c089u"
if trial.PROBE.count(outer) != 1:
    raise RuntimeError("probe outer assignment call changed")
trial.PROBE = trial.PROBE.replace(outer, "0x0044ba51u")


if __name__ == "__main__":
    captured = io.StringIO()
    try:
        with contextlib.redirect_stdout(captured):
            trial.main()
    except RuntimeError as error:
        if str(error) != "raw temporary object did not pass lifecycle controls":
            raise
    result = json.loads(captured.getvalue())
    if (result.get("guest_reset") or
            not result.get("persistent_unchanged") or
            result.get("directory_evsav_count") != 0 or
            result.get("repeat_directory_evsav_count") != 0):
        raise RuntimeError("inner assignment no-directory control changed")
    print(json.dumps(result, indent=2))
