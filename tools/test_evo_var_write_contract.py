"""Host controls for the proposed typed EVOP RAM-write request."""

from dataclasses import replace
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from evo_var_write_contract import (
    ABSENT, APPVAR, CREATE_LIST, Conflict, EXACT, HEADER, LIST,
    REPLACE_APPVAR_ONE, REPLACE_LIST_ONE, Request, Variable, apply, decode,
)


def numbers(*values: int) -> bytes:
    return struct.pack("<" + "H" * len(values), *values)


class TypedWriteContractTest(unittest.TestCase):
    def test_list_create_retry_and_archive_collision(self):
        request = Request(CREATE_LIST, LIST, "EVNEW", ABSENT, b"", numbers(1, 0, 999))
        self.assertEqual(HEADER.size, 40)
        self.assertEqual(decode(request.encode()), request)
        initial = {"OTHER": Variable(LIST, 1, numbers(3))}
        created, status = apply(request, initial)
        self.assertEqual(status, "changed")
        self.assertEqual(initial.keys(), {"OTHER"})
        self.assertEqual(created["EVNEW"].body, numbers(1, 0, 999))
        self.assertEqual(apply(request, created), (created, "already"))
        with self.assertRaises(Conflict):
            apply(request, initial, {"EVNEW"})
        with self.assertRaises(Conflict):
            apply(request, {"EVNEW": Variable(APPVAR, 1, b"else")})

    def test_list_replacement_is_single_element_compare_and_swap(self):
        expected = numbers(1, 0, 3)
        replacement = numbers(1, 0, 4)
        request = Request(REPLACE_LIST_ONE, LIST, "EVNEW", EXACT,
                          expected, replacement, 2)
        live = {"EVNEW": Variable(LIST, 1, expected)}
        changed, status = apply(decode(request.encode()), live)
        self.assertEqual((status, changed["EVNEW"].body), ("changed", replacement))
        self.assertEqual(apply(request, changed), (changed, "already"))
        self.assertEqual(live["EVNEW"].body, expected)
        with self.assertRaises(Conflict):
            apply(request, {"EVNEW": Variable(LIST, 1, numbers(1, 0, 5))})
        for invalid in (replace(request, offset=1),
                        replace(request, replacement=numbers(2, 0, 4)),
                        replace(request, replacement=numbers(1, 1, 3)),
                        replace(request, expected_mode=ABSENT)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                invalid.encode()

    def test_appvar_replace_one_byte_and_reject_other_mutations(self):
        current = bytes(i & 255 for i in range(492))
        changed = bytearray(current)
        changed[200] ^= 1
        request = Request(REPLACE_APPVAR_ONE, APPVAR, "EzDcSave", EXACT,
                          current, bytes(changed), 200)
        self.assertEqual(decode(request.encode()), request)
        live = {"EzDcSave": Variable(APPVAR, 1, current)}
        after, status = apply(request, live)
        self.assertEqual((status, after["EzDcSave"].body), ("changed", bytes(changed)))
        self.assertEqual(live["EzDcSave"].body, current)
        wrong = bytearray(changed)
        wrong[201] ^= 1
        with self.assertRaises(ValueError):
            replace(request, replacement=bytes(wrong)).encode()
        with self.assertRaises(Conflict):
            apply(request, {"EzDcSave": Variable(APPVAR, 1, b"\0" * 492)})
        with self.assertRaises(ValueError):
            replace(request, offset=31).encode()

    def test_wire_length_reserved_version_and_name_refusals(self):
        good = Request(CREATE_LIST, LIST, "EVNEW", ABSENT, b"", numbers(1)).encode()
        changes = []
        for at, byte in ((0, 0), (4, 2), (6, 39), (29, 1), (33, ord("q"))):
            item = bytearray(good)
            item[at] = byte
            changes.append(bytes(item))
        item = bytearray(good)
        struct.pack_into("<H", item, 26, 4)
        changes.extend((bytes(item), good + b"\0", good[:-1]))
        for raw in changes:
            with self.subTest(raw=raw[:40].hex()), self.assertRaises(ValueError):
                decode(raw)
        for invalid in (Request(CREATE_LIST, LIST, "evnew", ABSENT, b"", numbers(1)),
                        Request(CREATE_LIST, LIST, "ABCDE", ABSENT, b"", numbers(1000)),
                        Request(CREATE_LIST, LIST, "EVNEW", ABSENT, b"", numbers(1) * 9),
                        Request(99, LIST, "EVNEW", EXACT, numbers(1), numbers(2)),
                        Request(CREATE_LIST, LIST, "ÉVNEW", ABSENT, b"", numbers(1))):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                invalid.encode()

    @unittest.skipUnless(shutil.which("arm-none-eabi-gcc"), "Arm GNU compiler absent")
    def test_c_header_has_40_byte_arm_layout(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "contract.c"
            source.write_text('#include "evo_var_write_request.h"\n'
                              '_Static_assert(sizeof(evo_var_write_request_v1) == 40, "size");\n'
                              'int contract_size(void) { return (int)sizeof(evo_var_write_request_v1); }\n')
            subprocess.run(("arm-none-eabi-gcc", "-std=c11", "-Wall", "-Wextra",
                            "-Werror", "-fsyntax-only", "-I", str(root / "sdk"),
                            str(source)), check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
