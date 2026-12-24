"""Independent quotient bounds, observed constants and the user-facing table."""
from importlib import import_module
from pathlib import Path
import re
import subprocess
import sys
import unittest

formula = import_module("scripts.check-formula")
SCRIPT = Path(formula.__file__)
BUS = 104_803_360
TSC = 2_100_000_000
SCALE = 2**32
NUM = 10**9 * SCALE
LIMIT = 2**64 - 1


class Arithmetic(unittest.TestCase):
    def test_observed_bus_and_prediction(self):
        cvt, before, after = formula.calculate(BUS)
        self.assertEqual((cvt, before, after), (40_981_198_465, BUS, 450_127_003))
        self.assertAlmostEqual(after / before, 4.294967289, places=9)
        self.assertAlmostEqual(before / after, 0.23283064365, places=8)

    def test_example_tsc(self):
        self.assertEqual(formula.calculate(TSC), (2_045_222_521, TSC, 9_019_431_325))

    def test_integer_bounds_including_extremes(self):
        for freq in [1, 2, 10**9, SCALE, NUM // 2, NUM - 1, NUM] + [
                2**i + delta for i in range(1, 62) for delta in (-1, 0, 1)]:
            cvt, before, after = formula.calculate(freq)
            for numerator, divisor, quotient in (
                    (NUM, freq, cvt), (NUM, cvt, before), (LIMIT, cvt, after)):
                self.assertIs(type(quotient), int)
                self.assertLessEqual(quotient * divisor, numerator)
                self.assertLess(numerator, (quotient + 1) * divisor)

    def test_round_trip_scale_and_monotonicity(self):
        previous = None
        for freq in range(10_000_000, 10_000_000_001, 1_000_003):
            cvt, before, after = formula.calculate(freq)
            # NUM = freq * cvt + remainder, with 0 <= remainder < freq.
            self.assertLessEqual(freq, before)
            self.assertLessEqual(before - freq, (freq - 1) // cvt)
            self.assertAlmostEqual(after / freq, SCALE / 10**9, delta=1e-7)
            self.assertAlmostEqual(after / before, SCALE / 10**9, delta=1e-7)
            if previous:
                self.assertLessEqual(cvt, previous[0])
                self.assertGreaterEqual(before, previous[1])
                self.assertGreaterEqual(after, previous[2])
            previous = cvt, before, after

    def test_round_trip_is_not_an_identity(self):
        self.assertGreater(formula.calculate(NUM - 1)[1], NUM - 1)
        self.assertEqual(formula.calculate(10**9)[2], SCALE - 1)

    def test_domain(self):
        for value in (False, True, None, "1", 1.5, 0, -1, NUM + 1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                formula.calculate(value)


class Command(unittest.TestCase):
    def invoke(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args],
                              capture_output=True, text=True)

    def test_defaults(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, self.invoke("--bus-freq", str(BUS),
                                                   "--tsc-freq", str(TSC)).stdout)
        self.assertIn("4.294967296", result.stdout)
        self.assertIn("0.23283064365", result.stdout)

    def test_round_trip_table(self):
        for bus, tsc in ((BUS, TSC), (100_000_000, 3_333_333_333)):
            result = self.invoke("--bus-freq", str(bus), "--tsc-freq", str(tsc))
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = result.stdout.split("\n\n")
            for name, hz, table in zip(("bus", "tsc"), (bus, tsc), rows):
                self.assertTrue(table.startswith(f"{name}: freq={hz}\n"))
                values = re.findall(r"(\w+FCvt\w+) = .*? = (\d+)", table)
                self.assertEqual([v[0] for v in values],
                                 [name + "FCvtt2n", name + "FCvtn2t", name + "FCvtn2t"])
                self.assertEqual(tuple(int(v[1]) for v in values), formula.calculate(hz))

    def test_invalid_arguments_no_partial_table(self):
        for option in ("--bus-freq", "--tsc-freq"):
            for value in ("", "-7", "0", "1.5", "Hz", str(NUM + 1)):
                with self.subTest(option=option, value=value):
                    result = self.invoke(option, value)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn(option, result.stderr)
                    self.assertIn("Hz", result.stderr)
                    self.assertEqual(result.stdout, "")


class HardwareLog(unittest.TestCase):
    def test_observed_conversions(self):
        for filename in ("README.md", "README.ko.md", "CHANGELOG.md",
                         "RELEASE_NOTES_v1.0.0.md", "TEST-PLAN.md"):
            lines = (SCRIPT.parents[1] / filename).read_text(encoding="utf-8").splitlines()
            for index, line in enumerate((
                    "OCAK: BusFreq = 104803002Hz, BusFCvtt2n = 40981338454, BusFCvtn2t = 104803002",
                    "OCAK: TscFreq = 2096060040Hz, TscFCvtt2n = 2049066922, TscFCvtn2t = 2096060040",
                    "OCAK: BusFreq = 104803224Hz, BusFCvtt2n = 40981251645, BusFCvtn2t = 450126419",
                    "OCAK: TscFreq = 2096064499Hz, TscFCvtt2n = 2049062563, TscFCvtn2t = 9002528476",
            )):
                self.assertIn(line, lines)
                hz, forward, inverse = map(int, re.findall(r"= (\d+)", line))
                result = formula.calculate(hz)
                self.assertEqual((forward, inverse), (result[0], result[1 + index // 2]))
