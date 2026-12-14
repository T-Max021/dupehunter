import json
import tempfile
import unittest
from pathlib import Path

import dupehunter as dh


class DupeHunterTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        (self.dir / "sub").mkdir()
        (self.dir / "a.txt").write_text("hello world")
        (self.dir / "sub" / "a copy.txt").write_text("hello world")
        (self.dir / "b.txt").write_text("hello WORLD")          # same size, different content
        big = b"x" * (dh.CHUNK + 10)
        (self.dir / "big1.bin").write_bytes(big + b"1")         # same first chunk, different end
        (self.dir / "big2.bin").write_bytes(big + b"2")
        (self.dir / ".hidden.txt").write_text("hello world")

    def tearDown(self):
        self._tmp.cleanup()

    def test_finds_only_real_duplicates(self):
        groups = dh.find_duplicates([self.dir])
        self.assertEqual(len(groups), 1)
        names = sorted(p.name for p in groups[0])
        self.assertEqual(names, ["a copy.txt", "a.txt"])
        self.assertEqual(groups[0][0].name, "a.txt")  # shortest path is kept

    def test_hidden_included_when_asked(self):
        groups = dh.find_duplicates([self.dir], skip_hidden=False)
        self.assertEqual(len(groups[0]), 3)

    def test_min_size(self):
        self.assertEqual(dh.find_duplicates([self.dir], min_size=1000), [])

    def test_wasted(self):
        self.assertEqual(dh.wasted(dh.find_duplicates([self.dir])), len("hello world"))

    def test_parse_and_human(self):
        self.assertEqual(dh.parse_size("1MB"), 1024**2)
        self.assertEqual(dh.parse_size("1.5 kb"), 1536)
        self.assertEqual(dh.parse_size("42"), 42)
        self.assertEqual(dh.human(2048), "2.0 KB")

    def test_delete_moves_to_trash_and_logs(self):
        out = self.dir / "r.json"
        self.assertEqual(dh.main([str(self.dir), "--delete", "--yes", "--json", str(out)]), 0)
        trash = self.dir / dh.TRASH_NAME
        self.assertTrue((self.dir / "a.txt").exists())
        self.assertFalse((self.dir / "sub" / "a copy.txt").exists())
        log = json.loads((trash / "restore-log.json").read_text())
        self.assertEqual(len(log), 1)
        self.assertTrue(out.exists())
        # the trash folder is skipped on the next scan
        self.assertEqual(dh.find_duplicates([self.dir]), [])

    def test_bad_path(self):
        self.assertEqual(dh.main([str(self.dir / "nope")]), 2)


if __name__ == "__main__":
    unittest.main()
