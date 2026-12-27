"""Deterministic invented laboratory data, not a hardware experiment."""
import csv
import math
from pathlib import Path
base=Path(__file__).parent
def signal(t):
    return math.sin(2.2*t)+0.3*math.cos(5.1*t)
for name, delay, bias, drift in [("reference.csv",0,0,0),("nominal.csv",0,0.004,0),("delayed_drift.csv",0.08,0.06,0.005)]:
    with (base/name).open("w",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(["time_s","position_m"])
        for i in range(201):
            t=i/50
            w.writerow([f"{t:.2f}",f"{signal(t-delay)+bias+drift*t:.9f}"])
