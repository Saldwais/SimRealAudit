"""Time-domain audit of paired civil robotics experiment logs.

No hardware control, fitting, tuning or safety certification.
"""
from __future__ import annotations
from bisect import bisect_left
import csv
from dataclasses import dataclass
import math
from pathlib import Path
from statistics import fmean

class AuditError(ValueError):
    """Raised for invalid data or experiment settings."""

@dataclass(frozen=True)
class Trace:
    time: tuple[float, ...]
    values: dict[str, tuple[float, ...]]

    def __post_init__(self):
        if len(self.time) < 2 or not all(math.isfinite(t) for t in self.time):
            raise AuditError("At least two finite timestamps are required")
        if any(b <= a or not math.isfinite(b-a) for a,b in zip(self.time, self.time[1:])):
            raise AuditError("Timestamps must be strictly increasing with finite differences")
        if not self.values or "time_s" in self.values:
            raise AuditError("At least one named numeric channel is required")
        for name, channel in self.values.items():
            if not isinstance(name, str) or not name or len(channel) != len(self.time):
                raise AuditError(f"Invalid channel: {name!r}")
            if not all(math.isfinite(x) for x in channel):
                raise AuditError(f"Non-finite value in channel {name!r}")

def read_csv(path: str | Path) -> Trace:
    """Read time_s and one or more numeric scalar channels, without imputation."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file, strict=True)
            header = next(reader, [])
            if not header or header[0] != "time_s" or any(not n or n != n.strip() for n in header):
                raise AuditError("First column must be time_s; headers must be nonempty and trimmed")
            if len(set(header)) != len(header) or len(header) < 2:
                raise AuditError("Unique headers and at least one channel required")
            cols = [[] for _ in header]
            for line, row in enumerate(reader, 2):
                if len(row) != len(header):
                    raise AuditError(f"Wrong column count at row {line}")
                try:
                    nums = [float(v) for v in row]
                except ValueError as exc:
                    raise AuditError(f"Non-numeric cell at row {line}") from exc
                if not all(math.isfinite(v) for v in nums):
                    raise AuditError(f"Non-finite cell at row {line}")
                for col, value in zip(cols, nums):
                    col.append(value)
    except (OSError, UnicodeError, csv.Error) as exc:
        raise AuditError(f"Cannot read CSV: {exc}") from exc
    return Trace(tuple(cols[0]), dict(zip(header[1:], map(tuple, cols[1:]))))

def _finite(x, label, *, low=0.0, high=None):
    try:
        valid = not isinstance(x, bool) and isinstance(x,(int,float)) and math.isfinite(x) and x >= low and (high is None or x <= high)
    except OverflowError:
        valid = False
    if not valid:
        raise AuditError(f"{label} must be finite and within the allowed range")
    return float(x)

def _exceeds(value, limit):
    """Strict positive-limit comparison with a narrow floating-point guard.

    No absolute epsilon: a zero tolerance still requires exact equality,
    and small-scale measurements retain the same relative guard as others.
    """
    return value > limit and not (
        limit > 0.0 and math.isclose(value,limit,rel_tol=1e-12,abs_tol=0.0)
    )

def _interpolate(trace, channel, t, max_gap):
    if not math.isfinite(t):
        return None
    idx = bisect_left(trace.time, t)
    vals = trace.values[channel]
    if idx < len(vals) and trace.time[idx] == t:
        return vals[idx]
    if idx == 0 or idx == len(vals):
        return None
    a, b = trace.time[idx-1], trace.time[idx]
    if _exceeds(b-a,max_gap):
        return None
    w = (t-a)/(b-a)
    result = (1-w)*vals[idx-1] + w*vals[idx]
    if not math.isfinite(result):
        raise AuditError("Non-finite interpolated value")
    return result

def _rms(xs):
    scale = max(map(abs, xs), default=0)
    return 0.0 if scale == 0 else scale * math.sqrt(fmean((x/scale)**2 for x in xs))

def _difference(a,b):
    d = a-b
    if not math.isfinite(d):
        raise AuditError("Numeric overflow while calculating residual")
    return d

def _scaled_mean(values):
    scale = max(map(abs,values),default=0)
    return 0.0 if scale == 0 else scale*fmean(v/scale for v in values)

def _slope(times, errors):
    x0 = times[0]
    span = times[-1]-x0
    if not math.isfinite(span) or span <= 0:
        raise AuditError("Invalid timestamp span")
    normalized = [(t-x0)/span for t in times]
    center = fmean(normalized)
    ys = max(map(abs, errors))
    if ys == 0:
        return 0.0
    x = [t-center for t in normalized]
    y = [e/ys for e in errors]
    den = math.fsum(v*v for v in x)
    result = (math.fsum(a*b for a,b in zip(x,y))/den) * (ys/span)
    if not math.isfinite(result):
        raise AuditError("Non-finite drift estimate")
    return result

def _lag(ref, obs, channel, offsets, max_gap, min_pairs):
    """Diagnostic grid search: all candidates scored on identical ref rows."""
    if len(offsets) < 2:
        return {"status":"disabled","lag_s":None,"common_pairs":0}
    observed = []
    reference = []
    for t, value in zip(ref.time, ref.values[channel]):
        candidates = [_interpolate(obs,channel,t+dt,max_gap) for dt in offsets]
        if all(v is not None for v in candidates):
            observed.append(candidates)
            reference.append(value)
    if len(reference) < min_pairs:
        return {"status":"insufficient_common_support","lag_s":None,"common_pairs":len(reference)}
    if max(reference)==min(reference):
        return {"status":"constant_reference","lag_s":None,"common_pairs":len(reference)}
    errors = [_rms([_difference(row[i],v) for row,v in zip(observed, reference)]) for i in range(len(offsets))]
    best = min(errors)
    unique = [i for i,v in enumerate(errors) if math.isclose(v,best,rel_tol=1e-8,abs_tol=1e-12)]
    result = {"status":"estimated" if len(unique)==1 else "ambiguous","lag_s":offsets[unique[0]] if len(unique)==1 else None,"common_pairs":len(reference),"best_rmse":best,"lag_zero_rmse":errors[offsets.index(0.0)]}
    if len(unique)==1 and unique[0] in (0,len(offsets)-1):
        result["status"]="boundary"
    return result

def _segments(classifications):
    """Summarize adjacent failing/missing samples without changing the gate.

    Missing samples split violation events; successful samples split both.
    Durations span first-to-last sample in a run, not unobserved time.
    """
    runs = {"violation": [], "missing": []}
    current = None
    for kind,t,err in classifications:
        if kind == "pass":
            current = None
            continue
        if current is None or current[0] != kind:
            entry={"start_s":t,"end_s":t,"sample_count":1,"span_s":0.0}
            if kind=="violation":
                entry["max_abs_error"]=err
                entry["peak_time_s"]=t
            runs[kind].append(entry)
            current=(kind,entry)
        else:
            entry=current[1]
            entry["end_s"]=t; entry["sample_count"]+=1
            span=t-entry["start_s"]
            if not math.isfinite(span):
                raise AuditError("Non-finite diagnostic span")
            entry["span_s"]=span
            if kind=="violation" and err>entry["max_abs_error"]:
                entry["max_abs_error"]=err; entry["peak_time_s"]=t
    summary={}
    for kind,segments in runs.items():
        summary[kind+"_runs"]=segments
        summary[kind+"_run_count"]=len(segments)
        summary[kind+"_sample_count"]=sum(x["sample_count"] for x in segments)
        summary["longest_"+kind+"_run_samples"]=max((x["sample_count"] for x in segments),default=0)
        summary["longest_"+kind+"_run_span_s"]=max((x["span_s"] for x in segments),default=0.0)
    return summary

def audit(ref: Trace, obs: Trace, *, tolerances: dict[str, tuple[float,float]], max_gap_s: float,
          min_coverage: float=0.9, min_pairs: int=3, max_lag_s: float=0, lag_step_s: float=0.01, diagnostics: bool=False) -> dict:
    """Unshifted mismatch gate, plus bounded lag diagnostic that cannot alter gate.

    Inputs must use common clock, units, coordinate frame and scalar quantities.
    Tolerances are (absolute, relative); each ref sample needs abs(error) <=
    absolute + relative * abs(reference). No extrapolation or interpolation
    across gaps larger than max_gap_s. Every selected channel must meet coverage
    and sample requirements and all compared rows must pass. Missing rows are
    reflected in coverage.
    """
    if type(diagnostics) is not bool:
        raise AuditError("diagnostics must be boolean")
    _finite(max_gap_s,"max_gap_s")
    if max_gap_s == 0:
        raise AuditError("max_gap_s must be positive")
    _finite(min_coverage,"min_coverage",high=1)
    if min_coverage <= 0:
        raise AuditError("min_coverage must be positive")
    if isinstance(min_pairs,bool) or not isinstance(min_pairs,int) or min_pairs<2:
        raise AuditError("min_pairs must be an integer of at least 2")
    _finite(max_lag_s,"max_lag_s")
    _finite(lag_step_s,"lag_step_s")
    if lag_step_s <= 0:
        raise AuditError("lag_step_s must be positive")
    if not isinstance(tolerances, dict) or not tolerances:
        raise AuditError("At least one channel tolerance is required")
    ratio = max_lag_s/lag_step_s
    if not math.isfinite(ratio) or _exceeds(ratio,100):
        raise AuditError("Lag grid must have at most 201 offsets")
    steps = round(ratio)
    if max_lag_s and (steps == 0 or not math.isclose(ratio,steps,rel_tol=1e-10,abs_tol=1e-10)):
        raise AuditError("max_lag_s must be an integer multiple of lag_step_s")
    offsets = [i*lag_step_s for i in range(-steps,steps+1)]
    if len(offsets)!=len(set(offsets)):
        raise AuditError("Lag step too small for diagnostic precision")
    report = {"schema_version":1,"status":"pass","settings":{"max_gap_s":max_gap_s,"min_coverage":min_coverage,"min_pairs":min_pairs,"max_lag_s":max_lag_s,"lag_step_s":lag_step_s},"reference_rows":len(ref.time),"observed_rows":len(obs.time),"channels":{}}
    for name, tol in tolerances.items():
        if name not in ref.values or name not in obs.values:
            raise AuditError(f"Missing channel: {name!r}")
        if not isinstance(tol,(tuple,list)) or len(tol)!=2:
            raise AuditError("Tolerance must be [absolute, relative]")
        abs_tol,rel_tol = (_finite(v,f"{name} tolerance") for v in tol)
        times, errors = [], []
        violations = 0
        first = None
        classifications = [] if diagnostics else None
        for t,value in zip(ref.time,ref.values[name]):
            actual = _interpolate(obs,name,t,max_gap_s)
            if actual is None:
                if diagnostics: classifications.append(("missing", t, None))
                continue
            times.append(t)
            error = _difference(actual,value)
            errors.append(error)
            limit = abs_tol+rel_tol*abs(value)
            if not math.isfinite(limit):
                raise AuditError("Tolerance overflow")
            failed = _exceeds(abs(error),limit)
            if diagnostics: classifications.append(("violation" if failed else "pass", t, abs(error)))
            if failed:
                violations += 1
                if first is None:
                    first = t
        coverage = len(errors)/len(ref.time)
        status = "pass" if not _exceeds(min_coverage,coverage) and len(errors)>=min_pairs and not violations else "fail"
        if status=="fail":
            report["status"]="fail"
        report["channels"][name] = {"status":status,"matched_pairs":len(errors),"missing_pairs":len(ref.time)-len(errors),"coverage":coverage,"absolute_tolerance":abs_tol,"relative_tolerance":rel_tol,"violations":violations,"first_violation_s":first,"rmse":_rms(errors) if errors else None,"mae":_scaled_mean(list(map(abs,errors))) if errors else None,"bias":_scaled_mean(errors) if errors else None,"max_abs_error":max(map(abs,errors)) if errors else None,"residual_drift_per_s":_slope(times, errors) if len(errors)>=2 else None,"lag":_lag(ref,obs,name,offsets,max_gap_s,min_pairs)}
        if diagnostics:
            # Segments follow adjacent reference sample indices, not a continuous-time failure claim.
            report["channels"][name]["diagnostics"] = _segments(classifications)
    if diagnostics:
        report["settings"]["diagnostics"] = True
    return report
