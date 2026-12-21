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

# Absolute comparison tolerance for ingredient quantities, in kilograms.
# This is intentionally tighter than QC's formulation tolerance.
QC_QUANTITY_MATCH_ABS_TOLERANCE_KG = 1e-9
QC_BATCH_WEIGHT_ABS_TOLERANCE_KG = 1e-6


class ManufacturingError(RuntimeError):
    """Raised when a simulated manufacturing stage fails.

    ``log`` holds the stage records produced before (and including) the failure,
    so callers can see exactly where the simulation stopped.
    """

    def __init__(self, message: str, log: list[dict[str, str]] | None = None):
        super().__init__(message)
        self.log = list(log or [])


def _validate_quantities(quantities: Any, *, label: str = "ingredient quantities") -> dict[str, float]:
    if not isinstance(quantities, Mapping) or not quantities:
        raise ManufacturingError(f"Invalid {label}: a non-empty mapping is required.")
    clean: dict[str, float] = {}
    for name, value in quantities.items():
        if not isinstance(name, str) or not name.strip():
            raise ManufacturingError(f"Invalid {label}: ingredient names must be non-empty strings.")
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            raise ManufacturingError(f"Invalid {label} for '{name}': not a number.")
        try:
            number = float(value)
        except (OverflowError, ValueError) as exc:
            raise ManufacturingError(f"Invalid {label} for '{name}': not representable.") from exc
        if not math.isfinite(number):
            raise ManufacturingError(f"Invalid {label} for '{name}': NaN/Infinity.")
        if number < 0:
            raise ManufacturingError(f"Invalid {label} for '{name}': negative value.")
        clean[name] = number
    if not math.isfinite(sum(clean.values())) or sum(clean.values()) <= 0:
        raise ManufacturingError(f"Invalid {label}: total weight must be finite and positive.")
    return clean


def _require_qc_match(quantities: dict[str, float], qc_report: Mapping[str, Any]) -> None:
    approved_raw = qc_report.get("validated_quantities_kg")
    if not isinstance(approved_raw, Mapping) or not approved_raw:
        raise ManufacturingError(
            "QC report is missing validated_quantities_kg; a passing flag alone is insufficient.")

    approved = _validate_quantities(approved_raw, label="QC-approved quantities")
    if set(quantities) != set(approved):
        missing = sorted(set(quantities) - set(approved))
        extra = sorted(set(approved) - set(quantities))
        raise ManufacturingError(
            f"Manufacturing quantities do not match QC-approved ingredient names "
            f"(missing from QC={missing}, unexpected in QC={extra}).")

    mismatches = [
        name for name in quantities
        if abs(quantities[name] - approved[name]) > QC_QUANTITY_MATCH_ABS_TOLERANCE_KG
    ]
    if mismatches:
        raise ManufacturingError(
            "Manufacturing quantities differ from the QC-approved formulation for: "
            + ", ".join(sorted(mismatches)) + ".")

    qc_weight = qc_report.get("batch_weight_kg")
    if (isinstance(qc_weight, bool) or not isinstance(qc_weight, numbers.Real)):
        raise ManufacturingError("QC report is missing a valid batch_weight_kg.")
    try:
        qc_weight = float(qc_weight)
    except (OverflowError, ValueError) as exc:
        raise ManufacturingError("QC report batch_weight_kg is invalid.") from exc
    if not math.isfinite(qc_weight) or abs(qc_weight - sum(quantities.values())) > QC_BATCH_WEIGHT_ABS_TOLERANCE_KG:
        raise ManufacturingError("QC report batch weight does not match the supplied quantities.")


def simulate_manufacturing(quantities: dict[str, float], qc_report: dict, *,
                           fail_at: str | None = None) -> list[dict[str, str]]:
    """Run a deterministic simulation of the nine stages, in order.

    Manufacturing requires a successful QC report containing the exact
    ``validated_quantities_kg`` snapshot returned by ``validate_formulation``.
    Supplied ingredient names and amounts must match that snapshot within
    ``QC_QUANTITY_MATCH_ABS_TOLERANCE_KG`` (absolute kg; no relative tolerance).
    The QC batch weight must also match. It stops at the first failing stage.
    """
    if not isinstance(qc_report, Mapping) or qc_report.get("passed") is not True:
        raise ManufacturingError("Pre-manufacturing quality control did not pass.")
    clean = _validate_quantities(quantities)
    _require_qc_match(clean, qc_report)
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
