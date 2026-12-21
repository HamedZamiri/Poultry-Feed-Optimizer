# Ingredient lot intake review

## Purpose

This module turns an already validated lot dossier into a receipt checklist report. The operator supplies the required documents, quality tests and physical inspection items together with the site procedure, customer specification or other requirement reference.

## No invented requirements

The software deliberately does not prescribe a universal list of delivery documents, laboratory tests, sampling checks or acceptance limits. Requirements are supplied in the intake-review JSON and each item must cite the operator's own requirement reference. This avoids treating an unverified historical or secondary source as an active Iranian legal rule.

## Review states

- `hold_for_human_review`: one or more configured documents are missing/unverified, a required test is missing/not measured, or an inspection failed/was not checked.
- `complete_for_authorized_human_decision`: all configured checklist items have evidence recorded and verified as required. This is not lot acceptance or release.
- `not_configured`: an empty checklist is not treated as complete; the report remains on hold.

A physical check marked `pass` or `fail` requires the reviewer identity and a timezone-aware `checked_at` timestamp. A document marked `verified` requires reviewer identity and verification timestamp.

Every report keeps `safety_status` and `regulatory_compliance_status` at `not_assessed`, and `release_status` at `not_authorized_by_software`.

## CLI

```powershell
python -m src.ingredient_intake_cli .\examples\lot-dossier.json .\examples\lot-intake-review.json --output .\reports\lot-intake-review.json
```

Start from `examples/ingredient-lot-intake-review.template.json` and adapt the references to the actual site/customer procedures. See `schemas/ingredient-lot-intake-review.schema.json` for the intake checklist structure. Quality indicators are checked against the existing metric registry; no unit conversion or numeric pass/fail thresholds are introduced.
