"""Host-only recovery checks for the compact Archive progress record."""

import hashlib
import unittest

from build_combined_checkpoint_journal import (
    DATA_BYTES, ERASED, MAX_STAGES, SLOTS_AT, SLOT_BYTES,
    _token, build_record, commit, read,
)


DIGEST = hashlib.sha256(b"synthetic 58-stage manifest").digest()


class JournalTest(unittest.TestCase):
    def test_all_stages_and_restart(self):
        data, header = build_record(DIGEST, 58)
        self.assertEqual(len(data), DATA_BYTES)
        self.assertEqual((read(data, header, DIGEST, 58).completed,
                          read(data, header, DIGEST, 58).pending), (0, "erased"))
        for stage in range(58):
            first = commit(data, header, DIGEST, 58, stage, words=1)
            self.assertEqual(read(first, header, DIGEST, 58).completed, stage)
            self.assertEqual(read(first, header, DIGEST, 58).pending, "word-prefix")
            data = commit(first, header, DIGEST, 58, stage)
            self.assertEqual(read(data, header, DIGEST, 58).completed, stage + 1)
        self.assertEqual(read(data, header, DIGEST, 58).pending, "done")
        with self.assertRaises(ValueError):
            commit(data, header, DIGEST, 58, 58)

    def test_refuses_corruption_and_reordering(self):
        data, header = build_record(DIGEST, 58)
        for changed_digest in (hashlib.sha256(b"wrong").digest(),):
            with self.assertRaises(ValueError):
                read(data, header, changed_digest, 58)
        changed = bytearray(data)
        changed[48] ^= 1
        with self.assertRaises(ValueError):
            read(bytes(changed), header, DIGEST, 58)
        changed = bytearray(data)
        changed[SLOTS_AT + SLOT_BYTES:SLOTS_AT + 2 * SLOT_BYTES] = _token(DIGEST, 1)
        with self.assertRaises(ValueError):
            read(bytes(changed), header, DIGEST, 58)
        changed = bytearray(data)
        changed[SLOTS_AT + 4:SLOTS_AT + 8] = _token(DIGEST, 0)[4:]
        with self.assertRaises(ValueError):
            read(bytes(changed), header, DIGEST, 58)
        changed = bytearray(data)
        token = int.from_bytes(_token(DIGEST, 0)[:4], "little")
        extra_zero = next(1 << bit for bit in range(32) if token & (1 << bit))
        changed[SLOTS_AT:SLOTS_AT + 4] = (0xffffffff ^ extra_zero).to_bytes(4, "little")
        with self.assertRaises(ValueError):
            read(bytes(changed), header, DIGEST, 58)
        changed = bytearray(data)
        changed[-1] = 0
        with self.assertRaises(ValueError):
            read(bytes(changed), header, DIGEST, 58)
        with self.assertRaises(ValueError):
            build_record(DIGEST, MAX_STAGES + 1)

    def test_partial_word_can_finish_by_clearing_bits(self):
        data, header = build_record(DIGEST, 58)
        token = _token(DIGEST, 0)
        first = int.from_bytes(token[:4], "little")
        programmed = 0xffffffff & ~(~first & -~first)
        changed = bytearray(data)
        changed[SLOTS_AT:SLOTS_AT + 4] = programmed.to_bytes(4, "little")
        self.assertEqual(read(bytes(changed), header, DIGEST, 58).pending, "word-prefix")
        completed = commit(bytes(changed), header, DIGEST, 58, 0)
        self.assertEqual(read(completed, header, DIGEST, 58).completed, 1)

    def test_torn_commit_word_and_relocation(self):
        data, header = build_record(DIGEST, 58)
        data = commit(data, header, DIGEST, 58, 0, words=1)
        token = _token(DIGEST, 0)
        commit_word = int.from_bytes(token[4:], "little")
        one_bit = next(1 << bit for bit in range(32) if not commit_word & (1 << bit))
        changed = bytearray(data)
        changed[SLOTS_AT + 4:SLOTS_AT + 8] = (0xffffffff ^ one_bit).to_bytes(4, "little")
        self.assertEqual(read(bytes(changed), header, DIGEST, 58).pending, "word-prefix")
        completed = commit(bytes(changed), header, DIGEST, 58, 0)
        self.assertEqual(read(completed, header, DIGEST, 58).completed, 1)

        # The parser uses record bytes, not an absolute Archive address.
        for offset in (96, 1104):
            archive = bytearray(b"\xff" * 4096)
            archive[offset:offset + len(completed)] = completed
            archive[offset + len(completed):offset + len(completed) + len(header)] = header
            copied = archive[offset:offset + len(completed)]
            copied_header = archive[offset + len(completed):offset + len(completed) + len(header)]
            self.assertEqual(read(copied, copied_header, DIGEST, 58).completed, 1)

    def test_header_identity_and_duplicate_stage_refusal(self):
        data, header = build_record(DIGEST, 58)
        bad_header = bytearray(header)
        bad_header[4] = 0
        with self.assertRaises(ValueError):
            read(data, bytes(bad_header), DIGEST, 58)
        data = commit(data, header, DIGEST, 58, 0)
        with self.assertRaises(ValueError):
            commit(data, header, DIGEST, 58, 0)


if __name__ == "__main__":
    unittest.main()
