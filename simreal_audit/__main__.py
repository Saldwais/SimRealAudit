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
    args=p.parse_args(argv)
    try:
        with open(args.config,encoding="utf-8") as file:
            settings=json.load(file,object_pairs_hook=_object)
        if not isinstance(settings,dict):
            raise AuditError("Config must be a JSON object")
        if args.output and Path(args.output).resolve() in {Path(x).resolve() for x in (args.reference,args.observed,args.config)}:
            raise AuditError("Report path must not overwrite an input")
        try:
            result=audit(read_csv(args.reference),read_csv(args.observed),**settings)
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
