"""Software simulation of the feed manufacturing workflow."""
MANUFACTURING_STAGES = [
    "Raw Material Receiving", "Grinding", "Weighing / Batching", "Mixing",
    "Conditioning", "Pelleting", "Cooling", "Quality Control", "Packaging",
]

class ManufacturingError(RuntimeError):
    """Raised when a simulated manufacturing stage fails."""

def simulate_manufacturing(quantities: dict[str, float], qc_report: dict, *, fail_at: str | None = None) -> list[dict[str, str]]:
    """Run a deterministic simulation; no physical equipment is controlled."""
    if not qc_report.get("passed"):
        raise ManufacturingError("Pre-manufacturing quality control did not pass.")
    if not quantities or any(float(value) < 0 for value in quantities.values()):
        raise ManufacturingError("Invalid ingredient quantities.")
    log = []
    for stage in MANUFACTURING_STAGES:
        if stage == fail_at:
            log.append({"stage": stage, "status": "failed", "details": "Simulated stage failure."})
            raise ManufacturingError(f"Manufacturing stopped at '{stage}'.")
        details = "Stage completed in software simulation."
        if stage == "Quality Control":
            details = "Final simulated QC checkpoint passed."
        log.append({"stage": stage, "status": "completed", "details": details})
    return log
