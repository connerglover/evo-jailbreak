"""Host-only binding and recovery checks for one compact Archive journal."""

import copy
import hashlib
import unittest

from build_combined_checkpoint_journal import (
    DATA_BYTES, SLOTS_AT, SLOT_BYTES, _token, action,
    binding, build_record, commit, read,
)


def fixture():
    start, old = 0x1000, 0x2000
    data = bytes(range(220))
    header = b"2TE#" + bytes(range(40))
    stages = []
    for index in range(55):
        part = data[index * 4:index * 4 + 4]
        stages.append({"index": index, "label": "data", "target_vma": hex(start + index * 4),
                       "bytes": 4, "content_sha256": hashlib.sha256(part).hexdigest()})
    for index, label, address, part in (
        (55, "header-tail", start + len(data) + 4, header[4:]),
        (56, "retire-old-GCFIXC", old + 4, b"\0"),
        (57, "header-magic", start + len(data), header[:4]),
    ):
        stages.append({"index": index, "label": label, "target_vma": hex(address),
                       "bytes": len(part), "content_sha256": hashlib.sha256(part).hexdigest()})
    manifest = {"new_data_vma": hex(start), "new_header_vma": hex(start + len(data)),
                "old_record_vma": hex(old + 100), "layout": {"old_header": hex(old),
                "required_headers": [[hex(old), "0x12345678"]]},
                "data_sha256": hashlib.sha256(data).hexdigest(),
                "header_sha256": hashlib.sha256(header).hexdigest(),
                "source_sha256": "source intentionally excluded", "stages": stages}
    return manifest, data, header


class JournalTest(unittest.TestCase):
    def setUp(self):
        self.manifest, self.hook_data, self.hook_header = fixture()
        self.digest, self.targets = binding(self.manifest, self.hook_data, self.hook_header)
        self.data, self.header = build_record(self.manifest, self.hook_data, self.hook_header)
        self.flash = bytearray(b"\xff" * (16 + 0x3000))

    def read(self, data=None, header=None, manifest=None, hook_data=None):
        return read(self.data if data is None else data,
                    self.header if header is None else header,
                    self.manifest if manifest is None else manifest,
                    self.hook_data if hook_data is None else hook_data,
                    self.hook_header)

    def commit(self, data, stage, *, words=2):
        return commit(data, self.header, self.manifest, self.hook_data,
                      self.hook_header, bytes(self.flash), stage, words=words)

    def write_target(self, stage):
        address, target = self.targets[stage]
        self.flash[16 + address:16 + address + len(target)] = target

    def test_all_58_stages_and_restart(self):
        data = self.data
        self.assertEqual(len(data), DATA_BYTES)
        for stage in range(58):
            if stage != 57:
                self.write_target(stage)
            first = self.commit(data, stage, words=1)
            self.assertEqual(self.read(first).completed, stage)
            self.assertEqual(self.read(first).pending,
                             "terminal-word-prefix" if stage == 57 else "word-prefix")
            data = self.commit(first, stage)
            self.assertEqual(self.read(data).completed, min(stage + 1, 57))
        self.assertEqual(self.read(data).pending, "terminal-intent")
        self.assertEqual(action(data, self.header, self.manifest, self.hook_data,
                                self.hook_header, bytes(self.flash))[0].completed, 57)
        self.write_target(57)
        self.assertEqual(action(data, self.header, self.manifest, self.hook_data,
                                self.hook_header, bytes(self.flash))[0].completed, 58)
        with self.assertRaises(ValueError):
            self.commit(data, 58)

    def test_manifest_layout_target_and_hash_binding(self):
        for mutate in (
            lambda m: m["layout"]["required_headers"][0].__setitem__(1, "0xabcdef"),
            lambda m: m["stages"][0].__setitem__("target_vma", hex(0x1004)),
            lambda m: m["stages"][0].__setitem__("content_sha256", "0" * 64),
            lambda m: m.__setitem__("old_record_vma", hex(0x3000)),
        ):
            changed = copy.deepcopy(self.manifest)
            mutate(changed)
            with self.assertRaises(ValueError):
                self.read(manifest=changed)
        changed = copy.deepcopy(self.manifest)
        changed["source_sha256"] = "different host package"
        self.assertEqual(self.read(manifest=changed).completed, 0)
        wrong_data = bytearray(self.hook_data)
        wrong_data[0] ^= 1
        with self.assertRaises(ValueError):
            self.read(hook_data=bytes(wrong_data))

    def test_refuses_corruption_and_reordering(self):
        for offset in (48, SLOTS_AT + SLOT_BYTES, SLOTS_AT + 4, DATA_BYTES - 1):
            changed = bytearray(self.data)
            changed[offset] = 0
            with self.assertRaises(ValueError):
                self.read(bytes(changed))
        token = int.from_bytes(_token(self.digest, 0)[:4], "little")
        extra_zero = next(1 << bit for bit in range(32) if token & (1 << bit))
        changed = bytearray(self.data)
        changed[SLOTS_AT:SLOTS_AT + 4] = (0xffffffff ^ extra_zero).to_bytes(4, "little")
        with self.assertRaises(ValueError):
            self.read(bytes(changed))
        changed_header = bytearray(self.header)
        changed_header[4] = 0
        with self.assertRaises(ValueError):
            self.read(header=bytes(changed_header))

    def test_torn_words_duplicate_and_relocation(self):
        self.write_target(0)
        first = self.commit(self.data, 0, words=1)
        token = _token(self.digest, 0)
        commit_word = int.from_bytes(token[4:], "little")
        one_bit = next(1 << bit for bit in range(32) if not commit_word & (1 << bit))
        torn = bytearray(first)
        torn[SLOTS_AT + 4:SLOTS_AT + 8] = (0xffffffff ^ one_bit).to_bytes(4, "little")
        completed = self.commit(bytes(torn), 0)
        self.assertEqual(self.read(completed).completed, 1)
        with self.assertRaises(ValueError):
            self.commit(completed, 0)
        for offset in (96, 1104):
            archive = bytearray(b"\xff" * 4096)
            archive[offset:offset + len(completed)] = completed
            archive[offset + len(completed):offset + len(completed) + len(self.header)] = self.header
            self.assertEqual(self.read(archive[offset:offset + len(completed)],
                                       archive[offset + len(completed):offset + len(completed) + len(self.header)]).completed, 1)

    def test_stage_output_verification(self):
        progress, state = action(self.data, self.header, self.manifest,
                                 self.hook_data, self.hook_header, bytes(self.flash))
        self.assertEqual((progress.completed, state), (0, "erased"))
        with self.assertRaises(ValueError):
            self.commit(self.data, 0, words=1)
        address, target = self.targets[0]
        self.write_target(0)
        first = self.commit(self.data, 0, words=1)
        progress, state = action(first, self.header, self.manifest,
                                 self.hook_data, self.hook_header, bytes(self.flash))
        self.assertEqual((progress.completed, state), (0, "complete"))
        committed = self.commit(first, 0)
        self.assertEqual(action(committed, self.header, self.manifest,
                                self.hook_data, self.hook_header, bytes(self.flash))[0].completed, 1)
        self.flash[16 + address] ^= 1
        with self.assertRaises(ValueError):
            action(committed, self.header, self.manifest,
                   self.hook_data, self.hook_header, bytes(self.flash))


if __name__ == "__main__":
    unittest.main()
