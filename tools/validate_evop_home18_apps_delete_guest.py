"""Check OS Apps-list Delete and cold re-registration for two EVOP Home tiles.

This is an index-0 alias lifecycle control on copied emulator flash. It does
not create two native App identities or access a physical calculator.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from PIL import Image

from audit_launcher_registry import ROOT, audit
from probe_apps_menu_regression import KEYS as APPS_KEYS, FIXED_APPS_LIST_SHA256
from validate_evop_home18_persistent_guest import assert_dispatch, assert_home, guest_run
from validate_resident_stage_gc import active_hashes


SOURCE = ROOT / ".build/evop-home18-persistent-z8rdqfcr/working.flash"
SOURCE_SHA256 = "8d5e2de66a4efa2b96fa9a486fd8d0ac6cee7b0d87b1faf0b8413d1f51f72bd0"
ARCHIVE = slice(16 + 0x680000, 16 + 0x1000000)
SIGNED = slice(16 + 0x380000, 16 + 0x680000)
POST_DELETE_LIST_CROP = "460258a3fc06cee7872010e10a4f9716d5fc5e2871078d15c00b490f30f57040"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def list_crop(path: Path) -> str:
    return sha(Image.open(path).convert("RGB").crop((0, 20, 320, 235)).tobytes())


def main() -> dict:
    source = SOURCE.read_bytes()
    if sha(source) != SOURCE_SHA256:
        raise RuntimeError("two-tile guest flash fixture differs")
    output = Path(tempfile.mkdtemp(prefix="evop-home18-apps-delete-", dir=ROOT / ".build"))
    flash = output / "working.flash"
    shutil.copyfile(SOURCE, flash)
    bundle = ROOT / "info/os-archives/TI84Evo_Bundle_7.1.0.4421.84b2"
    cli = ROOT.parent / "ti84evo-emu/target/release/evo-cli.exe"
    audit(bundle)
    home, _ = guest_run(output, "before-home", cli, bundle, flash)
    assert_home(cli, bundle, flash, home)
    before_programs = assert_dispatch(output, "before", cli, bundle, flash, home, 0)
    original = flash.read_bytes()
    baseline = active_hashes(original)
    list_state, list_screen = guest_run(output, "before-apps", cli, bundle,
                                        flash, home, keys=APPS_KEYS, cycles=2200000000)
    if sha(list_screen.read_bytes()) != FIXED_APPS_LIST_SHA256:
        raise RuntimeError("two-tile Apps list does not have one native App identity")
    prompt, prompt_screen = guest_run(output, "delete-prompt", cli, bundle,
                                      flash, list_state,
                                      keys="down down del wait=500", cycles=900000000)
    after_delete, deleted_screen = guest_run(output, "delete-confirmed", cli,
                                              bundle, flash, prompt,
                                              keys="down enter wait=500", cycles=900000000)
    deleted = flash.read_bytes()
    if (list_crop(deleted_screen) != POST_DELETE_LIST_CROP or
            deleted[ARCHIVE] != original[ARCHIVE] or
            deleted[SIGNED] != original[SIGNED] or
            active_hashes(deleted) != baseline):
        raise RuntimeError("Apps-list Delete changed persistent records or screen")
    cold, _ = guest_run(output, "after-cold-home", cli, bundle, flash)
    assert_home(cli, bundle, flash, cold)
    after_programs = assert_dispatch(output, "after-cold", cli, bundle, flash,
                                      cold, 0)
    _, restored_list = guest_run(output, "after-cold-apps", cli, bundle,
                                 flash, cold, keys=APPS_KEYS, cycles=2200000000)
    final = flash.read_bytes()
    if (before_programs != after_programs or
            sha(restored_list.read_bytes()) != FIXED_APPS_LIST_SHA256 or
            final[ARCHIVE] != original[ARCHIVE] or
            final[SIGNED] != original[SIGNED] or
            active_hashes(final) != baseline):
        raise RuntimeError("cold boot did not re-register one identity and both aliases")
    result = {"scope": "two Home aliases, one native identity; emulator only",
              "before_programs": before_programs,
              "after_cold_programs": after_programs,
              "delete_prompt_sha256": sha(prompt_screen.read_bytes()),
              "post_delete_apps_crop_sha256": list_crop(deleted_screen),
              "post_cold_apps_sha256": sha(restored_list.read_bytes()),
              "archive_unchanged": True, "signed_unchanged": True,
              "cold_re_registered_both_aliases": True,
              "output": str(output)}
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
