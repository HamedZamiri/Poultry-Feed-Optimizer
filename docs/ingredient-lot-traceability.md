# Ingredient lot traceability dossier

## Purpose

The lot dossier connects a received ingredient lot to its supplier, receipt date, representative sample, sampling method, laboratory report, analytical results and chain-of-custody events. It supplements the ingredient catalogue; it does not replace nutrient analyses or the Iran regulatory compliance engine.

## Data contract

- One dossier describes one ingredient lot and one identified sample/report set.
- Every result must identify the same sample and laboratory report as the dossier.
- Results reuse the registered quality-indicator IDs and exact units. Their analytical basis is explicitly one of `as_received`, `dry_matter`, or `not_applicable`; no conversion is performed.
- Sampling, test and report dates must be chronologically consistent.
- Chain-of-custody events require timezone-aware timestamps and chronological order.
- Laboratory accreditation is recorded as `not_provided`, `claimed`, or `independently_verified`. A claim is not verification; independent verification requires reviewer, date and evidence reference.
- Missing results or custody events create review warnings. They never mean zero, safe, conforming or approved for release.

## Validation

Use `validate_ingredient_lot_dossier` from `src.ingredient_lot`. The JSON Schema is `schemas/ingredient-lot-dossier.schema.json`.

A valid dossier returns `review_status: ready_for_human_review` and `safety_status: not_assessed`. Structural validity is not a regulatory assessment, laboratory accreditation decision, feed-safety certification or lot-release approval.

## Separation from formulation

Lot identity and quality results remain traceability/review data. They are not passed into the LP nutrient matrix. Only separately validated nutrient analyses are optimizer inputs. Iranian legal thresholds remain inactive until the underlying current official primary standard, edition, clause, applicability and effective status are verified.
