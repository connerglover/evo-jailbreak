"""Version boundary for the pinned EVJRNL1 guest-install artifact."""

import json
from pathlib import Path
import struct
import unittest

from archive_checkpoint_scan import entries
from audit_launcher_registry import ROOT
import build_combined_checkpoint_journal as current
import build_combined_checkpoint_journal_v1 as legacy
from validate_combined_hook_install_guest import HOOK


PINNED = ROOT / ".build/journal-first-install-wahdqwgc"
PINNED_DIGEST = "d0c8f9ece09954963785d17f6a4d4e4e3b3b8553280a15d10ba5278ad4c908b2"


class LegacyBoundaryTest(unittest.TestCase):
    def test_saved_v1_guest_record_decodes_only_with_legacy_path(self):
        paths = (PINNED / "working.flash", PINNED / "stages/manifest.json",
                 HOOK / "GCFIXC.data.bin", HOOK / "GCFIXC.header.bin")
        if not all(path.is_file() for path in paths):
            self.skipTest("pinned local v1 guest artifacts are absent")
        flash = paths[0].read_bytes()
        manifest = json.loads(paths[1].read_text("utf-8"))
        hook_data, hook_header = paths[2].read_bytes(), paths[3].read_bytes()
        journal, = (item for item in entries(flash)
                    if item.name == "EVJOUR" and item.status == 255)
        self.assertEqual(journal.length, 1064)
        inner = flash[16 + journal.data + 36:16 + journal.data + 36 + 1024]
        header = bytearray(flash[16 + journal.header:16 + journal.header + 44])
        struct.pack_into("<I", header, 16, len(inner))
        digest, _ = legacy.binding(manifest, hook_data, hook_header)
        self.assertEqual(digest.hex(), PINNED_DIGEST)
        self.assertEqual(inner[:8], b"EVJRNL1\0")
        self.assertEqual(legacy.read(inner, bytes(header), manifest,
                                     hook_data, hook_header),
                         legacy.Progress(0, "erased"))
        with self.assertRaisesRegex(ValueError, "journal identity"):
            current.read(inner, bytes(header), manifest, hook_data, hook_header)


if __name__ == "__main__":
    unittest.main()
