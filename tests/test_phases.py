import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from simreal_audit.audit import AuditError, Trace
from simreal_audit.phases import audit_phases

ROOT = Path(__file__).resolve().parents[1]

class PhaseTests(unittest.TestCase):
    def traces(self):
        t = tuple(i / 2 for i in range(9))
        ref = Trace(t, {"x": (0.0,) * len(t)})
        obs_t = (-.25,) + tuple(i / 2 + .25 for i in range(9))
        obs = Trace(obs_t, {"x": tuple(0.0 if v < 2 else 1.0 for v in obs_t)})
        return ref, obs

    def run_phase(self, phases):
        ref, obs = self.traces()
        return audit_phases(ref, obs, phases, tolerances={"x": [.1, 0]},
                            max_gap_s=1, min_coverage=1, min_pairs=2)

    def test_locates_later_failure_and_preserves_boundary_interpolation(self):
        out = self.run_phase([
            {"name": "early", "start_s": 0, "end_s": 1.5},
            {"name": "late", "start_s": 1.5, "end_s": 3},
        ])
        early, late = out["phases"]
        self.assertEqual(early["status"], "pass")
        self.assertEqual(late["status"], "fail")
        self.assertEqual(late["reference_rows"], 3)
        self.assertEqual(late["report"]["channels"]["x"]["matched_pairs"], 3)
        self.assertEqual(out["phase_summary"]["unassigned_reference_rows"], 3)
        self.assertEqual(out["status"], "fail")

    def test_overall_failure_outside_selected_phase_is_preserved(self):
        out = self.run_phase([{"name": "early", "start_s": 0, "end_s": 1.5}])
        self.assertEqual(out["phase_summary"]["status"], "pass")
        self.assertEqual(out["status"], "fail")

    def test_empty_phase_fails_without_losing_report(self):
        ref, _ = self.traces()
        out = audit_phases(ref, ref, [{"name": "absent", "start_s": 10, "end_s": 11}],
                           tolerances={"x": [.1, 0]}, max_gap_s=1)
        self.assertEqual(out["phases"][0]["status"], "insufficient_data")
        self.assertEqual(out["status"], "fail")

    def test_local_coverage_failure_is_not_hidden(self):
        t = tuple(float(i) for i in range(12))
        ref = Trace(t, {"x": (0.,) * 12})
        obs = Trace(t[:10], {"x": (0.,) * 10})
        out = audit_phases(ref, obs, [
            {"name": "available", "start_s": 0, "end_s": 10},
            {"name": "missing", "start_s": 10, "end_s": 12},
        ], tolerances={"x": [0, 0]}, max_gap_s=1, min_coverage=.8)
        self.assertEqual(out["channels"]["x"]["status"], "pass")
        self.assertEqual(out["phases"][1]["status"], "fail")
        self.assertEqual(out["status"], "fail")

    def test_invalid_phase_definitions(self):
        a = {"name": "a", "start_s": 0, "end_s": 2}
        for phases in ([], {}, [dict(a, end_s=0)], [dict(a, start_s=True)],
                       [dict(a, end_s=float("inf"))],
                       [a, {"name": "b", "start_s": 1, "end_s": 3}],
                       [a, {"name": "a", "start_s": 2, "end_s": 3}]):
            with self.subTest(phases=phases), self.assertRaises(AuditError):
                self.run_phase(phases)

    def test_cli_and_protection_of_phase_input(self):
        cmd = [sys.executable, "-m", "simreal_audit", "examples/reference.csv",
               "examples/nominal.csv", "--config", "examples/config.json",
               "--phases", "examples/phases.json"]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout[:300])
        self.assertIn("phases", json.loads(p.stdout))
        p = subprocess.run(cmd + ["--output", "examples/phases.json"],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
