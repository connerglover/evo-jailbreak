"""Host Archive scan controls across the former 64-record limit."""

import struct
import unittest

from archive_checkpoint_scan import ARCHIVE_TOP, FLASH_PREFIX, entries


def image_with_records(count: int) -> bytes:
    image = bytearray(b"EVOFLASH" + b"\xff" * (FLASH_PREFIX + 0x1000000 - 8))
    cursor = ARCHIVE_TOP
    for _ in range(count):
        header = bytearray(b"\x00" * 44)
        header[:4] = b"2TE#"
        header[4] = 255
        struct.pack_into("<I", header, 12, 17)
        struct.pack_into("<I", header, 16, 4)
        struct.pack_into("<I", header, 24, 2)
        struct.pack_into("<H", header, 28, 0xE800)
        image[FLASH_PREFIX + cursor:FLASH_PREFIX + cursor + 44] = header
        cursor -= 48
    return bytes(image)


class ArchiveScanCapacityTest(unittest.TestCase):
    def test_accepts_records_beyond_former_limit(self):
        for count in (63, 64, 65, 128):
            with self.subTest(count=count):
                found = entries(image_with_records(count))
                self.assertEqual(len(found), count)
                self.assertEqual(found[-1].header, ARCHIVE_TOP - 48 * (count - 1))

    def test_rejects_invalid_header_after_former_limit(self):
        image = bytearray(image_with_records(65))
        cursor = ARCHIVE_TOP - 48 * 65
        image[FLASH_PREFIX + cursor:FLASH_PREFIX + cursor + 4] = b"BAD!"
        with self.assertRaisesRegex(ValueError, "invalid Archive header"):
            entries(bytes(image))

    def test_rejects_record_crossing_archive_floor(self):
        image = bytearray(image_with_records(65))
        cursor = ARCHIVE_TOP - 48 * 65
        image[FLASH_PREFIX + cursor:FLASH_PREFIX + cursor + 44] = image[
            FLASH_PREFIX + ARCHIVE_TOP:FLASH_PREFIX + ARCHIVE_TOP + 44]
        struct.pack_into("<I", image, FLASH_PREFIX + cursor + 16, 0x980000)
        with self.assertRaisesRegex(ValueError, "invalid Archive length"):
            entries(bytes(image))


if __name__ == "__main__":
    unittest.main()
