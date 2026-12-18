"""Crash between publication of a CSV and publication of the derived index."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import hunt
from verify import ROOT, check, load


def select(root):
    hunt.folder = Path(root)
    hunt.index = hunt.folder / "top3.json"


class History(unittest.TestCase):
    def test_interruption(self):
        old = hunt.folder, hunt.index
        self.addCleanup(setattr, hunt, "folder", old[0])
        self.addCleanup(setattr, hunt, "index", old[1])
        self.addCleanup(hunt.pool.clear)
        with tempfile.TemporaryDirectory() as tmp:
            select(tmp)
            for name in ("b047.csv", "b038.csv", "b038_73.csv"):
                (hunt.folder/name).write_bytes((old[0]/name).read_bytes())
            cmd = [sys.executable, __file__, tmp, str(old[0]/"b035_88aecd39652b9b81.csv")]
            self.assertEqual(subprocess.run(cmd).returncode, 17)
            self.assertEqual(json.loads(hunt.index.read_text())[-1]["B"], 47)
            hunt.recover()
            self.assertEqual([hunt.pool[p] for p in hunt.leaders()], [35,38,38])
            board = load(hunt.leaders()[0])
            hunt.save(board, 35, 1, hunt.leaders()[0])
            self.assertEqual(len(hunt.pool),4)
            board[0] = board[1]
            with self.assertRaises(ValueError):
                hunt.save(board, 0, 1, hunt.leaders()[0])


if __name__ == "__main__":
    if len(sys.argv)==3:
        select(sys.argv[1])
        hunt.recover()
        hunt.snapshot = lambda: os._exit(17)
        path = Path(sys.argv[2])
        hunt.save(load(path), check(load(path)), 1, path)
    else:
        unittest.main()
