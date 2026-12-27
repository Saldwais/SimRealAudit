import json
import tempfile
import subprocess
import sys
import unittest
from pathlib import Path
from simreal_audit import Trace,audit,AuditError

def trace(vals,times=None):
    return Trace(tuple(range(len(vals))) if times is None else tuple(times),{"x":tuple(vals)})

def run(r,o,**kwargs):
    opts={"tolerances":{"x":(.1,0)},"max_gap_s":1,"min_coverage":1.,"min_pairs":2}
    opts.update(kwargs)
    return audit(r,o,**opts)

class Diagnostics(unittest.TestCase):
    def test_old_shape_and_metrics_unchanged(self):
        r,o=trace([0]*5),trace([0,1,1,0,2])
        old=run(r,o)
        new=run(r,o,diagnostics=True)
        self.assertTrue(new["settings"].pop("diagnostics"))
        new["channels"]["x"].pop("diagnostics")
        self.assertEqual(old,new)
    def test_adjacent_violation_runs(self):
        d=run(trace([0]*6),trace([1,2,0,3,2,1]),diagnostics=True)["channels"]["x"]["diagnostics"]
        self.assertEqual(d["violation_run_count"],2)
        self.assertEqual(d["violation_sample_count"],5)
        self.assertEqual(d["longest_violation_run_samples"],3)
        self.assertEqual(d["longest_violation_run_span_s"],2)
        self.assertEqual(d["violation_runs"][0]["peak_time_s"],1)
        self.assertEqual(d["violation_runs"][0]["max_abs_error"],2)
    def test_missing_splits_violation(self):
        d=run(trace([0]*5),trace([1,2,3],[0,2,4]),diagnostics=True)["channels"]["x"]["diagnostics"]
        self.assertEqual(d["violation_run_count"],3)
        self.assertEqual(d["missing_run_count"],2)
        self.assertEqual(d["missing_sample_count"],2)
    def test_contiguous_missing(self):
        d=run(trace([0]*6),trace([1,1],[0,5]),diagnostics=True)["channels"]["x"]["diagnostics"]
        self.assertEqual(d["missing_run_count"],1)
        self.assertEqual(d["longest_missing_run_samples"],4)
        self.assertEqual(d["longest_missing_run_span_s"],3)
    def test_pass_has_no_runs(self):
        d=run(trace([0]*3),trace([0]*3),diagnostics=True)["channels"]["x"]["diagnostics"]
        self.assertEqual(d["violation_runs"],[])
        self.assertEqual(d["missing_runs"],[])
    def test_tolerance_boundary_unchanged(self):
        d=run(trace([0]*3),trace([.1,.1,.1000000001]),diagnostics=True)["channels"]["x"]
        self.assertEqual(d["violations"],1)
        self.assertEqual(d["diagnostics"]["violation_sample_count"],1)
    def test_invalid_diagnostics(self):
        with self.assertRaises(AuditError): run(trace([0]*2),trace([0]*2),diagnostics="true")
    def test_cli(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder); (p/"ref.csv").write_text("time_s,x\n0,0\n1,0\n2,0\n")
            (p/"obs.csv").write_text("time_s,x\n0,1\n1,2\n2,0\n")
            (p/"config.json").write_text(json.dumps({"tolerances":{"x":[.1,0]},"max_gap_s":1,"diagnostics":True}))
            r=subprocess.run([sys.executable,"-m","simreal_audit",str(p/"ref.csv"),str(p/"obs.csv"),"--config",str(p/"config.json")],capture_output=True,text=True)
            self.assertEqual(r.returncode,1,r.stderr)
            self.assertEqual(json.loads(r.stdout)["channels"]["x"]["diagnostics"]["violation_sample_count"],2)
