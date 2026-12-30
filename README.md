# SimRealAudit

[![SimRealAudit project showcase and documented evidence](docs/marketing/project-evidence.jpg)](https://github.com/Saldwais/SimRealAudit/blob/main/validation/aloha-static-battery-action-state.md)

**[Explore the documented evidence](https://github.com/Saldwais/SimRealAudit/blob/main/validation/aloha-static-battery-action-state.md)** · [View original project artwork](docs/marketing/project-cover.jpg)

**Measure the simulation-to-real gap before claiming a successful transfer.**

A dependency-free Python CLI for comparing timestamped scalar simulation and observation logs. The tool reports mismatch, bias, time-dependent residual drift, coverage, and a bounded diagnostic lag estimate. It fails a channel if tolerances or required coverage are missed; lag compensation cannot turn a failed result into a pass.

[![CI](https://github.com/Saldwais/SimRealAudit/actions/workflows/ci.yml/badge.svg)](https://github.com/Saldwais/SimRealAudit/actions/workflows/ci.yml)

## Quick start

Python 3.10+; no third-party runtime dependencies.

```bash
git clone https://github.com/Saldwais/SimRealAudit.git
cd SimRealAudit
python examples/generate.py
python -m simreal_audit examples/reference.csv examples/nominal.csv --config examples/config.json
python -m simreal_audit examples/reference.csv examples/delayed_drift.csv --config examples/config.json --output report.json
python -m unittest discover -s tests -v
```

The nominal **synthetic** fixture is expected to pass; the delayed and drifting fixture must fail (exit code 1). Exit 2 means input/configuration error. Optional: `pip install .` exposes the `simreal-audit` command.

## Input contract

Both CSVs require `time_s` first (seconds, strictly increasing), followed by uniquely named finite numeric scalar channels. Use a common clock origin, units, and coordinate frame, and choose the same channels in both logs. The first file is the reference, not assumed to be ground truth.

Example config:
```json
{
  "tolerances": {"position_m": [0.025, 0.01]},
  "max_gap_s": 0.05,
  "min_coverage": 0.95,
  "min_pairs": 10,
  "max_lag_s": 0.12,
  "lag_step_s": 0.02
}
```
Select per-channel tolerance as absolute units + relative fraction × absolute reference magnitude. Every compared sample must satisfy the tolerance. Positive gap, tolerance, and coverage boundaries include a relative 1e-12 floating-point guard (no absolute slack); zero error tolerance remains exact. Missing rows matter: report coverage is relative to **all** reference timestamps. The number of matched pairs and coverage must both satisfy the configured minima.

## Calculations

- Map observations to the reference time grid using exact matches or piecewise linear interpolation; no extrapolation, no interpolation across observation gaps above the configured threshold.
- Calculate residual = observed − reference, RMSE, MAE, bias, maximum absolute error, count of violating samples, first violation timestamp, and signed least-squares residual slope per second.
- Diagnostic lag uses bounded grid search over observation time offsets, scored by RMSE on identical reference rows supported by ALL candidates. Positive lag means comparing the reference at t with observation at t + lag. Constant reference, insufficient common support, ambiguous minima and boundary estimates are labeled explicitly. Bias and drift can confound lag; it is not a calibrated latency measurement. Lag compensation never feeds the pass/fail gate.
- JSON report includes schema version, settings, row counts, per-channel evidence and overall status.

## What it does not establish

This is a log-comparison tool, not robot control software, calibration software, a safety certificate, or proof of physical-world generalization. It assumes synchronized time/known units and frame, rejects invalid values, and does not align geometric coordinate frames, infer units, unwrap angular signals, measure causation, or make a statistical confidence guarantee. All included fixtures are invented, deterministic data; physical hardware validation is pending. Sampling rate, correlated samples, and sensor uncertainty must be accounted for by experimenters when defining thresholds. The program is intended for bounded laboratory/civil robotics research.

## Related projects

- [RoboDatasetDoctor](https://github.com/Saldwais/RoboDatasetDoctor): validate dataset manifests before training.
- [AgentBoss](https://github.com/Saldwais/AgentBoss): authorization and audit evidence for agent tools.

MIT license. Maintained by Saleh Aldwais.

### Optional contiguous diagnostic runs (v0.2.0)

Set `"diagnostics": true` in the JSON configuration to report per-channel contiguous violation and missing-sample segments with first/last reference timestamps, sample count, observed span, and (for violations) the peak residual magnitude and time. Segments follow **adjacent reference samples**, not an inference about continuous-time failure; missing observations split violation runs. A single-sample span is zero. Counts reconcile to existing violation/missing totals. Default output remains unchanged and diagnostics cannot alter the pass/fail gate, tolerance, lag scan, interpolation, or physical model.

## Audit experiment phases

```sh
python -m simreal_audit examples/reference.csv examples/nominal.csv --config examples/config.json --phases examples/phases.json
```

Define ordered, nonoverlapping phases in a JSON array with `name`, `start_s`, and `end_s`. Each phase includes its start and excludes its end. The original observed log is used, so interpolation and lag checks can use samples across phase boundaries. Each phase must meet the same coverage, sample-count, and tolerance settings. A phase with fewer than two reference rows is reported as `insufficient_data`. Exit status is nonzero if either the full audit or any phase fails, including when unassigned samples fail the full audit.

## Latest verification

On December 30, 2026, `python3 -m unittest discover -s tests -v`: **82/82 tests passed**. See [verification results](validation/2026-12-30-development.md). Automated checks used synthetic logs. No physical robot experiment was run.
