"""Exercise the hosted policy in a fresh process with an isolated SQLite DB."""
from pathlib import Path
import os
import subprocess
import sys
import unittest


class Portfolio(unittest.TestCase):
    def test_policy(self):
        subprocess.run(
            [sys.executable, "-m", "tests.check_portfolio"],
            env={**os.environ, "TEST_MINILM":"0", "TEST_POSTGRES_URL":""},
            cwd=Path(__file__).resolve().parents[1],
            check=True, timeout=80,
        )
