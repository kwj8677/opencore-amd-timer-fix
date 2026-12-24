"""Catch transcription errors without needing the original PE files."""
import hashlib
from importlib import import_module
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
calculate = import_module("scripts.check-formula").calculate


class ReleaseRecord(unittest.TestCase):
    def test_calculator_and_localized_examples_agree(self):
        for name in ("README.md", "README.ko.md"):
            doc = (ROOT / name).read_text(encoding="utf-8")
            for freq in (104_803_360, 2_100_000_000):
                cvt, before, after = calculate(freq)
                cells = f"{freq:,} | {cvt:,} | {before:,} | **{after:,}** | {after/before:.9f}"
                self.assertIn(cells, doc)
            observed = re.search(r"BusFreq = (\d+)Hz, BusFCvtt2n = (\d+), BusFCvtn2t = (\d+)", doc)
            hz, forward, inverse = map(int, observed.groups())
            self.assertEqual((forward, inverse), calculate(hz)[:2])

    def test_same_six_fingerprints(self):
        def fingerprints(name):
            doc = (ROOT / name).read_text(encoding="utf-8")
            return re.findall(r"\x60([^ \x60]+\.efi)\x60 \| ([\d,]+) \| \x60([0-9a-f]{64})\x60", doc)

        reference = fingerprints("README.md")
        self.assertEqual(len(set(h for _, _, h in reference)), 6)
        for name in ("README.ko.md", "RELEASE_NOTES_v1.0.0.md"):
            self.assertEqual(reference, fingerprints(name))

    def test_patch_digest(self):
        digest = hashlib.sha256((ROOT / "pair.patch").read_bytes()).hexdigest()
        for name in ("README.md", "README.ko.md"):
            self.assertIn(digest, (ROOT / name).read_text(encoding="utf-8"))

    def test_two_inverse_lines_only(self):
        lines = (ROOT / "pair.patch").read_text().splitlines()
        changes = [line for line in lines[2:] if line.startswith(("+", "-"))]
        self.assertEqual(len(changes), 4)
        for index, clock in enumerate(("bus", "tsc")):
            remove, add = changes[2 * index:2 * index + 2]
            self.assertIn(clock + "FCvtn2tValue", remove)
            self.assertEqual(remove.replace("-", "+", 1).replace(
                "(1000000000ULL << 32)", "0xFFFFFFFFFFFFFFFFULL"), add)
