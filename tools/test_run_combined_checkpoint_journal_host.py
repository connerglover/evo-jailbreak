"""Synthetic 43-stage interruption and refusal controls for the host runner."""

import copy
import hashlib
from pathlib import Path
import tempfile
import unittest

from build_combined_checkpoint_journal import action, binding, build_record, commit
from run_combined_checkpoint_journal_host import run, step


def sha(data):
    return hashlib.sha256(data).hexdigest()


class HostControllerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        start, old = 0x1000, 0x3000
        self.hook_data = bytes(range(160))
        self.hook_header = b"2TE#" + bytes(range(40))
        stages = []
        for index in range(40):
            part = self.hook_data[index * 4:index * 4 + 4]
            stages.append({"index": index, "label": "data", "target_vma": hex(start + index * 4),
                           "bytes": 4, "content_sha256": sha(part)})
        for index, label, address, part in (
            (40, "header-tail", start + 164, self.hook_header[4:]),
            (41, "retire-old-GCFIXC", old + 4, b"\0"),
            (42, "header-magic", start + 160, self.hook_header[:4]),
        ):
            stages.append({"index": index, "label": label, "target_vma": hex(address),
                           "bytes": len(part), "content_sha256": sha(part)})
        for stage in stages:
            program = f"stage {stage['index']}\n".encode()
            path = Path(self.temp.name) / f"stage-{stage['index']}.py"
            path.write_bytes(program)
            stage["program"] = str(path)
            stage["program_sha256"] = sha(program)
        self.manifest = {"new_data_vma": hex(start), "new_header_vma": hex(start + 160),
                         "old_record_vma": hex(old + 100),
                         "layout": {"old_header": hex(old), "required_headers": []},
                         "data_sha256": sha(self.hook_data),
                         "header_sha256": sha(self.hook_header), "stages": stages}
        self.journal, self.journal_header = build_record(self.manifest,
                                                         self.hook_data, self.hook_header)
        _, self.targets = binding(self.manifest, self.hook_data, self.hook_header)
        self.flash = bytearray(b"\xff" * (16 + 0x4000))
        self.calls = []

    def runner(self, stage, program, flash):
        index = stage["index"]
        self.calls.append(index)
        self.assertEqual(sha(program), stage["program_sha256"])
        address, wanted = self.targets[index]
        flash[16 + address:16 + address + len(wanted)] = wanted

    def step(self, *, manifest=None, runner=None):
        return step(self.manifest if manifest is None else manifest,
                    self.hook_data, self.hook_header, self.journal,
                    self.journal_header, self.flash,
                    self.runner if runner is None else runner)

    def test_full_run_and_repeat_is_idempotent(self):
        result = run(self.manifest, self.hook_data, self.hook_header,
                     self.journal, self.journal_header, self.flash, self.runner)
        self.assertEqual(result.completed, 43)
        self.assertTrue(result.done)
        self.assertEqual(self.calls, list(range(43)))
        repeated = step(self.manifest, self.hook_data, self.hook_header,
                        result.journal_data, self.journal_header, self.flash, self.runner)
        self.assertEqual(repeated.journal_data, result.journal_data)
        self.assertFalse(repeated.ran_program)
        self.assertEqual(len(self.calls), 43)

    def test_interruption_after_output_before_journal_commit(self):
        def interrupted(stage, program, flash):
            self.runner(stage, program, flash)
            raise RuntimeError("power loss after stage output")

        with self.assertRaisesRegex(RuntimeError, "power loss"):
            self.step(runner=interrupted)
        self.assertEqual(action(self.journal, self.journal_header, self.manifest,
                                self.hook_data, self.hook_header,
                                bytes(self.flash))[0].completed, 0)
        resumed = self.step()
        self.assertEqual(resumed.completed, 1)
        self.assertFalse(resumed.ran_program)
        self.assertEqual(self.calls, [0])
        self.journal = resumed.journal_data
        next_stage = self.step()
        self.assertEqual((next_stage.completed, self.calls), (2, [0, 1]))

    def test_torn_journal_slot_resumes_without_rerunning_stage(self):
        address, wanted = self.targets[0]
        self.flash[16 + address:16 + address + len(wanted)] = wanted
        self.journal = commit(self.journal, self.journal_header, self.manifest,
                              self.hook_data, self.hook_header, bytes(self.flash),
                              0, words=1)
        result = self.step()
        self.assertEqual(result.completed, 1)
        self.assertFalse(result.ran_program)
        self.assertEqual(self.calls, [])

    def test_program_sha_and_manifest_drift_refused_before_run(self):
        stage = self.manifest["stages"][0]
        Path(stage["program"]).write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "program SHA-256"):
            self.step()
        self.assertEqual(self.calls, [])
        Path(stage["program"]).write_bytes(b"stage 0\n")
        changed = copy.deepcopy(self.manifest)
        changed["layout"]["old_header"] = hex(0x3100)
        with self.assertRaises(ValueError):
            self.step(manifest=changed)
        self.assertEqual(self.calls, [])

    def test_partial_wrong_and_outside_writes_do_not_commit(self):
        def partial(stage, program, flash):
            flash[16 + self.targets[0][0]] = 0

        with self.assertRaises(ValueError):
            self.step(runner=partial)
        self.assertEqual(self.journal, build_record(self.manifest,
                                                     self.hook_data, self.hook_header)[0])
        self.flash = bytearray(b"\xff" * len(self.flash))

        def outside(stage, program, flash):
            self.runner(stage, program, flash)
            flash[16 + 0x2000] = 0

        with self.assertRaisesRegex(ValueError, "outside its target"):
            self.step(runner=outside)
        self.assertEqual(action(self.journal, self.journal_header, self.manifest,
                                self.hook_data, self.hook_header,
                                bytes(self.flash))[0].completed, 0)

    def test_committed_output_drift_refused(self):
        result = self.step()
        self.journal = result.journal_data
        self.flash[16 + self.targets[0][0]] ^= 1
        with self.assertRaisesRegex(ValueError, "committed stage 0"):
            self.step()
        self.assertEqual(self.calls, [0])

    def advance_to_terminal(self):
        result = run(self.manifest, self.hook_data, self.hook_header,
                     self.journal, self.journal_header, self.flash,
                     self.runner, max_steps=42)
        self.assertEqual(result.completed, 42)
        self.assertFalse(result.done)
        self.journal = result.journal_data

    def test_terminal_intent_precedes_magic_and_done_requires_both(self):
        self.advance_to_terminal()
        intent = self.step()
        self.assertEqual((intent.completed, intent.done, intent.ran_program),
                         (42, False, False))
        self.assertEqual(self.calls, list(range(42)))
        self.journal = intent.journal_data
        progress, state = action(self.journal, self.journal_header, self.manifest,
                                 self.hook_data, self.hook_header, bytes(self.flash))
        self.assertEqual((progress.completed, progress.pending, state),
                         (42, "terminal-intent", "erased"))
        final = self.step()
        self.assertEqual((final.completed, final.done, final.ran_program),
                         (43, True, True))
        self.assertEqual(self.calls[-1], 42)
        repeated = step(self.manifest, self.hook_data, self.hook_header,
                        final.journal_data, self.journal_header, self.flash,
                        self.runner)
        self.assertTrue(repeated.done)
        self.assertFalse(repeated.ran_program)

    def test_terminal_torn_token_resumes_before_magic(self):
        self.advance_to_terminal()
        self.journal = commit(self.journal, self.journal_header, self.manifest,
                              self.hook_data, self.hook_header, bytes(self.flash),
                              42, words=1)
        progress, state = action(self.journal, self.journal_header, self.manifest,
                                 self.hook_data, self.hook_header, bytes(self.flash))
        self.assertEqual((progress.pending, state), ("terminal-word-prefix", "erased"))
        address, magic = self.targets[42]
        self.flash[16 + address:16 + address + len(magic)] = magic
        with self.assertRaisesRegex(ValueError, "precedes intent"):
            self.step()
        self.flash[16 + address:16 + address + len(magic)] = b"\xff" * len(magic)
        intent = self.step()
        self.assertFalse(intent.ran_program)
        self.assertEqual(intent.completed, 42)
        self.journal = intent.journal_data
        self.assertTrue(self.step().done)

    def test_magic_before_intent_corrupt_magic_layout_and_prior_drift_refused(self):
        self.advance_to_terminal()
        address, magic = self.targets[42]
        self.flash[16 + address:16 + address + len(magic)] = magic
        with self.assertRaisesRegex(ValueError, "precedes intent"):
            self.step()
        self.flash[16 + address:16 + address + len(magic)] = b"\xff" * len(magic)
        self.flash[16 + address] = 0
        with self.assertRaisesRegex(ValueError, "corrupt"):
            self.step()
        self.flash[16 + address] = 0xff
        changed = copy.deepcopy(self.manifest)
        changed["layout"]["required_headers"] = [["0x3100", "0x12345678"]]
        with self.assertRaises(ValueError):
            self.step(manifest=changed)
        self.journal = self.step().journal_data
        self.flash[16 + self.targets[0][0]] ^= 1
        with self.assertRaisesRegex(ValueError, "committed stage 0"):
            self.step()

    def test_crash_after_magic_write_recovers_from_persisted_intent(self):
        self.advance_to_terminal()
        self.journal = self.step().journal_data

        def interrupted(stage, program, flash):
            self.runner(stage, program, flash)
            raise RuntimeError("power loss after magic")

        with self.assertRaisesRegex(RuntimeError, "power loss"):
            self.step(runner=interrupted)
        final = self.step()
        self.assertTrue(final.done)
        self.assertFalse(final.ran_program)
        self.assertEqual(self.calls[-1], 42)


if __name__ == "__main__":
    unittest.main()
