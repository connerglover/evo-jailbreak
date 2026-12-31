"""Host refusal checks for the generated guest slot writer's fixed addresses."""

from pathlib import Path
import struct
import tempfile
import unittest

from validate_combined_journal_slot_guest import build_writer


class SlotBoundsTest(unittest.TestCase):
    def test_rejects_wraparound_and_record_overlap_before_compiling(self):
        data = bytearray(b"\xff" * 1064)
        struct.pack_into("<I", data, 36 + 12, 43)
        header = b"\xff" * 44
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            for address in (-1, 0xffffffff, 0x01000000,
                            0x00ffffd4 - 1064 + 4):
                with self.subTest(address=address), self.assertRaisesRegex(
                        ValueError, "guarded Archive bounds"):
                    build_writer(output, "BAD", 0x00ffffd4, bytes(data),
                                 header, address, b"\0\0\0\0", b"12345678")
            self.assertFalse(list(output.iterdir()))


if __name__ == "__main__":
    unittest.main()
