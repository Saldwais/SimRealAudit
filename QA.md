# Verification record — v0.1.0
The following is a local reproducible validation using invented CSV fixtures, not a live hardware experiment.

| Dimension | Regression coverage |
| --- | --- |
| Time integrity | Duplicate, decreasing and non-finite times, short traces |
| Schema consistency | Named channels, channel lengths, missing channels, header uniqueness |
| Data quality | Missing and extra cells, nonnumeric and non-finite data, UTF-8 BOM |
| Parameter checks | Required tolerances, finite values, range, boolean rejection, large integer rejection |
| Alignment | Exact matches and uneven sampling via linear interpolation |
| Missing data | No extrapolation, no excessive gap bridging, minimum coverage and pair count |
| Metrics | RMSE, MAE, bias, maximum residual, signed drift on irregular timestamps |
| Numeric robustness | Overflow rejection, finite scaled residual metrics, rounding at positive gap/tolerance/grid bounds, exact zero threshold |
| Gate integrity | Relative tolerances for signed reference, violation detection, all-channel pass rule |
| Lag diagnostics | Positive and negative lag, constant signal, ambiguous minima, boundary, common support |
| CLI behavior | Pass/fail/error exit codes, JSON output, invalid/duplicate keys, input overwrite prevention |

Run `python -m unittest discover -s tests -v` (68 distinct local tests), then execute the two example commands in README.

## Example result, Python 3.12 (synthetic)
- Nominal: 201 reference and observed rows, 100% coverage, RMSE 0.004 m, zero violations, pass.
- Delayed/drift fixture: 201 reference and observed rows, 100% coverage, RMSE approximately 0.15238 m, 145 violations, diagnostic lag +0.08 s, fail.
- The all-candidate lag common support contains 189 reference rows. Lag is diagnostic and never used to compensate the gate.

No real robot, real sensor data, provider API, or external hardware was tested. No safety, performance, or field-transfer claim follows from these fixtures.
