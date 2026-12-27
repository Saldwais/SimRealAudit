# Independent ALOHA Static Battery recorded action/state comparison

Off-device analysis on public LeRobot [ALOHA Static Battery recordings](https://huggingface.co/datasets/lerobot/aloha_static_battery/tree/06dc3da83c4fd3d1889b00f1dfd3780da8421f64) (Apache-2.0), 49 episodes, 600 rows each at 50 Hz. This is a same-timestamp comparison between the recorded action vector and recorded observation.state vector, both named motor_0 through motor_13. The source metadata declares generic names but not calibration or exact physical units. The ALOHA project describes absolute joint-position and normalized gripper commands in its [real environment](https://github.com/tonyzhaozh/aloha/blob/main/aloha_scripts/real_env.py), but the LeRobot converted recording does not establish exact unit and sensor semantics here. Therefore **this is an illustrative raw-coordinate action/state mismatch diagnostic, NOT a physical simulator evaluation, calibrated tracking verdict, or evidence of safety.**

No training, hardware, camera files or imagery were accessed. No source data are modified or redistributed. SimRealAudit code at ae5ce74ec85edd3388ff777fadf631a4c06bcecd.

Reproduce with PyArrow 25.0.1:

```sh
base=https://huggingface.co/datasets/lerobot/aloha_static_battery/resolve/06dc3da83c4fd3d1889b00f1dfd3780da8421f64
curl -fL "$base/data/chunk-000/file-000.parquet" -o frames.parquet
curl -fL "$base/meta/info.json" -o info.json
# frames SHA256: 0e3bd584b8f4f442d84458f3a4f27ed8c6b1fc6557911bcedf55c345ff3a17d4
# info SHA256: 7731c3266c8167657303e6d25e824b5a20076ddc800c2f7d9a4eb8704a142a42
python - <<'PY'
import collections, csv, json, subprocess, sys
from pathlib import Path
import pyarrow.parquet as pq
info=json.loads(Path("info.json").read_text())
names=info["features"]["action"]["names"]["motors"]
assert names == info["features"]["observation.state"]["names"]["motors"]
config={"tolerances":{n:[0.1,0.0] for n in names},
        "max_gap_s":0.03,"min_coverage":1.0,"min_pairs":600,
        "max_lag_s":0.0,"diagnostics":True}
Path("case-config.json").write_text(json.dumps(config))
groups=collections.defaultdict(list)
for row in pq.read_table("frames.parquet").to_pylist():
    groups[row["episode_index"]].append(row)
for ep, rows in groups.items():
    for field,file in (("action","case-action.csv"),("observation.state","case-state.csv")):
        with open(file,"w") as f:
            w=csv.writer(f)
            w.writerow(["time_s",*names])
            w.writerows([r["timestamp"],*r[field]] for r in rows)
    result=subprocess.run([sys.executable,"-m","simreal_audit","case-action.csv","case-state.csv",
                         "--config","case-config.json","--output",f"case-report-{ep}.json"])
    print(ep,result.returncode)
PY
```

The fixed 0.1 absolute coordinate tolerance is an illustrative analysis setting, not a robot vendor tolerance, and is applied uniformly without retuning to fit the records. Relative tolerance zero, coverage 100%, no lag scan. 49/49 CLI runs exited 1 (not input error). 411,600 scalar matched pairs, zero missing; 4,201 sample-channel exceedances (1.02065%); 394 contiguous per-axis violation runs; 235 out of 686 episode-channel checks failed, 451 passed. Results are not independent samples or measures of task success.

| Raw channel | Threshold exceedances | Contiguous runs | Pooled RMSE in raw channel units | Maximum absolute difference |
|---|---:|---:|---:|---:|
| motor_0 | 0 | 0 | .00478 | .04909 |
| motor_1 | 189 | 48 | .02923 | .12425 |
| motor_2 | 0 | 0 | .02171 | .09204 |
| motor_3 | 0 | 0 | .00205 | .02454 |
| motor_4 | 13 | 2 | .01480 | .11351 |
| motor_5 | 0 | 0 | .00203 | .01994 |
| motor_6 | 6 | 2 | .03580 | .14611 |
| motor_7 | 0 | 0 | .00815 | .03835 |
| motor_8 | 68 | 24 | .03427 | .11505 |
| motor_9 | 65 | 13 | .02881 | .12272 |
| motor_10 | 315 | 39 | .02202 | .19328 |
| motor_11 | 1,769 | 101 | .04493 | .32981 |
| motor_12 | 1,035 | 53 | .03114 | .23623 |
| motor_13 | 741 | 112 | .05341 | .19609 |

Pooled RMSE per channel is the square root of the sum of each episode's squared RMSE weighted by its matched sample count, divided by total sample count. Longest observed contiguous violation run: episode 20, motor_13, 137 samples, 3.00–5.72 seconds (2.72s observed span). Peak magnitude 0.110927 at t=3.76s. This localization identifies where to inspect the recordings and motivates checking signal definitions and timestamps, not changing robot control or inferring continuous-time failure. All data have matching time-grid coordinates by construction from the original table; actual sensor clock synchronization is not established.
