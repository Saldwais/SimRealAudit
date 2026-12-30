"""Audit named experiment phases on the original time axis."""
from .audit import AuditError, Trace, _finite, audit


def audit_phases(ref, obs, phases, **settings):
    if not isinstance(phases, list) or not phases:
        raise AuditError("Phases must be a nonempty JSON array")
    if len(phases) > 1000:
        raise AuditError("At most 1000 phases are supported")
    overall = audit(ref, obs, **settings)
    parsed = []
    names = set()
    for i, phase in enumerate(phases):
        if not isinstance(phase, dict) or set(phase) != {"name", "start_s", "end_s"}:
            raise AuditError(f"Phase {i + 1} requires exactly name, start_s, end_s")
        name = phase["name"]
        if not isinstance(name, str) or not name.strip() or name != name.strip():
            raise AuditError(f"Phase {i + 1} name must be a nonempty trimmed string")
        if name in names:
            raise AuditError(f"Duplicate phase name: {name!r}")
        names.add(name)
        start = _finite(phase["start_s"], f"{name}.start_s", low=float("-inf"))
        end = _finite(phase["end_s"], f"{name}.end_s", low=float("-inf"))
        if end <= start:
            raise AuditError(f"Phase {name!r} end_s must be greater than start_s")
        if parsed and start < parsed[-1][2]:
            raise AuditError("Phases must be ordered and must not overlap")
        parsed.append((name, start, end))

    results = []
    assigned = 0
    for name, start, end in parsed:
        indices = [i for i, t in enumerate(ref.time) if start <= t < end]
        assigned += len(indices)
        item = {"name": name, "start_s": start, "end_s": end,
                "reference_rows": len(indices)}
        if len(indices) < 2:
            item.update(status="insufficient_data", report=None)
        else:
            segment = Trace(tuple(ref.time[i] for i in indices),
                            {c: tuple(v[i] for i in indices) for c, v in ref.values.items()})
            detail = audit(segment, obs, **settings)
            item.update(status=detail["status"], report=detail)
        results.append(item)
    overall["phases"] = results
    overall["phase_summary"] = {
        "status": "pass" if all(p["status"] == "pass" for p in results) else "fail",
        "assigned_reference_rows": assigned,
        "unassigned_reference_rows": len(ref.time) - assigned,
        "intervals": "[start_s, end_s); original observation log used for interpolation",
    }
    if overall["phase_summary"]["status"] != "pass":
        overall["status"] = "fail"
    return overall
