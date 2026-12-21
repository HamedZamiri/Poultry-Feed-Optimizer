# Profile-aware formulation pipeline

## Purpose

`src/formulation_pipeline.py` connects the existing validated modules into one application workflow:

1. Resolve one species/genetic-line profile and one phase within that profile.
2. Validate the observation used to select that phase (broiler age, layer rearing body weight, or layer hen-day production).
3. Validate each nutrient requirement against its semantic nutrient ID, analytical form, units, basis, source, profile, and phase.
4. Convert layer daily-intake requirements only when explicit feed intake (value, unit, and as-fed/dry-matter basis) is supplied.
5. Select one named laboratory sample for every ingredient and validate its analytical matrix against the selected requirements.
6. Build LP inputs, optimize the batch, independently recalculate QC, and run the nine-stage manufacturing software simulation.
7. Return one report containing profile and phase identity, requirement sources, selected sample/lot metadata, formulation quantities, cost/currency, nutrient results, ingredient contributions and constraint margins, QC, and manufacturing log.

## API

```python
from src.formulation_pipeline import run_formulation_pipeline

report = run_formulation_pipeline(
    profile_id="broiler_ross_as_hatched_2_0_3_5kg",
    phase_id="starter",
    phase_observation={"age_days": 5},
    requirements=selected_phase_requirements,
    ingredient_catalog=ingredient_catalog,
    sample_selection={
        "corn": "corn-lab-sample-2026-11",
        "soybean_meal": "sbm-lab-sample-2026-11",
    },
    batch_weight_kg=1000,
    lot_dossiers=received_lot_dossiers,
    require_lot_dossiers=True,
)
```

For layer daily-intake requirements, pass the explicit assumption:

```python
feed_intake={
    "value": 110,
    "unit": "g/bird/day",
    "basis": "as_fed",
}
```

The example values above are interface illustrations, not poultry feeding recommendations. The requirements and ingredient analyses must come from applicable, traceable sources before a production formulation is attempted.

## Safety and scope

- A phase from another profile cannot be substituted; requirement profile and phase IDs must match the selected pair.
- The pipeline does not invent or embed Ross/Hy-Line nutrient limits. The caller supplies source-attributed requirements for the selected profile and phase.
- Daily intake is not treated as concentration. Layer conversion requires an explicit feed-intake assumption.
- Dry matter and as-fed values, total and digestible nutrients, available and digestible phosphorus, and ME/AMEn remain distinct. No implicit conversions occur.
- Each ingredient must use a deliberately selected sample ID. The pipeline does not choose the newest sample or average laboratory results.
- All ingredient prices must use one currency and carry a price date/source. Currency conversion must be performed explicitly before optimization.
- QC independently checks the optimized formulation; manufacturing simulation cannot start unless QC passes and receives the exact approved quantity snapshot.
- Manufacturing remains a software simulation. The reported objective is ingredient cost only, not total production cost.
- This is a technical formulation tool, not a substitute for local regulations or review by a qualified poultry nutritionist.

## Tests

`tests/test_formulation_pipeline.py` exercises a synthetic broiler formulation end-to-end, explicit layer daily-intake conversion, the required feed-intake gate, phase-observation validation, QC, and all nine simulated manufacturing stages. Test data are synthetic and are not feeding recommendations.


## Command-line execution

The same pipeline can be run from a JSON request file:

```powershell
python -m src.profile_main .\\examples\\my-formulation.json --output .\\reports\\my-formulation-report.json
```

The JSON object uses the same keyword fields as `run_formulation_pipeline`: `profile_id`, `phase_id`, `phase_observation`, `ingredient_catalog`, `sample_selection`, and `batch_weight_kg`. `requirements` may be omitted to load the source-backed requirements for that exact profile/phase. For a Hy-Line production phase, `phase_observation` must also include `age_weeks` so the age-banded calcium and phosphorus values are selected. `feed_intake` is required when the selected requirements include daily intake. Ross reference values require `allow_provisional_reference_basis: true` because the source does not explicitly identify as-fed versus dry-matter basis. The CLI writes a machine-readable report and exits with code 1 on invalid input or a failed pipeline. Keep actual laboratory data, price quotes, and selected requirement sources in the request file; do not treat synthetic test fixtures as feeding recommendations.


## Optional lot traceability gate

The formulation pipeline accepts two additional inputs:

- `lot_dossiers`: a non-empty list of lot dossier objects, using the structure documented in [ingredient-lot-traceability.md](ingredient-lot-traceability.md).
- `require_lot_dossiers`: set to `true` to make dossier linkage mandatory for every explicitly selected ingredient sample.

When enabled, the pipeline validates every supplied dossier against the ingredient catalogue and then verifies that every selected sample has a matching dossier. Missing dossiers, orphan records, duplicate links, or any mismatch in ingredient, class, lot, supplier, sample date, laboratory or report identity stop the pipeline before optimization.

The gate is disabled by default to preserve existing workflows. A successful link means identity/provenance matching only. It does not mean the dossier is complete for a particular site's receipt checklist, the laboratory's accreditation is independently verified, the ingredient is safe, or the lot is legally compliant or released. Safety remains `not_assessed`; an authorized human retains the acceptance/release decision. Dossier results are not merged into nutrient analyses or LP inputs.

The same options can be included in the JSON request used by `src.profile_main`; the CLI forwards them to the pipeline without a separate command-line switch.

## Optional lot intake-review gate

For a stricter receipt workflow, pass `lot_intake_reviews` as a list of objects. Each object contains:

- `dossier`: the complete lot dossier for one catalogue sample.
- `intake_review`: the operator-configured receipt checklist for that dossier.

Set `require_lot_intake_reviews=True`. This mode also enforces exact catalogue-to-dossier identity matching, so a separate `lot_dossiers` argument must not be supplied and `require_lot_dossiers` must remain false. Every selected sample must have exactly one matching dossier and intake review. The intake review must return `complete_for_authorized_human_decision`; missing records, unconfigured checklists, missing/unverified evidence, non-measured required tests, or failed inspections hold the selected sample and stop the pipeline before optimization.

The checklist remains operator-configured; the software invents no Iranian legal document list or acceptance limits. A complete review means only that the configured evidence is ready for an authorized human decision. It does not record that decision, certify safety, establish regulatory conformity, or authorize release. The output keeps `safety_status`, `regulatory_compliance_status`, and `release_status` explicitly unapproved. An authorized human must still decide acceptance/release.

Example API shape:

```python
report = run_formulation_pipeline(
    profile_id="broiler_ross_as_hatched_2_0_3_5kg",
    phase_id="starter",
    phase_observation={"age_days": 5},
    ingredient_catalog=ingredient_catalog,
    sample_selection={"corn": "corn-sample-2026-11"},
    batch_weight_kg=1000,
    lot_intake_reviews=[
        {"dossier": corn_lot_dossier, "intake_review": corn_receipt_checklist},
    ],
    require_lot_intake_reviews=True,
)
```

The same keys can be supplied in the JSON request used by `src.profile_main`. See [ingredient-lot-intake-review.md](ingredient-lot-intake-review.md) for the checklist fields and [catalogue-to-lot-traceability.md](catalogue-to-lot-traceability.md) for identity matching.


## Optional human lot disposition gate

For a final explicit human decision before formulation, set both `require_lot_intake_reviews: true` and `require_lot_dispositions: true`. Each item in `lot_intake_reviews` must then contain three objects: `dossier`, `intake_review`, and `disposition`.

The disposition must identify the exact ingredient, lot, sample and receipt; include a decision ID, decision maker, authority role, internal authorization reference, timezone-aware timestamp, reason and at least one evidence reference. Accepted decisions use `accepted_for_use`; `rejected` and `hold` are valid recorded outcomes but block the selected sample from formulation. Acceptance is invalid if the linked intake review is not complete. Missing or mismatched decisions stop the pipeline before optimization.

The software records the authorization reference as supplied; it does not authenticate the person or independently verify their authority. Even when the human disposition is `accepted_for_use`, safety and regulatory compliance remain `not_assessed`, and software release remains `not_authorized_by_software`. The gate records the human's decision; it does not make that decision or certify the lot.

Example JSON fragment:

```json
{
  "require_lot_intake_reviews": true,
  "require_lot_dispositions": true,
  "lot_intake_reviews": [
    {
      "dossier": {},
      "intake_review": {},
      "disposition": {
        "schema_version": 1,
        "decision_id": "DECISION-001",
        "ingredient_id": "corn",
        "lot_id": "LOT-001",
        "sample_id": "SAMPLE-001",
        "receipt_id": "RECEIPT-001",
        "decision": "accepted_for_use",
        "decided_by": "Authorized QA manager",
        "authority_role": "QA manager",
        "authorization_reference": "INTERNAL-AUTHORITY-MATRIX-REF",
        "decided_at": "2026-12-01T12:00:00+03:30",
        "reason": "Decision rationale recorded by the responsible person.",
        "evidence_references": [
          {"reference_type": "laboratory_report", "reference": "LAB-REPORT-001"}
        ]
      }
    }
  ]
}
```

The empty dossier and checklist objects above are placeholders, not valid production records. See [ingredient-lot-intake-review.md](ingredient-lot-intake-review.md) and [ingredient-lot-disposition.schema.json](../schemas/ingredient-lot-disposition.schema.json) for the full contracts.

## Source-backed reference requirement catalogue

The integrated pipeline can load reference requirements directly by profile and phase when `requirements` is omitted. The current catalogue includes Hy-Line Brown production-phase daily nutrient intakes from the December 2025 guide (Economical Performance, page 14), plus age-banded calcium and phosphorus intakes. For this layer path, include `age_weeks` in `phase_observation`; those age-based mineral requirements are added automatically. An explicit feed-intake value, unit, and basis is still mandatory to convert daily requirements to diet concentrations.

Ross Table 2 (2022, page 4) has also been transcribed for the four broiler phases. Aviagen explicitly identifies its energy values as metabolizable energy and its digestible amino-acid values as SID. However, the table does not explicitly state whether the diet concentration basis is as-fed or dry matter. Those values are therefore marked provisional and the pipeline refuses to load them unless the caller explicitly sets `allow_provisional_reference_basis=true`. Confirm this interpretation with a qualified nutritionist and the applicable local formulation basis before using them. The crude-protein figures are retained as reference-only typical values because Aviagen explicitly says they are not requirements per se.

The Hy-Line production phase thresholds in the profile catalogue now match the guide's Economical Performance bands: Layer 3 91–88%, Layer 4 87–83%, and Layer 5 below 83%. The source prints integer percentage bands; observations in gaps between printed bands fail closed rather than being assigned by an invented interpolation.

Reference data are source-transcriptions, not universal feeding prescriptions. The guide itself calls for local and market-specific adjustments. Ingredient analyses must match the exact analytical form, units, and basis before optimization.


Hy-Line rearing requirements are also available for Starter 1, Starter 2, Grower, Developer, and Pre-Lay from page 13. These are dietary concentrations with SID amino acids, ME, calcium, available/digestible phosphorus, sodium, chloride, linoleic acid, and choline. As with the Ross table, the guide does not explicitly state as-fed versus dry-matter basis; these records are basis-gated and require `allow_provisional_reference_basis: true` only after the user has reviewed and acknowledged that interpretation. The source's crude-protein figures remain informational typical values, not LP constraints.

The Pre-Lay phase requires both a body-weight observation and explicit `age_weeks` and `first_egg_occurred` inputs. The pipeline rejects Pre-Lay before 15 weeks and after the first egg, matching the guide's caution.


## Optional inventory availability gate

The pipeline can use an event-derived inventory report to constrain formulation to the exact selected ingredient lot and laboratory sample. Enable it with `require_inventory_availability: true`, provide `inventory_ledger`, and set an explicit `inventory_as_of_date` (ISO date). The ledger contains receipt, disposition and issue events; receipt stock starts quarantined, and the disposition event embeds the dossier, configured intake checklist and human decision for revalidation.

The pipeline matches ingredient ID, lot ID and sample ID for every selected catalogue sample. It blocks if a match is missing, the lot is quarantined/held/rejected/expired, or available book stock is below the ingredient's minimum inclusion. Otherwise it caps the LP maximum inclusion at the remaining available kg for that lot. This cap is applied before optimization, so the solver cannot allocate more than the ledger's available book quantity.

This is not a physical stock check. The human authority assertion is not independently authenticated; safety and Iranian legal conformity remain separate and unassessed. The inventory report is a derived book balance and not an ERP/accounting or warehouse-control system. See [ingredient-inventory.md](ingredient-inventory.md).


## Formulation explainability

Every successful run also includes a `formulation_analysis` section with ingredient inclusion and cost shares, nutrient contribution breakdowns, margins to each minimum/maximum, near-boundary indicators, and measured/predicted/calculated input counts. It is descriptive only and does not change the optimized formula. See [formulation-analysis.md](formulation-analysis.md) for interpretation and limitations.


## Optional what-if scenarios

Pass `what_if_scenarios` to `run_formulation_pipeline` to attach `scenario_analysis` to the normal result. Each scenario may adjust selected ingredient prices using `price_multipliers` or `price_overrides`, and/or reduce selected `max_inclusion_kg` caps. The baseline is always included. See [formulation-scenarios.md](formulation-scenarios.md) for the input shape, outputs, and limitations. Scenarios are not run unless this argument is supplied.


### JSON request example

The optional argument is named `what_if_scenarios` and must be placed at the top level of the same JSON request passed to `src.profile_main`. It is not a separate command-line argument. Copy the property from [the ready-to-copy example](../examples/formulation-scenarios.example.json) into the existing request object; do not replace the rest of the formulation input. See [formulation-scenarios.md](formulation-scenarios.md).


## Ingredient concentration and dependency indicators

The formulation_analysis report also includes descriptive concentration indicators for total ingredient inclusion and for each nutrient's arithmetic contribution. These include the largest share, top-three share, Herfindahl index (0–10,000), and effective number of equally weighted ingredients/sources. Zero-inclusion ingredients are excluded. No default warning threshold is applied because no universal nutritional or legal threshold is assumed. The indicators can help identify formulas that depend heavily on one ingredient or one nutrient source, but they do not prove supply-chain resilience or biological robustness.
