"""Synthetic host checks; the ARM compiler and guest are not used here."""

import hashlib
from dataclasses import replace
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from archive_checkpoint_scan import ARCHIVE_TOP, entries
from build import compile_payload
from build_combined_hook_stages import MeasuredLayout, build, validate
from build_combined_checkpoint_plan import (action, build as checkpoint_plan,
                                            classify, payloads, select)
from build_combined_checkpoint_lane import (compile_append, layout as checkpoint_lane,
                                            model_append)
from build_segmented_app_installer import fnv1a


def header(length: int) -> bytes:
    raw = bytearray(b"\xff" * 44)
    raw[:5] = b"2TE#\xff"
    struct.pack_into("<I", raw, 12, 17)
    struct.pack_into("<I", raw, 16, length)
    struct.pack_into("<I", raw, 24, 12)
    struct.pack_into("<8H", raw, 28,
                     *(0xE800 + ord(c) - 65 for c in "GCFIXC"), 0, 0)
    return bytes(raw)


def fixture(data_size=1024, full=False):
    flash = bytearray(b"EVOFLASH" + b"\0" * 8 + b"\xff" * 0x1000000)
    old_data = ARCHIVE_TOP - 512
    old = bytearray(b"\xaa" * 512)
    old[20:28] = b"GCFIXC\0\0"
    flash[16 + old_data:16 + ARCHIVE_TOP] = old
    flash[16 + ARCHIVE_TOP:16 + ARCHIVE_TOP + 44] = header(512)
    data = bytearray(((i * 37 + 11) & 255 for i in range(data_size)) if full
                     else b"\xff" * data_size)
    data[20:28] = b"GCFIXC\0\0"
    data[256:260] = b"ABCD"
    layout = MeasuredLayout(hashlib.sha256(flash).hexdigest(), old_data - 44,
                            old_data, ARCHIVE_TOP, 512,
                            fnv1a(bytes(old) + header(512)),
                            ((ARCHIVE_TOP, fnv1a(header(512))),))
    return bytes(flash), bytes(data), header(data_size), layout


def fake_compile(*args):
    source = Path(args[3])
    program = Path(args[5])
    program.write_bytes(hashlib.sha256(source.read_bytes()).digest())


class CombinedStagesTest(unittest.TestCase):
    def test_pinned_combined_header_matches_active_archive_name_metadata(self):
        from audit_launcher_registry import ROOT
        from build_v7_auto_evop_hook_guest import SOURCE, SOURCE_SHA256

        hook = ROOT / ".build/evop-home-auto-t9qzk81l/hook"
        data_path = hook / "GCFIXC.data.bin"
        header_path = hook / "GCFIXC.header.bin"
        if not all(path.is_file() for path in (SOURCE, data_path, header_path)):
            self.skipTest("pinned local emulator fixture is absent")
        source, data, meta = SOURCE.read_bytes(), data_path.read_bytes(), header_path.read_bytes()
        self.assertEqual(hashlib.sha256(source).hexdigest(), SOURCE_SHA256)
        self.assertEqual(struct.unpack_from("<I", meta, 24)[0], 16)
        old, = (item for item in entries(source) if item.name == "GCFIXC" and item.status == 255)
        old_raw = source[16 + old.data:16 + old.header + 44]
        layout = MeasuredLayout(SOURCE_SHA256, entries(source)[-1].data - 44,
                                old.data, old.header, old.length, fnv1a(old_raw),
                                tuple((item.header, fnv1a(source[16 + item.header:16 + item.header + 44]))
                                      for item in entries(source)),
                                tuple((item.data, item.length,
                                       fnv1a(source[16 + item.data:16 + item.data + item.length]))
                                      for item in entries(source)
                                      if item != old and item.length))
        start, _, _ = validate(source, data, meta, layout, 256)
        self.assertEqual(start, layout.free_header - len(data))
        self.assertTrue(layout.required_spans)
        with self.assertRaisesRegex(ValueError, "cover every other Archive payload"):
            validate(source, data, meta, replace(layout, required_spans=()), 256)
        changed = bytearray(meta)
        struct.pack_into("<I", changed, 24, 12)
        with self.assertRaisesRegex(ValueError, "name metadata differs"):
            validate(source, data, bytes(changed), layout, 256)

    @unittest.skipUnless(shutil.which("arm-none-eabi-gcc") and
                         shutil.which("arm-none-eabi-readelf"), "GNU ARM toolchain absent")
    def test_real_compiler_all_stages_for_14080_bytes(self):
        source, data, meta, layout = fixture(14080, full=True)
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "stages"
            result = build(output, source, data, meta, layout)
            self.assertEqual(len(result["stages"]), 58)
            self.assertEqual(result["data_sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(result["header_sha256"], hashlib.sha256(meta).hexdigest())
            self.assertEqual(json.loads((output / "manifest.json").read_text()), result)
            plan = checkpoint_plan(result, data, meta, source)
            self.assertEqual(len(plan["checkpoints"]), 59)
            self.assertEqual(plan["stage_count"], 58)
            lane = checkpoint_lane(source, plan, len(data))
            self.assertLess(lane["hook_start"], lane["final_hook_header"])
            self.assertLess(lane["final_hook_header"], lane["positions"][-1]["data"])
            one = model_append(source, plan, lane, 1)
            self.assertEqual(model_append(one, plan, lane, 1), one)
            first_checkpoint = plan["checkpoints"][0]
            checkpoint_data = bytes.fromhex(first_checkpoint["data_hex"])
            checkpoint_header = bytes.fromhex(first_checkpoint["header_hex"])
            checkpoint_position = lane["positions"][0]
            prefix = bytearray(source)
            prefix[16 + checkpoint_position["data"]:16 + checkpoint_position["data"] + 8] = checkpoint_data[:8]
            self.assertEqual(model_append(bytes(prefix), plan, lane, 1), one)
            tail_prefix = bytearray(source)
            tail_prefix[16 + checkpoint_position["data"]:16 + checkpoint_position["header"]] = checkpoint_data
            tail_prefix[16 + checkpoint_position["header"] + 4:16 + checkpoint_position["header"] + 12] = checkpoint_header[4:12]
            self.assertEqual(model_append(bytes(tail_prefix), plan, lane, 1), one)
            damaged_checkpoint = bytearray(prefix)
            damaged_checkpoint[16 + checkpoint_position["data"]] = 0
            with self.assertRaisesRegex(ValueError, "damaged"):
                model_append(bytes(damaged_checkpoint), plan, lane, 1)
            final_lane = model_append(one, plan, lane, 59)
            self.assertEqual(model_append(final_lane, plan, lane, 59), final_lane)
            with self.assertRaisesRegex(ValueError, "chain differs"):
                model_append(final_lane, plan, lane, 58)
            overfull = {**plan, "checkpoints": plan["checkpoints"] + plan["checkpoints"][:5]}
            with self.assertRaisesRegex(ValueError, "record bound"):
                checkpoint_lane(source, overfull, len(data))
            occupied = bytearray(source)
            occupied[16 + lane["hook_start"]] = 0
            with self.assertRaisesRegex(ValueError, "source or hook"):
                checkpoint_lane(bytes(occupied), plan, len(data))
            occupied_plan = {**plan, "binding": {**plan["binding"],
                "source_sha256": hashlib.sha256(occupied).hexdigest()}}
            with self.assertRaisesRegex(ValueError, "occupied"):
                checkpoint_lane(bytes(occupied), occupied_plan, len(data))
            relocated = bytearray(one)
            relocated[16 + layout.old_header + 4] = 0
            with self.assertRaisesRegex(ValueError, "chain changed"):
                model_append(bytes(relocated), plan, lane, 2)
            for index in range(59):
                compiled = compile_append(plan, lane, index, output / f"append-{index}")
                self.assertLessEqual(compiled["payload_bytes"], 32768)
                source_text = (output / f"append-{index}" / f"append-{index:02d}.c").read_text()
                self.assertIn(f"cursor == 0x{lane['positions'][index]['header']:08x}u", source_text)
            wanted = payloads(result, data, meta, source)
            records = [(bytes.fromhex(c["data_hex"]), bytes.fromhex(c["header_hex"]))
                       for c in plan["checkpoints"]]
            for index in (0, 28, 55, 56, 57):
                flash = bytearray(source)
                for prior in range(index):
                    address = int(result["stages"][prior]["target_vma"], 16)
                    flash[16 + address:16 + address + len(wanted[prior])] = wanted[prior]
                address = int(result["stages"][index]["target_vma"], 16)
                self.assertEqual(action(plan, records[:index + 1], result, data,
                                        meta, source, bytes(flash)), (index, "erased"))
                if index in (0, 28, 55):
                    count = 16 if index == 55 else 24
                    flash[16 + address:16 + address + count] = wanted[index][:count]
                    self.assertEqual(action(plan, records[:index + 1], result, data,
                                            meta, source, bytes(flash)),
                                     (index, "word-prefix"))
                damaged = bytearray(flash)
                damaged[16 + address] = 0 if wanted[index][0] != 0 else 1
                with self.assertRaisesRegex(ValueError, "damaged"):
                    action(plan, records[:index + 1], result, data,
                           meta, source, bytes(damaged))
                flash[16 + address:16 + address + len(wanted[index])] = wanted[index]
                self.assertEqual(action(plan, records[:index + 1], result, data,
                                        meta, source, bytes(flash)), (index, "complete"))
                if index == 57:
                    self.assertEqual(action(plan, records, result, data,
                                            meta, source, bytes(flash)), (58, "done"))
            for stage in result["stages"]:
                src = Path(stage["source"])
                program = Path(stage["program"])
                self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(),
                                 stage["source_sha256"])
                self.assertEqual(hashlib.sha256(program.read_bytes()).hexdigest(),
                                 stage["program_sha256"])
                payload, _ = compile_payload(src, output / program.stem)
                self.assertLessEqual(len(payload), 32768)
                relocation = subprocess.check_output(
                    ("arm-none-eabi-readelf", "-r",
                     str(output / program.stem / "payload.o")), text=True)
                self.assertIn("There are no relocations", relocation)

    def test_stage_sources_and_hashes(self):
        source, data, meta, layout = fixture()
        with tempfile.TemporaryDirectory() as folder, \
                patch("build_segmented_app_installer.run", fake_compile), \
                patch("build_combined_hook_stages.run", fake_compile):
            result = build(Path(folder) / "stages", source, data, meta, layout)
            stages = result["stages"]
            self.assertEqual([s["label"] for s in stages],
                             ["data", "data", "header-tail",
                              "retire-old-GCFIXC", "header-magic"])
            for stage in stages:
                self.assertEqual(stage["source_sha256"],
                                 hashlib.sha256(Path(stage["source"]).read_bytes()).hexdigest())
                self.assertEqual(stage["program_sha256"],
                                 hashlib.sha256(Path(stage["program"]).read_bytes()).hexdigest())
            first = Path(stages[0]["source"]).read_text()
            second = Path(stages[1]["source"]).read_text()
            retire = Path(stages[3]["source"]).read_text()
            magic = Path(stages[4]["source"]).read_text()
            self.assertIn("check_erased:", first)
            self.assertIn("partial_occupied:", first)
            self.assertIn("fingerprint_span_1:", first)
            self.assertIn("fingerprint_next:", second)
            tail = Path(stages[2]["source"]).read_text()
            self.assertIn(f"ldr r0,=0x{layout.free_header:08x}", tail)
            self.assertIn(f"ldr r1,=0x{fnv1a(b'\xff' * 4):08x}", tail)
            self.assertLess(tail.index(f"ldr r0,=0x{layout.free_header:08x}"),
                            tail.index("same_next:"))
            self.assertIn("ldr r1,=556", retire)
            self.assertIn("ldr r0,=0x00fffdd4", retire)
            self.assertIn("bne wrong_layout", magic)
            self.assertLess(magic.index("fingerprint_completed:"),
                            magic.index("fingerprint_next:"))
            self.assertLess(magic.index("stage_incomplete:"),
                            magic.index("fingerprint_next:"))
            self.assertIn(f"ldr r1,=0x{fnv1a(data + meta):08x}", magic)
            self.assertEqual([s["bytes"] for s in stages], [256, 256, 40, 1, 4])

    def test_refuses_wrong_layout_and_occupied_span(self):
        source, data, meta, layout = fixture()
        with self.assertRaisesRegex(ValueError, "measured SHA"):
            validate(source, data, meta, replace(layout, source_sha256="0" * 64), 256)
        occupied = bytearray(source)
        occupied[16 + layout.free_header - len(data)] = 0
        bad_layout = MeasuredLayout(hashlib.sha256(occupied).hexdigest(),
                                    layout.free_header, layout.old_data,
                                    layout.old_header, layout.old_length,
                                    layout.old_record_fnv1a32, layout.required_headers)
        with self.assertRaisesRegex(ValueError, "occupied"):
            validate(bytes(occupied), data, meta, bad_layout, 256)
        with self.assertRaisesRegex(ValueError, "required headers"):
            validate(source, data, meta,
                     MeasuredLayout(layout.source_sha256, layout.free_header,
                                    layout.old_data, layout.old_header,
                                    layout.old_length, layout.old_record_fnv1a32, ()), 256)
        with self.assertRaisesRegex(ValueError, "mutable status"):
            validate(source, data, meta,
                     replace(layout, required_spans=((layout.old_header, 44,
                        fnv1a(source[16 + layout.old_header:16 + layout.old_header + 44])),)),
                     256)

    def test_checkpoint_progression_and_prefix_resume(self):
        source, data, meta, layout = fixture()
        with tempfile.TemporaryDirectory() as folder, \
                patch("build_segmented_app_installer.run", fake_compile), \
                patch("build_combined_hook_stages.run", fake_compile):
            manifest = build(Path(folder) / "stages", source, data, meta, layout)
            plan = checkpoint_plan(manifest, data, meta, source)
            records = [(bytes.fromhex(c["data_hex"]), bytes.fromhex(c["header_hex"]))
                       for c in plan["checkpoints"]]
            self.assertEqual(select(plan, records[:2]), 1)
            with self.assertRaisesRegex(ValueError, "completed stage 0"):
                action(plan, records[:2], manifest, data, meta, source, source)
            self.assertEqual(action(plan, records[:1], manifest, data, meta,
                                    source, source), (0, "erased"))
            first = manifest["stages"][0]
            address = int(first["target_vma"], 16)
            partial = bytearray(source)
            partial[16 + address:16 + address + 24] = data[:24]
            self.assertEqual(action(plan, records[:1], manifest, data, meta,
                                    source, bytes(partial)), (0, "word-prefix"))
            partial[16 + address:16 + address + 256] = data[:256]
            self.assertEqual(action(plan, records[:1], manifest, data, meta,
                                    source, bytes(partial)), (0, "complete"))
            self.assertEqual(action(plan, records[:2], manifest, data, meta,
                                    source, bytes(partial)), (1, "erased"))
            partial[16 + address + 4] = 0
            with self.assertRaisesRegex(ValueError, "damaged"):
                action(plan, records[:1], manifest, data, meta, source, bytes(partial))
            for bad in ([records[0], records[0]], [records[1]],
                        [records[0], records[2]]):
                with self.assertRaisesRegex(ValueError, "duplicate|out-of-order"):
                    select(plan, bad)
            with self.assertRaisesRegex(ValueError, "out-of-order"):
                select(plan, [records[0], records[2], records[1]])
            wrong = dict(plan, manifest_sha256="0" * 64)
            with self.assertRaisesRegex(ValueError, "mismatched"):
                select(wrong, records[:1])
            altered = bytearray(records[0][0])
            altered[35] ^= 1
            with self.assertRaises(ValueError):
                select(plan, [(bytes(altered), records[0][1])])
            for key, value in (("old_record_vma", "0x12345678"),
                               ("layout", {**manifest["layout"], "required_spans": [["0x1234", 4, "0x9999"]]})):
                changed = {**manifest, key: value}
                with self.assertRaisesRegex(ValueError, "binding differs"):
                    action(plan, records[:1], changed, data, meta, source, source)
            duplicated = {**manifest, "stages": [dict(item) for item in manifest["stages"]]}
            duplicated["stages"][0]["label"] = "header-tail"
            with self.assertRaisesRegex(ValueError, "stage order"):
                checkpoint_plan(duplicated, data, meta, source)
            self.assertEqual(classify(b"ABCD", b"ABCD"), "complete")


if __name__ == "__main__":
    unittest.main()
