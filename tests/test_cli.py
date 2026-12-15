"""CLI conveniences: the default command and a missing output folder."""
import os
import subprocess
import sys
import tempfile
import unittest
from tests.needs_data import module_requires_data

module_requires_data()

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*args):
    return subprocess.run([sys.executable, "-m", "billpay"] + list(args), cwd=ROOT,
                          capture_output=True, text=True)


class CliTest(unittest.TestCase):
    def test_default_command_is_review_and_creates_missing_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = os.path.join(tmp, "new", "deeper", "a.csv")
            b = os.path.join(tmp, "b.csv")
            r1 = run("--data", "data", "--out", a)
            r2 = run("review", "--data", "data", "--out", b)
            self.assertEqual(r1.returncode, 0, r1.stderr)
            self.assertEqual(r2.returncode, 0, r2.stderr)
            with open(a) as fa, open(b) as fb:
                self.assertEqual(fa.read(), fb.read())


if __name__ == "__main__":
    unittest.main()
