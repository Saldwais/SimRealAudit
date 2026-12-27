# Experimental replay validation: public SAGE SO-101 recordings

Executed 2026-12-27 UTC. This is an **external recorded-data validation** of the audit CLI, not a test of the maintainer's physical robot, full dynamics simulation, grasp success, or robot safety.

## Provenance

- [SAGE source, pinned](https://github.com/isaac-sim2real/sage/tree/5b31cfa35416d1300b5099557049bd8e9cb4507d/output/real/so101/custom), [dataset format documentation](https://github.com/isaac-sim2real/sage/blob/5b31cfa35416d1300b5099557049bd8e9cb4507d/README.md), Apache-2.0 project.
- [SimRealAudit tested source commit](https://github.com/Saldwais/SimRealAudit/commit/379767623cea467a227a11cfd2c6d1e78f93856d); [RoboDatasetDoctor tested source commit](https://github.com/Saldwais/RoboDatasetDoctor/commit/a3ab1cb06538d459271482fb7ac512aec28f5c84).
- Python 3.12.16, NumPy 2.3.5. No paid API, GPU, external device connection, or data modifications to the public source.

Select these three noncombat manipulator motion logs. The SAGE documentation describes real log timestamps in microseconds and joint positions in radians. All three logs had exactly coincident command and measured timestamps; the event log starts/ends were checked against row timestamps. Six scalar position channels use their original array order (generic ordinal names, not inferred joint naming). Normalize each timestamp to the recorded motion-start event and divide by 1e6.

| Motion | Source rows | Duration (s) | Max sample gap (s) |
|---|---:|---:|---:|
| slow_precision | 2,000 | 40.0998 | 0.020109 |
| pick_place | 4,840 | 97.0716 | 0.020114 |
| circular_motion | 4,700 | 94.2632 | 0.020108 |

### Held-out replay experiment

The SAGE repository provides real logs. The authors' corresponding processed sim-real archives are separately hosted; we did not retrieve these. Instead we ran a **small first-order kinematic response simulator**, trained only on slow_precision. Each joint uses a single response time constant selected on that separate recording by lowest RMSE over a fixed grid (0, 0.01, 0.02, 0.04, 0.08, 0.16, 0.32, 0.64 seconds). Positive tau uses a zero-order hold of the prior command; tau=0 is the instantaneous-command baseline. For each held-out motion, seed the simulator from the first independently measured position and exclude that seed row from scoring. No later measurement is used to update the simulated trajectory; no fitting on held-out motion data. The fitted tau vector was [0.32, 0.64, 0.64, 0.64, 0.64, 0.64] s. The boundary solution in five channels is not evidence of physically identified motor parameters.

Both raw command tracking (baseline, not simulation) and the simulated response were audited against real measured positions using a declared diagnostic absolute tolerance of 0.10 rad, no relative contribution, maximum interpolation gap 0.04 s, full coverage and no lag correction. This is an illustrative research threshold, not a hardware safety standard. The data are ordered samples, not independent trials.

| Motion | Audit reference | Rows | Coverage | Violations (axis samples) | Exit |
|---|---|---:|---:|---:|---:|
| pick_place | instantaneous command | 4,839 | 100% | 0 | 0 |
| pick_place | fitted first-order simulation | 4,839 | 100% | 468 on axis 6 | 1 |
| circular_motion | instantaneous command | 4,699 | 100% | 0 | 0 |
| circular_motion | fitted first-order simulation | 4,699 | 100% | 697 on axis 4, 1,022 on axis 5 | 1 |

There were **9,538 held-out timestamps / 57,228 scalar axis pairs** per reference type, with 114,456 scalar comparisons total across both reference types (not independent tests). Independent NumPy RMSE for every channel and expected pair counts were checked against the actual SimRealAudit CLI JSON. They matched.

| Motion/reference | Axis 1 RMSE (rad) | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|
| pick_place / command | 0.021720 | 0.053400 | 0.031473 | 0.021470 | 0.008315 | 0.012513 |
| pick_place / simulated | 0.028271 | 0.048579 | 0.022483 | 0.022576 | 0.008202 | 0.068815 |
| circular_motion / command | 0.006924 | 0.018614 | 0.020540 | 0.021582 | 0.018228 | 0.003611 |
| circular_motion / simulated | 0.006907 | 0.016072 | 0.018339 | 0.068018 | 0.075344 | 0.003593 |

Largest simulated absolute deviations: axis 6 pick_place = **0.272945 rad**, axes 4/5 circular_motion = **0.152600 / 0.152218 rad**. The fitted model is deliberately simple, and it **failed** held-out transfer while the direct-command comparison passed. This is evidence that the log audit distinguishes an inadequate simulated reference from the real measurements; it is not a claim that our model beats a physics engine. No hardware safety, physical task success, generalization or sensor calibration has been established.

### Independent RoboDatasetDoctor check

The same original command records feed a manifest (source row enumeration as frame IDs because original data do not contain explicit frame IDs), six action columns, and 0.04 s gap threshold. Original 11,540 rows across three episodes produced exit 0, zero errors and zero warnings. Two controlled corruptions of the exported manifest (not original-source defects) produced exit 1: removal of one row detected FRAME_GAP and TIMESTAMP_GAP; blanking one action detected MISSING_ACTION. The source lacks camera data in these logs; no camera check or motion control was performed.

## Reproduce

Run in a fresh directory. Obtain small logs from pinned public revisions; no raw data are republished.

```sh
mkdir inputs simreal doctor
REV=5b31cfa35416d1300b5099557049bd8e9cb4507d
ROOT="https://raw.githubusercontent.com/isaac-sim2real/sage/$REV/output/real/so101/custom"
for m in pick_place circular_motion slow_precision; do
  for f in control.csv state_motor.csv event.csv; do
    curl -fsSL "$ROOT/$m/$f" -o "inputs/$m-$f"
  done
done
curl -fsSL https://codeload.github.com/Saldwais/SimRealAudit/tar.gz/379767623cea467a227a11cfd2c6d1e78f93856d -o inputs/simreal.tar.gz
curl -fsSL https://codeload.github.com/Saldwais/RoboDatasetDoctor/tar.gz/a3ab1cb06538d459271482fb7ac512aec28f5c84 -o inputs/doctor.tar.gz
tar -xzf inputs/simreal.tar.gz --strip-components=1 -C simreal
tar -xzf inputs/doctor.tar.gz --strip-components=1 -C doctor
python -m pip install numpy==2.3.5
```

Save the following as `validate_sage.py` and run `python validate_sage.py`. It generates the input exports, reports and quantitative comparisons locally.

```python
import csv,json,sys,subprocess,math
from pathlib import Path
import numpy as np
P=Path(__file__).resolve().parent
names=('pick_place','circular_motion','slow_precision')
cols=[f'joint_{j+1}_rad' for j in range(6)]
out=P/'runs';out.mkdir(exist_ok=True)
data={}
manifest=[]
def csvrows(path):
    with path.open(newline='') as f:return list(csv.DictReader(f))
def write(path,head,rows):
    with path.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(head);w.writerows(rows)
for name in names:
    raw=csvrows(P/'inputs'/f'{name}-control.csv')
    obs=csvrows(P/'inputs'/f'{name}-state_motor.csv')
    events=csvrows(P/'inputs'/f'{name}-event.csv')
    assert len(raw)==len(obs)
    assert [x['timestamp'] for x in raw]==[x['timestamp'] for x in obs]
    assert len([x for x in events if x['event']=='MOTION_START'])==1
    assert len([x for x in events if x['event']=='DISABLE'])==1
    start=float(next(x['timestamp'] for x in events if x['event']=='MOTION_START'))
    end=float(next(x['timestamp'] for x in events if x['event']=='DISABLE'))
    assert float(raw[0]['timestamp'])==start and float(raw[-1]['timestamp'])==end
    ts=np.array([(float(r['timestamp'])-start)/1e6 for r in raw])
    U=np.array([json.loads(r['positions']) for r in raw])
    Y=np.array([json.loads(r['positions']) for r in obs])
    assert U.shape==Y.shape==(len(ts),6)
    assert np.all(np.isfinite(U)) and np.all(np.isfinite(Y)) and np.all(np.diff(ts)>0)
    data[name]=(ts,U,Y)
    for i,(t,u) in enumerate(zip(ts,U)):manifest.append([name,i,t,*u])
    print('source',name,len(ts),'duration',ts[-1],'median/max gap',np.median(np.diff(ts)),np.max(np.diff(ts)))
def doctor(rows,tag):
    path=out/(tag+'.csv');write(path,['episode','frame','timestamp',*['action.'+j for j in cols]],rows)
    cmd=[sys.executable,'-m','robodatasetdoctor',str(path),'--max-gap','0.04','--json']
    for c in cols:cmd+=['--action',c]
    r=subprocess.run(cmd,cwd=P/'doctor',capture_output=True,text=True)
    if r.returncode not in(0,1):raise RuntimeError(r.stderr)
    rep=json.loads(r.stdout);(out/(tag+'.json')).write_text(r.stdout)
    print('doctor',tag,r.returncode,rep['rows'],rep['summary'])
    return rep
doctor(manifest,'sage-original')
# Row IDs are enumeration, not source frame identifiers. Remove an interior row
# after export and verify controlled gap detection.
doctor(manifest[:12]+manifest[13:],'sage-drop-after-export')
bad=[r[:] for r in manifest];bad[12][3]='';doctor(bad,'sage-missing-action')
# First-order response simulation (no physics, no robot control).
# Fit time constants on slow_precision ONLY, initialized with first measurement.
# Positive tau uses held command from preceding timestamp; tau=0 is instantaneous baseline.
taus=[0.,.01,.02,.04,.08,.16,.32,.64]
def simulation(t,u,y0,tau):
    y=np.empty_like(u);y[0]=y0
    for k in range(1,len(t)):
        dt=t[k]-t[k-1]
        for j,tt in enumerate(tau):
            y[k,j]=u[k,j] if tt==0 else y[k-1,j]+(-math.expm1(-dt/tt))*(u[k-1,j]-y[k-1,j])
    return y
t,u,y=data['slow_precision']
score=[]
for tau in taus:
    pred=simulation(t,u,y[0],[tau]*6)
    score.append(np.sqrt(np.mean((pred[1:]-y[1:])**2,axis=0)))
tau=np.array(taus)[np.argmin(np.array(score),axis=0)]
print('fitted tau seconds',list(tau))
cfg={'tolerances':{x:[.1,0.] for x in cols},'max_gap_s':.04,'min_coverage':1.,'min_pairs':10,'max_lag_s':0.}
(out/'config.json').write_text(json.dumps(cfg))
stats={}
for name in ['pick_place','circular_motion']:
    t,u,y=data[name]; pred=simulation(t,u,y[0],tau)
    # Exclude seed row, which sets simulated initial conditions from measurement.
    obs=out/(name+'-real.csv');write(obs,['time_s',*cols],np.column_stack([t[1:],y[1:]]))
    for label,z in [('instant-command',u),('fitted-first-order-sim',pred)]:
        ref=out/(name+'-'+label+'.csv');write(ref,['time_s',*cols],np.column_stack([t[1:],z[1:]]))
        comp=out/(name+'-'+label+'.json')
        r=subprocess.run([sys.executable,'-m','simreal_audit',str(ref),str(obs),'--config',str(out/'config.json'),'--output',str(comp)],cwd=P/'simreal',capture_output=True,text=True)
        if r.returncode not in(0,1):raise RuntimeError(r.stderr)
        rep=json.loads(comp.read_text())
        rms=np.sqrt(np.mean((z[1:]-y[1:])**2,axis=0))
        for j,c in enumerate(cols):
            record=rep['channels'][c]
            assert math.isclose(rms[j],record['rmse'],rel_tol=1e-10)
            assert record['matched_pairs']==len(t)-1
        stats[(name,label)]={'rows':len(t)-1,'status':rep['status'],'rmse':list(rms),'violations':[rep['channels'][c]['violations'] for c in cols],'maxabs':[rep['channels'][c]['max_abs_error'] for c in cols]}
        print('simreal',name,label,r.returncode,stats[(name,label)])
```

Sources not republished. The source row files' SHA-256s were verified in the run; their pinned Git revision permits identical retrieval.
