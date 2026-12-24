"""Minimal in-memory PE32+ layout. No compiler or firmware needed."""
import contextlib
import hashlib
import io
import os
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
from unittest.mock import patch

from scripts import verify_diff as diff


def image():
    data = bytearray(512)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 64)
    struct.pack_into("<4sHHIIIHH", data, 64, b"PE\0\0", 0x8664, 1, 0, 0, 0, 120, 0)
    struct.pack_into("<H", data, 88, 0x20B)
    struct.pack_into("<I", data, 104, 4096)
    struct.pack_into("<H", data, 156, 10)
    struct.pack_into("<III", data, 196, 1, 8192, 24)
    struct.pack_into("<8sIIII", data, 208, b".pdata", 36, 8192, 48, 256)
    struct.pack_into("<III", data, 256, 4112, 4128, 0)
    struct.pack_into("<III", data, 268, 4096, 4112, 0)
    return data


class Headers(unittest.TestCase):
    def test_fields_ranges_and_padding(self):
        data = image()
        data[292:304] = bytes([1]) * 12
        pe = diff.parse_headers(data)
        self.assertEqual((pe["machine"], pe["entry"], pe["subsystem"]), (0x8664, 4096, 10))
        self.assertEqual(pe["dirs"], [(8192, 24)])
        self.assertEqual(pe["secs"][0]["rptr"], 256)
        self.assertEqual(diff.pdata_functions(pe), [(4096, 4112), (4112, 4128)])

    def test_headers_end_after_section_table(self):
        data = image()
        pe = diff.parse_headers(data)
        self.assertEqual(pe["headers"], data[:248])
        data[247] = 1
        self.assertNotEqual(pe["headers"], diff.parse_headers(data)["headers"])

    def test_truncations(self):
        for size in range(304):
            with self.subTest(size=size), self.assertRaises(ValueError):
                diff.parse_headers(image()[:size])

    def test_invalid_headers(self):
        for offset, value in ((0, 0), (60, 255), (64, 0), (68, 0),
                              (84, 0), (88, 0), (196, 2), (229, 3)):
            data = image()
            data[offset] = value
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                diff.parse_headers(data)

    def test_inverted_function(self):
        data = image()
        struct.pack_into("<I", data, 260, 4112)
        with self.assertRaises(ValueError):
            diff.pdata_functions(diff.parse_headers(data))

    def test_hash_and_file_reader(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture"
            path.write_bytes(image() + bytes(1 << 20))
            self.assertEqual(diff.sha256(path), hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(diff.parse_pe(path)["magic"], 0x20B)


class Instructions(unittest.TestCase):
    def test_mask_targets_keep_constants(self):
        self.assertEqual(diff.normalize(" callq  0x12 <.text+0x2> # note"), "callq <ADDR>")
        self.assertEqual(diff.normalize("leaq -0x8(%rip), %rax"), "leaq <RIP>(%rip), %rax")
        self.assertNotEqual(diff.normalize("movq $-0x1, %rax"),
                            diff.normalize("movq $0x3b9aca0000000000, %rax"))
        self.assertNotEqual(diff.normalize("divq %r8"), diff.normalize("divq %r9"))

    def test_parse_mixed_whitespace(self):
        self.assertEqual(diff.parse_instructions("label:\n 1A:\tretq # x\n 1b:   nop"),
                         [(26, "retq", "retq"), (27, "nop", "nop")])
        with self.assertRaises(ValueError):
            diff.parse_instructions("no code")

    def test_exclusive_end_and_gaps(self):
        ranges = [(1, 3), (4, 7)]
        self.assertEqual(diff.containing_function(ranges, [6, 4]), (4, 7))
        for addresses in ([], [3], [7], [2, 4], [0]):
            self.assertIsNone(diff.containing_function(ranges, addresses))

    def test_deletion_at_end_checks_original_side(self):
        a = diff.parse_instructions("1000: nop\n1010: retq\n1020: nop")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample"
            path.write_bytes(image())
            with patch.object(diff, "disassemble", side_effect=[a, a[:1]]), \
                    contextlib.redirect_stdout(io.StringIO()):
                report = diff.compare(path, path)
            self.assertIn("unpatched: 0x1010..0x1020", report)
            self.assertIn("patched: no changed instructions", report)
            self.assertIn("equal instructions=1 of 1", report)

    def test_no_input_overwrite(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            diff.main(["left", "right", "left"])


PAIR = (os.getenv("OC_BEFORE"), os.getenv("OC_AFTER"))


@unittest.skipUnless(shutil.which("llvm-objdump") and all(p and Path(p).is_file() for p in PAIR),
                     "optional: set OC_BEFORE and OC_AFTER and install llvm-objdump")
class LocalPair(unittest.TestCase):
    def test_disassembly_range(self):
        for path in PAIR:
            functions = diff.pdata_functions(diff.parse_pe(path))
            self.assertTrue(functions)
            instructions = diff.disassemble(path)
            self.assertTrue(any(functions[0][0] <= addr < functions[0][1]
                                for addr, _, _ in instructions))
