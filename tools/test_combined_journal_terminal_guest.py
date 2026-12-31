"""Host geometry checks for the disposable terminal guest writer."""

import unittest

from build_combined_journal_terminal_guest import _checked_constants, _check_span


class TerminalConstantsTests(unittest.TestCase):
    def setUp(self):
        self.args = (0x00FAA000, 1064, 0x00FA6000, 0x3BAC,
                     0x00FA9BAC, 0x00FAE000, 0x1000, 0x00FAF000, 256)

    def test_aligned_archive_constants(self):
        _checked_constants(*self.args)

    def test_malformed_addresses_and_sizes_are_rejected(self):
        for index, bad in ((0, 0xffffffff), (0, 0x00680001),
                           (0, 0x00680000), (2, 0xffffffff),
                           (4, 0xffffffff), (5, 0x0067fffc),
                           (7, 0xffffffff), (1, 0xffffffff),
                           (3, 0xffffffff), (6, 0xffffffff),
                           (8, 0xffffffff)):
            with self.subTest(index=index, bad=bad), self.assertRaises(ValueError):
                args = list(self.args)
                args[index] = bad
                _checked_constants(*args)

    def test_guard_span_cannot_wrap(self):
        for address, size in ((0xffffffff, 44), (0x00ffffd4, 45),
                              (0x0067fffc, 4), (0x00680000, 0)):
            with self.subTest(address=address, size=size), self.assertRaises(ValueError):
                _check_span(address, size)

    def test_stale_probe_is_only_allowed_within_archive_bounds(self):
        args = list(self.args)
        args[0] -= 1108
        with self.assertRaises(ValueError):
            _checked_constants(*args)
        _checked_constants(*args, stale_probe=True)
        args[0] = 0xffffffff
        with self.assertRaises(ValueError):
            _checked_constants(*args, stale_probe=True)


if __name__ == "__main__":
    unittest.main()
