import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("phase38_driver", ROOT / "examples/fubu_phase38/run_demo.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)


class TestPhase38Adoption(unittest.TestCase):
    def test_fixture_rejected_before_any_subprocess(self):
        data = json.loads((ROOT / "examples/fubu_phase38/cases.json").read_text())
        data["reconcile"][0]["lines"].append([True, 0])
        data["reconcile"][0]["expected"].append(0)
        with tempfile.TemporaryDirectory() as temp:
            fixture = Path(temp) / "invalid.json"
            fixture.write_text(json.dumps(data))
            with patch.object(sys, "argv", ["run_demo.py", "--fixture", str(fixture)]), patch.object(driver.subprocess, "run") as run:
                self.assertEqual(driver.main(), 1)
                run.assert_not_called()

    def test_ambiguous_outcome_rejected(self):
        output = "OUTCOME: OK(value=1, raw=1, err=NONE)\nOUTCOME: OK(value=2, raw=2, err=NONE)\n"
        with patch.object(driver, "call", return_value=subprocess.CompletedProcess([], 0, output, "")):
            with self.assertRaises(ValueError):
                driver.run(ROOT / "examples/fubu_phase38/reserve_budget.ax", [1, 0, 0, 1])

    def test_pure_capsules_and_fixture(self):
        result = subprocess.run([sys.executable, "-B", str(ROOT / "examples/fubu_phase38/run_demo.py"),
                                 "--fixture", str(ROOT / "examples/fubu_phase38/cases.json")],
                                cwd=ROOT, text=True, capture_output=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual([item["value"] for item in data["reserve"]], [45, 70, -1, -1, 1000000])
        self.assertEqual([item["total"] for item in data["reconcile"]], [2, 0])


if __name__ == "__main__":
    unittest.main()
