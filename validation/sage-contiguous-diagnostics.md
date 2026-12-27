# Contiguous failure diagnostics on existing public SAGE physical robot recordings

Executed 2026-12-27 UTC with the same pinned SAGE inputs and reference-model reconstruction as the [held-out replay](sage-so101-heldout-replay.md). This is a re-analysis of those recorded observations, not new independent measurements, new robot motion, a controller, or a claim of improved physical simulation.

Set `"diagnostics": true` in the original validation config (keep all 0.1 rad tolerances, max gap, coverage and fit choices unchanged), then rerun both reference variants against both observed recordings using the actual CLI and the previous report's commands. Strip the optional diagnostics keys and compare JSON to the original four reports: exact equality was verified, including failure count, RMSE, and statuses.

| Recorded trajectory / fitted simulation | Axis | Violating samples | Contiguous runs | Longest run (samples) | Longest observed span (s) |
|---|---|---:|---:|---:|---:|
| Circular | joint_4_rad | 697 | 13 | 96 | 1.90564 |
| Circular | joint_5_rad | 1022 | 18 | 96 | 1.90582 |
| Pick-place | joint_6_rad | 468 | 6 | 78 | 1.54474 |

Total 2,187 violating sample-axis pairs in 37 per-axis runs. Both original fitted-reference runs still exit 1. Both commanded/observed tracking baseline runs still exit 0 with zero violation runs. Missing sample counts reconcile exactly (all four original runs have no missing pairs). Diagnostics include first/last reference times, count, peak error and peak time; e.g. pick-place joint 6 first violation run from 10.190665 to 11.735331 s, 78 samples, peak 0.272945 rad at 10.912894 s. This makes failure locations actionable for inspection without claiming continuously adjacent physical failure, changing thresholds or suppressing mismatches.

76 local tests passed, including eight added regression/CLI tests (default report unchanged, exact tolerance boundary, missing-run splitting, contiguous run count and peak, invalid config and actual CLI failure).
