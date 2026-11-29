"""Run the browser-independent journal regression checks when Node is available."""
from pathlib import Path
import shutil
import subprocess
import unittest


class PlanJournalTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Optional Node.js is needed for plan journal developer tests')
    def test_plan_tracker_regressions(self):
        result = subprocess.run(['node', 'test_plan_tracker.cjs'],
                                cwd=Path(__file__).resolve().parent,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
