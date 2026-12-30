"""Command-line interface."""
import argparse
import json
from pathlib import Path
import sys
from .audit import AuditError, audit, read_csv

def _object(pairs):
    result = {}
    for key,value in pairs:
        if key in result:
            raise AuditError(f"Duplicate config key: {key}")
        result[key]=value
    return result

def main(argv=None):
    p=argparse.ArgumentParser(description="Audit paired simulation/observation CSV logs.")
    p.add_argument("reference",help="Simulation/reference CSV")
    p.add_argument("observed",help="Observed CSV")
    p.add_argument("--config",required=True,help="JSON with audit settings and per-channel tolerances")
    p.add_argument("--output",help="Optional JSON report; defaults to stdout")
    p.add_argument("--phases",help="Optional JSON array of named [start_s, end_s) experiment phases")
    args=p.parse_args(argv)
    try:
        with open(args.config,encoding="utf-8") as file:
            settings=json.load(file,object_pairs_hook=_object)
        if not isinstance(settings,dict):
            raise AuditError("Config must be a JSON object")
        if args.output and Path(args.output).resolve() in {Path(x).resolve() for x in (args.reference,args.observed,args.config,*([args.phases] if args.phases else []))}:
            raise AuditError("Report path must not overwrite an input")
        try:
            phases=None
            if args.phases:
                from .phases import audit_phases
                with open(args.phases,encoding="utf-8") as file:
                    phases=json.load(file,object_pairs_hook=_object)
                if phases is None:
                    raise AuditError("Phases must be a nonempty JSON array")
            reference=read_csv(args.reference)
            observed=read_csv(args.observed)
            if args.phases:
                result=audit_phases(reference,observed,phases,**settings)
            else:
                result=audit(reference,observed,**settings)
        except TypeError as exc:
            raise AuditError(f"Invalid configuration: {exc}") from exc
        data=json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+"\n"
        if args.output:
            Path(args.output).write_text(data,encoding="utf-8")
        else:
            print(data,end="")
        return 0 if result["status"]=="pass" else 1
    except (AuditError,ValueError,OSError) as exc:
        print(f"simreal-audit: {exc}",file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
