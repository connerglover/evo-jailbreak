"""Check whether invoking OS list creation from a key callback preserves exit."""

from __future__ import annotations

import probe_evop_ram_temp_create as trial


trial.OUTPUT_PREFIX = "evop-ram-create-on-key-"
trial.SCOPE = "disposable v5 emulator; OS list creation invoked from Up callback"
trial.LAUNCH_KEYS += " up wait=300"
before = "if (event && event[0]) {"
after = "if (evo_key_token(event) == 0xe004u) {"
if trial.PROBE.count(before) != 1:
    raise RuntimeError("probe launch guard changed")
trial.PROBE = trial.PROBE.replace(before, after)


if __name__ == "__main__":
    trial.main()
