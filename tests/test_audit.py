import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from simreal_audit import Trace, AuditError, audit, read_csv
from simreal_audit.audit import _interpolate

def trace(values, times=None, name="x"):
    return Trace(tuple(range(len(values))) if times is None else tuple(times),{name:tuple(values)})

def compare(ref,obs,**kwargs):
    settings=dict(tolerances={"x":(0.1,0)},max_gap_s=2,min_pairs=2)
    settings.update(kwargs)
    return audit(ref,obs,**settings)

class ValidationTests(unittest.TestCase):
    def test_duplicate_timestamps(self):
        with self.assertRaises(AuditError): trace([1,2],[0,0])
    def test_decreasing_timestamps(self):
        with self.assertRaises(AuditError): trace([1,2],[1,0])
    def test_nonfinite_time(self):
        with self.assertRaises(AuditError): trace([1,2],[0,math.nan])
    def test_infinite_values(self):
        with self.assertRaises(AuditError): trace([1,math.inf])
    def test_short_trace(self):
        with self.assertRaises(AuditError): trace([1])
    def test_inconsistent_lengths(self):
        with self.assertRaises(AuditError): trace([1,2],[0,1,2])
    def test_no_named_channels(self):
        with self.assertRaises(AuditError): Trace((0,1),{})
    def test_wrong_channel(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2],name="z"))
    def test_negative_tolerance(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),tolerances={"x":(-1,0)})
    def test_invalid_tolerance_pair(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),tolerances={"x":[0]})
    def test_empty_tolerance(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),tolerances={})
    def test_nonfinite_tolerance(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),tolerances={"x":[0,math.nan]})
    def test_bool_tolerance(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),tolerances={"x":[True,0]})
    def test_huge_config_number(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),tolerances={"x":[10**500,0]})
    def test_zero_max_gap(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),max_gap_s=0)
    def test_out_of_range_coverage(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),min_coverage=1.1)
    def test_zero_coverage(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),min_coverage=0)
    def test_invalid_min_pairs(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),min_pairs=2.5)
    def test_lag_grid_bound(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),max_lag_s=0.2,lag_step_s=0.001)
    def test_lag_grid_rounded_at_maximum(self):
        # IEEE division may turn an exact nominal 100-grid quotient into >100.
        r=compare(trace([0,1]),trace([0,1]),max_lag_s=29*.1,lag_step_s=.029)
        self.assertEqual(r["channels"]["x"]["lag"]["status"],"insufficient_common_support")
    def test_lag_must_be_integral(self):
        with self.assertRaises(AuditError): compare(trace([1,2]),trace([1,2]),max_lag_s=0.11,lag_step_s=0.1)
    def test_residual_overflow(self):
        with self.assertRaises(AuditError): compare(trace([-1e308,-1e308]),trace([1e308,1e308]))

class CsvTests(unittest.TestCase):
    def load(self,value):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"data.csv"
            p.write_text(value,encoding="utf-8")
            return read_csv(p)
    def test_multiple_channels(self):
        self.assertEqual(self.load("time_s,x,y\n0,1,3\n1,2,4\n").values,{"x":(1.,2.),"y":(3.,4.)})
    def test_bom(self):
        self.assertEqual(self.load("\ufefftime_s,x\n0,1\n1,2\n").time,(0.,1.))
    def test_wrong_header(self):
        with self.assertRaises(AuditError): self.load("time,x\n0,1\n1,2\n")
    def test_duplicate_header(self):
        with self.assertRaises(AuditError): self.load("time_s,x,x\n0,1,2\n1,2,3\n")
    def test_whitespace_header(self):
        with self.assertRaises(AuditError): self.load("time_s, x\n0,1\n1,2\n")
    def test_missing_row_field(self):
        with self.assertRaises(AuditError): self.load("time_s,x\n0,1\n1\n")
    def test_extra_field(self):
        with self.assertRaises(AuditError): self.load("time_s,x\n0,1\n1,2,3\n")
    def test_nonnumeric(self):
        with self.assertRaises(AuditError): self.load("time_s,x\n0,1\n1,no\n")
    def test_nonfinite(self):
        with self.assertRaises(AuditError): self.load("time_s,x\n0,1\n1,nan\n")
    def test_missing_file(self):
        with self.assertRaises(AuditError): read_csv("/missing-simreal-audit-fixture")

class MetricsTests(unittest.TestCase):
    def test_exact_pass(self):
        r=compare(trace([1,2,3]),trace([1,2,3]))
        self.assertEqual(r["status"],"pass")
        self.assertEqual(r["channels"]["x"]["rmse"],0)
    def test_interpolation(self):
        r=compare(trace([0,1,2]),trace([0,2],[0,2]))
        self.assertEqual(r["status"],"pass")
        self.assertEqual(r["channels"]["x"]["matched_pairs"],3)
    def test_no_extrapolation(self):
        self.assertIsNone(_interpolate(trace([0,1]),"x",-1,2))
        self.assertIsNone(_interpolate(trace([0,1]),"x",2,2))
    def test_no_gap_bridging(self):
        r=compare(trace([0,1,2]),trace([0,2],[0,2]),max_gap_s=1)
        self.assertEqual(r["status"],"fail")
        self.assertEqual(r["channels"]["x"]["missing_pairs"],1)
    def test_decimal_gap_boundary(self):
        ref=trace([15,25,35,45],[.15,.25,.35,.45])
        obs=trace([10,20,30,40,50],[.1,.2,.3,.4,.5])
        r=compare(ref,obs,max_gap_s=.1)
        self.assertEqual(r["status"],"pass")
        self.assertEqual(r["channels"]["x"]["matched_pairs"],4)
    def test_gap_meaningfully_above_limit(self):
        self.assertIsNone(_interpolate(trace([0,1],[0,.1000000001]),"x",.05,.1))
    def test_exact_in_large_gap(self):
        self.assertEqual(_interpolate(trace([0,10],[0,10]),"x",10,0.1),10)
    def test_no_overlap(self):
        r=compare(trace([0,1]),trace([0,1],[3,4]))["channels"]["x"]
        self.assertEqual(r["coverage"],0)
        self.assertIsNone(r["rmse"])
    def test_mae_bias_rmse(self):
        c=compare(trace([0,0]),trace([3,4]))["channels"]["x"]
        self.assertAlmostEqual(c["mae"],3.5)
        self.assertAlmostEqual(c["bias"],3.5)
        self.assertAlmostEqual(c["rmse"],math.sqrt(12.5))
        self.assertEqual(c["max_abs_error"],4)
    def test_bias_negative(self):
        c=compare(trace([0,0]),trace([-3,-4]))["channels"]["x"]
        self.assertEqual(c["bias"],-3.5)
    def test_drift_irregular(self):
        c=compare(trace([0,0,0],[10,12,15]),trace([1,5,11],[10,12,15]))["channels"]["x"]
        self.assertAlmostEqual(c["residual_drift_per_s"],2)
    def test_relative_threshold_sign(self):
        r=compare(trace([-10,10]),trace([-9,11]),tolerances={"x":[0,.1]})
        self.assertEqual(r["status"],"pass")
    def test_absolute_tolerance_decimal_boundary(self):
        r=compare(trace([1,1]),trace([1.1,.9]),tolerances={"x":(.1,0)})
        self.assertEqual(r["status"],"pass")
        self.assertEqual(r["channels"]["x"]["violations"],0)
    def test_relative_tolerance_decimal_boundary(self):
        r=compare(trace([1,1]),trace([1.1,.9]),tolerances={"x":(0,.1)})
        self.assertEqual(r["status"],"pass")
    def test_meaningful_tolerance_excess(self):
        r=compare(trace([1,1]),trace([1.1000000001,.9]),tolerances={"x":(.1,0)})
        self.assertEqual(r["channels"]["x"]["violations"],1)
    def test_zero_tolerance_stays_exact(self):
        r=compare(trace([1,1]),trace([math.nextafter(1,2),1]),tolerances={"x":(0,0)})
        self.assertEqual(r["channels"]["x"]["violations"],1)
    def test_tiny_tolerance_no_absolute_slack(self):
        r=compare(trace([0,0]),trace([2e-20,0]),tolerances={"x":(1e-20,0)})
        self.assertEqual(r["channels"]["x"]["violations"],1)
    def test_threshold_violation(self):
        r=compare(trace([0,0]),trace([0,0.101]))
        self.assertEqual(r["status"],"fail")
        self.assertEqual(r["channels"]["x"]["first_violation_s"],1)
    def test_too_few_pairs(self):
        self.assertEqual(compare(trace([0,1]),trace([0,1]),min_pairs=3)["status"],"fail")
    def test_multi_channel_gate(self):
        a=Trace((0,1),{"x":(0,1),"y":(0,1)})
        b=Trace((0,1),{"x":(0,1),"y":(0,5)})
        r=compare(a,b,tolerances={"x":(0,0),"y":(0,0)})
        self.assertEqual(r["channels"]["x"]["status"],"pass")
        self.assertEqual(r["status"],"fail")
    def test_scaled_rmse_finite_for_large_values(self):
        c=compare(trace([0,0]),trace([1e300,1e300]))["channels"]["x"]
        self.assertEqual(c["rmse"],1e300)
    def test_tolerance_overflow(self):
        with self.assertRaises(AuditError): compare(trace([5,5]),trace([5,5]),tolerances={"x":[0,1e308]})
    def test_lag_disabled(self):
        c=compare(trace([0,1]),trace([0,1]))["channels"]["x"]
        self.assertEqual(c["lag"]["status"],"disabled")

class LagTests(unittest.TestCase):
    def test_positive_lag(self):
        t=list(range(10))
        ref=trace([math.sin(v) for v in t],t)
        obs=trace([math.sin(v-1) for v in t],t)
        r=compare(ref,obs,max_lag_s=2,lag_step_s=1)
        self.assertEqual(r["channels"]["x"]["lag"]["lag_s"],1)
        self.assertEqual(r["status"],"fail")
        self.assertEqual(r["channels"]["x"]["lag"]["common_pairs"],6)
    def test_negative_lag(self):
        t=list(range(10))
        ref=trace([math.sin(v) for v in t],t)
        obs=trace([math.sin(v+1) for v in t],t)
        r=compare(ref,obs,max_lag_s=2,lag_step_s=1)
        self.assertEqual(r["channels"]["x"]["lag"]["lag_s"],-1)
    def test_constant_reference(self):
        r=compare(trace([0]*8),trace([0]*8),max_lag_s=1,lag_step_s=1)
        self.assertEqual(r["channels"]["x"]["lag"]["status"],"constant_reference")
    def test_boundary(self):
        t=list(range(10))
        r=compare(trace(t),trace([v-1 for v in t]),max_lag_s=1,lag_step_s=1)
        self.assertEqual(r["channels"]["x"]["lag"]["status"],"boundary")
    def test_insufficient_common_support(self):
        r=compare(trace([0,1,2]),trace([0,1,2]),max_lag_s=1,lag_step_s=1)
        self.assertEqual(r["channels"]["x"]["lag"]["status"],"insufficient_common_support")
    def test_ambiguous(self):
        t=list(range(12))
        r=compare(trace([v%2 for v in t]),trace([v%2 for v in t]),max_lag_s=2,lag_step_s=1)
        self.assertEqual(r["channels"]["x"]["lag"]["status"],"ambiguous")

class CliTests(unittest.TestCase):
    def run_cli(self,*args):
        return subprocess.run([sys.executable,"-m","simreal_audit",*map(str,args)],capture_output=True,text=True)
    def fixture(self,d):
        paths=[Path(d)/n for n in ("a.csv","b.csv","config.json")]
        for p in paths[:2]: p.write_text("time_s,x\n0,0\n1,1\n")
        paths[2].write_text('{"tolerances":{"x":[0,0]},"max_gap_s":2,"min_pairs":2}')
        return paths
    def test_cli_pass(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c=self.fixture(d)
            r=self.run_cli(a,b,"--config",c)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(json.loads(r.stdout)["status"],"pass")
    def test_cli_fail(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c=self.fixture(d)
            b.write_text("time_s,x\n0,0\n1,9\n")
            r=self.run_cli(a,b,"--config",c)
            self.assertEqual(r.returncode,1,r.stderr)
    def test_cli_report(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c=self.fixture(d)
            output=Path(d)/"report.json"
            r=self.run_cli(a,b,"--config",c,"--output",output)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(json.loads(output.read_text())["status"],"pass")
    def test_cli_duplicate_config(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c=self.fixture(d)
            c.write_text('{"max_gap_s":1,"max_gap_s":2}')
            r=self.run_cli(a,b,"--config",c)
            self.assertEqual(r.returncode,2)
            self.assertIn("Duplicate",r.stderr)
    def test_cli_input_overwrite_refused(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c=self.fixture(d)
            r=self.run_cli(a,b,"--config",c,"--output",a)
            self.assertEqual(r.returncode,2)
            self.assertEqual(a.read_text(),"time_s,x\n0,0\n1,1\n")
    def test_cli_bad_config(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c=self.fixture(d)
            c.write_text('[]')
            r=self.run_cli(a,b,"--config",c)
            self.assertEqual(r.returncode,2)
    def test_cli_unknown_config(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c=self.fixture(d)
            c.write_text('{"typo":5}')
            r=self.run_cli(a,b,"--config",c)
            self.assertEqual(r.returncode,2)
