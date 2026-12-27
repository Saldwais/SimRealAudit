"""Offline comparison of simulated and observed numeric time series."""
__version__ = "0.2.0"
from .audit import AuditError, Trace, audit, read_csv
__all__ = ["AuditError", "Trace", "audit", "read_csv"]
