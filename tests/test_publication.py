"""Build all negative cases at runtime. Keep even test sources publishable."""
import contextlib
import io
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from scripts import scan_publication as policy

ROOT = Path(__file__).resolve().parents[1]


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_policy_checks_itself_and_every_term(self):
        self.assertFalse(list(policy.classify(Path(policy.__file__).read_text())))
        for value in policy.DENY:
            self.assertIn("restricted term", list(policy.classify(value.upper())))

    def test_sensitive_shapes(self):
        digits = "1"
        for example in (
            "/ho" + "me/", "\\Use" + "rs\\", "a" + "@" + "b.test",
            ".".join([digits] * 4), ":".join([digits] * 8), ":" * 2 + digits,
            "-".join(digits * n for n in (8, 4, 4, 4, 12)),
            "-".join(digits * n for n in (3, 3, 4)),
            "token" + "=" + "x" * 24, "gh" + "p_" + "z" * 36,
            "SerialNumber" + "=" + digits, "api_key" + ": " + "z" * 12,
        ):
            self.assertTrue(list(policy.classify(example)))

    def test_hidden_text_and_redacted_output(self):
        path = self.root / ".hidden"
        path.mkdir()
        value = policy.DENY[0]
        (path / value).write_text("ok\n" + value)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.assertEqual(policy.main([str(self.root)]), 1)
        self.assertIn("line 2", output.getvalue())
        self.assertNotIn(value, output.getvalue())

    def test_artifact_names_and_binary_data(self):
        for ext in (".EFI", ".zip", ".img", ".aml", ".bin", ".pyc"):
            (self.root / ("sample" + ext)).touch()
        (self.root / "driver.kext").mkdir()
        self.assertEqual(list(policy.scan(self.root)).count("artifact"), 7)
        for data in (bytes([255]), bytes(1), bytes([2])):
            (self.root / "notes").write_bytes(data)
            self.assertIn("binary", list(policy.scan(self.root)))

    def test_artifact_in_ignored_build_tree(self):
        ignored = self.root / "oc-build"
        ignored.mkdir()
        (self.root / ".gitignore").write_text("oc-build/")
        (ignored / "driver.EfI").touch()
        self.assertIn("artifact", list(policy.scan(self.root)))

    def test_public_numeric_context(self):
        for line in ("BusFreq = 104803360Hz", "2.16.03", "0.23283064365",
                     "104,803,360", "3d360: divq %rsi", "a" * 64):
            self.assertEqual(list(policy.classify(line)), [])

    def test_metadata_and_links(self):
        (self.root / ".git").mkdir()
        (self.root / ".git" / "index").write_bytes(bytes(1))
        (self.root / "guide").write_text("정적 검증\n", encoding="utf-8")
        self.assertEqual(list(policy.scan(self.root)), [])
        (self.root / "link").symlink_to(self.root)
        self.assertEqual(list(policy.scan(self.root)), ["symbolic link"])
        self.assertTrue(list(policy.scan(self.root / "absent")))

    def test_markdown_tables_are_well_formed(self):
        separator = re.compile(r"^\s*\|?\s*:?-{3,}")
        for name in ("README.md", "README.ko.md", "CHANGELOG.md",
                     "RELEASE_NOTES_v1.0.0.md", "TEST-PLAN.md"):
            lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
            index, fenced = 0, False
            while index < len(lines):
                line = lines[index]
                if line.lstrip().startswith("```"):
                    fenced = not fenced
                    index += 1
                    continue
                if (not fenced and line.lstrip().startswith("|")
                        and index + 1 < len(lines)
                        and separator.match(lines[index + 1])):
                    columns = line.count("|")
                    rows = []
                    cursor = index + 2
                    while cursor < len(lines) and lines[cursor].lstrip().startswith("|"):
                        rows.append(lines[cursor])
                        cursor += 1
                    self.assertTrue(rows, f"{name}:{index + 1}: table has no rows")
                    for offset, row in enumerate(rows, 2):
                        self.assertEqual(row.count("|"), columns,
                                         f"{name}:{index + offset + 1}: column count")
                    index = cursor
                    continue
                index += 1
