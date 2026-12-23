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



class TestPhase38ColdProbe(unittest.TestCase):
    def test_cold_task_fixture_executes_proof_counterexample_and_repair(self):
        # Local fixture exercises the toolchain, not a separate cold agent session.
        capsule = """!AXIOM v0.1 @core
@node #cold_fixture_cost
  IN: [quantity: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Steps<=32]
  SPEC:
    PRE: quantity >= 0 AND quantity <= 100
    POST: OUT == quantity * 4 + 2 AND OUT >= 2 AND OUT <= 402
  BODY:
    %product = MUL [quantity, 4]
    %result = ADD [%product, 2]
    RET %result
"""
        post = "    POST: OUT == quantity * 4 + 2 AND OUT >= 2 AND OUT <= 402"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cost.ax"
            path.write_text(capsule)
            self.assertEqual(driver.verify(path)["status"], "PROVED")
            self.assertEqual(driver.run(path, [7])["value"], 30)
            path.write_text(capsule.replace(post, "    POST: OUT <= 10"))
            rejected = driver.call("check", str(path))
            self.assertEqual(rejected.returncode, 1, rejected.stdout + rejected.stderr)
            self.assertIn("VIOLATED: POST", rejected.stdout)
            self.assertIn("WITNESS:", rejected.stdout)
            path.write_text(capsule)
            self.assertEqual(driver.verify(path)["status"], "PROVED")
            self.assertEqual(driver.run(path, [7])["value"], 30)

    def test_fixture_and_negative_receipts(self):
        script = ROOT / "scripts/f38_cold_probe.py"
        fixture = json.loads((ROOT / "tests/fixtures/f38_cold_probe_fixture.json").read_text())
        def check(receipt):
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "receipt.json"
                path.write_text(json.dumps(receipt))
                return subprocess.run([sys.executable, str(script), "validate", "--receipt", str(path)],
                                      text=True, capture_output=True, timeout=30)
        self.assertEqual(check(fixture).returncode, 0)
        for change in ("missing", "mismatch", "repair", "pre"):
            bad = dict(fixture)
            if change == "missing":
                del bad["witness"]
            elif change == "mismatch":
                bad["http_404_count"] = 1
            elif change == "repair":
                bad["repair_check_rc"] = 1
            else:
                bad["repaired_pre_sha256"] = "b" * 64
            self.assertNotEqual(check(bad).returncode, 0, change)


if __name__ == "__main__":
    unittest.main()
