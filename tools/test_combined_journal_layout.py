"""Host guards for the one explicit mutable EVJOUR Archive exception."""

from dataclasses import replace
import hashlib
import struct
import unittest

from archive_checkpoint_scan import entries
from build_combined_checkpoint_journal_v1 import _build_record
from build_combined_checkpoint_journal import _build_record as _build_record_v2
from build_combined_hook_stages import validate
from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256
from validate_combined_hook_install_guest import HOOK
from validate_combined_journal_archive_guest import os_record
from validate_combined_journal_first_guest import immutable_layout


class JournalLayoutTest(unittest.TestCase):
    def test_v2_prefix_and_mismatched_magic_or_version(self):
        data_path = HOOK / "GCFIXC.data.bin"
        header_path = HOOK / "GCFIXC.header.bin"
        if not SOURCE.is_file() or not data_path.is_file() or not header_path.is_file():
            self.skipTest("pinned local emulator fixtures are absent")
        source = SOURCE.read_bytes()
        hook_data, hook_header = data_path.read_bytes(), header_path.read_bytes()
        cursor = entries(source)[-1].data - 44
        for builder, expected_version in ((_build_record, 1), (_build_record_v2, 2)):
            inner, meta = builder(b"\xff" * 32, 43)
            inner = bytearray(inner)
            inner[48:52] = b"\xff" * 4
            data, header = os_record(bytes(inner), meta)
            start = cursor - len(data)
            image = bytearray(source)
            image[16 + start:16 + cursor] = data
            image[16 + cursor:16 + cursor + 44] = header
            layout = immutable_layout(bytes(image), start)
            with self.subTest(version=expected_version):
                validate(bytes(image), hook_data, hook_header, layout, 256)
            for label, mutate in (
                    ("magic", lambda raw: raw.__setitem__(slice(16 + start + 36,
                                                                16 + start + 44), b"EVJRNLX\0")),
                    ("version", lambda raw: struct.pack_into("<I", raw,
                                                               16 + start + 44, 3 - expected_version))):
                changed = bytearray(image)
                mutate(changed)
                changed_layout = immutable_layout(bytes(changed), start)
                with self.subTest(version=expected_version, mutation=label):
                    with self.assertRaisesRegex(ValueError, "static prefix differs"):
                        validate(bytes(changed), hook_data, hook_header,
                                 changed_layout, 256)

    def test_mutable_windows_require_exact_wrapped_journal(self):
        data_path = HOOK / "GCFIXC.data.bin"
        header_path = HOOK / "GCFIXC.header.bin"
        if not SOURCE.is_file() or not data_path.is_file() or not header_path.is_file():
            self.skipTest("pinned local emulator fixtures are absent")
        source = SOURCE.read_bytes()
        self.assertEqual(hashlib.sha256(source).hexdigest(), SOURCE_SHA256)
        inner, meta = _build_record(b"\xff" * 32, 43)
        inner = bytearray(inner)
        inner[48:52] = b"\xff" * 4
        data, header = os_record(bytes(inner), meta)
        cursor = entries(source)[-1].data - 44
        start = cursor - len(data)
        image = bytearray(source)
        image[16 + start:16 + cursor] = data
        image[16 + cursor:16 + cursor + 44] = header
        layout = immutable_layout(bytes(image), start)
        hook_data = data_path.read_bytes()
        hook_header = header_path.read_bytes()
        validate(bytes(image), hook_data, hook_header, layout, 256)
        self.assertEqual(len(layout.required_spans), len(entries(image)) + 1)
        self.assertEqual(layout.mutable_journal_data, start)
        for changed in (
                replace(layout, required_spans=layout.required_spans[:-1]),
                replace(layout, required_spans=layout.required_spans +
                        ((start + 52, 36, 0),)),
                replace(layout, mutable_journal_data=start + 4)):
            with self.assertRaises(ValueError):
                validate(bytes(image), hook_data, hook_header, changed, 256)
        wrong_type = bytearray(image)
        struct.pack_into("<I", wrong_type, 16 + cursor + 12, 18)
        from build_segmented_app_installer import fnv1a
        changed_headers = tuple((address,
                                 fnv1a(wrong_type[16 + address:16 + address + 44])
                                 if address == cursor else fingerprint)
                                for address, fingerprint in layout.required_headers)
        with self.assertRaisesRegex(ValueError, "wrapped EVJOUR"):
            validate(bytes(wrong_type), hook_data, hook_header,
                     replace(layout, source_sha256=hashlib.sha256(wrong_type).hexdigest(),
                             required_headers=changed_headers), 256)


if __name__ == "__main__":
    unittest.main()
