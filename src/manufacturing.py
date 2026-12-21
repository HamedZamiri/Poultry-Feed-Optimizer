"""Software simulation of the feed manufacturing workflow.

This is a pure software simulation. It never controls physical equipment.
"""
from __future__ import annotations

import math
import numbers
from typing import Any, Mapping

MANUFACTURING_STAGES = [
    "Raw Material Receiving", "Grinding", "Weighing / Batching", "Mixing",
    "Conditioning", "Pelleting", "Cooling", "Quality Control", "Packaging",
]


class ManufacturingError(RuntimeError):
    """Raised when a simulated manufacturing stage fails.

    ``log`` holds the stage records produced before (and including) the failure,
    so callers can see exactly where the simulation stopped.
    """

    def __init__(self, message: str, log: list[dict[str, str]] | None = None):
        super().__init__(message)
        self.log = list(log or [])


def _validate_quantities(quantities: Any) -> dict[str, float]:
    if not isinstance(quantities, Mapping) or not quantities:
        raise ManufacturingError("Invalid ingredient quantities: a non-empty mapping is required.")
    clean: dict[str, float] = {}
    for name, value in quantities.items():
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            raise ManufacturingError(f"Invalid ingredient quantity for '{name}': not a number.")
        number = float(value)
        if not math.isfinite(number):
            raise ManufacturingError(f"Invalid ingredient quantity for '{name}': NaN/Infinity.")
        if number < 0:
            raise ManufacturingError(f"Invalid ingredient quantity for '{name}': negative value.")
        clean[name] = number
    if sum(clean.values()) <= 0:
        raise ManufacturingError("Invalid ingredient quantities: total weight must be positive.")
    return clean


def simulate_manufacturing(quantities: dict[str, float], qc_report: dict, *,
                           fail_at: str | None = None) -> list[dict[str, str]]:
    """Run a deterministic simulation of the nine stages, in order.

    The simulation starts only if ``qc_report['passed'] is True`` and quantities
    are valid (finite, non-negative). It stops at the first failing stage; the
    failure is raised as ``ManufacturingError`` and no later stage is executed.
    """
    if not isinstance(qc_report, Mapping) or qc_report.get("passed") is not True:
        raise ManufacturingError("Pre-manufacturing quality control did not pass.")
    clean = _validate_quantities(quantities)
    qc_weight = qc_report.get("batch_weight_kg")
    if qc_weight is not None:
        if (isinstance(qc_weight, bool) or not isinstance(qc_weight, numbers.Real)
                or not math.isfinite(float(qc_weight))
                or abs(float(qc_weight) - sum(clean.values())) > 1e-6):
            raise ManufacturingError("QC report batch weight does not match the supplied quantities.")
    if fail_at is not None and fail_at not in MANUFACTURING_STAGES:
        raise ManufacturingError(f"Unknown stage for fail_at: {fail_at!r}.")
    log: list[dict[str, str]] = []
    for stage in MANUFACTURING_STAGES:
        if stage == fail_at:
            log.append({"stage": stage, "status": "failed", "details": "Simulated stage failure."})
            raise ManufacturingError(f"Manufacturing stopped at '{stage}'.", log)
        details = "Stage completed in software simulation."
        if stage == "Quality Control":
            details = "Final simulated QC checkpoint passed."
        log.append({"stage": stage, "status": "completed", "details": details})
    return log
