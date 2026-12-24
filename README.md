# Poultry-Feed-Optimizer

Least-cost poultry feed formulation and manufacturing workflow simulation using linear programming.

## Features
- Least-cost formulation using SciPy's HiGHS linear programming solver.
- Post-optimization explainability: ingredient inclusion and cost shares, nutrient contribution breakdowns, margins to minimum/maximum constraints, near-boundary flags, ingredient/nutrient-source concentration indicators, and measured/predicted/calculated analysis counts.
- Optional what-if formulation scenarios for explicit ingredient price changes and availability caps, with full LP re-optimization and baseline comparison.
- Top-level JSON request integration for configurable what-if scenarios, with a copy-ready example and schema fragment.
- Extensible nutrient minimum and maximum constraints.
- Independent, source-attributed broiler and layer profile catalogue with species-specific phase selection and validation.
- Source-backed Ross and Hy-Line nutrient reference catalogue, including SID identity, daily layer intake, age-banded calcium/phosphorus, and explicit safeguards for unspecified analytical basis.
- Append-only, exact-sample manual transcription of measured laboratory nutrient results, with canonical nutrient semantics, report linkage, and strict JSON duplicate-key/non-finite-token rejection and SHA-256 content fingerprints for the input and updated records, with a dedicated receipt JSON Schema.
- Profile-aware laboratory nutrient test planning that creates a source-backed request checklist for every ingredient and the exact broiler/layer phase requirements, without inventing results or ingredient acceptance limits.
- Profile-aware measured nutrient coverage preflight for exact broiler/layer phase requirements and selected ingredient samples; measured results must link to the exact sample laboratory report, while predicted/calculated values and semantic metadata mismatches remain uncovered.
- Ingredient inclusion bounds and fixed batch mass.
- Traceable ingredient sample ingestion with laboratory report IDs, analysis dates, nutrient-specific methods, result origin, and a JSON Schema template.
- Optional SHA-256 and file-size verification for received laboratory report files, with explicit distinction between byte integrity and issuer authenticity.
- Versioned supplier quotation history with operator-assigned quote IDs, explicit active-quote selection, retained historical prices, source provenance, and freshness checks; no automatic newest-quote selection or currency conversion.
- Separate, report-linked ingredient safety/quality indicators (mycotoxins, soybean heat-processing markers, and lipid quality) with exact-unit and ingredient-class validation; indicators never enter the LP matrix.
- Lot-level traceability dossiers linking supplier, receipt, sample, laboratory report, analytical results, accreditation evidence and timezone-aware chain-of-custody events; dossier validation never certifies safety or feeds the LP.
- Operator-configurable receipt reviews for delivery documents, explicitly required laboratory indicators and physical inspection evidence, with audit trails and hold flags; no default legal checklist or automatic lot release.
- Separate auditable human lot dispositions (accepted for use, rejected, or hold) linked to exact lot/sample/receipt identities, decision maker, authority reference, timestamp, rationale, and evidence references; authorization is not independently authenticated and software never authorizes release.
- Lot-level book inventory event ledger for receipt, human disposition and production issue; quarantines stock on receipt, blocks held/rejected/expired lots and over-issues, and derives balances rather than trusting manually entered stock totals.
- Multi-location lot balances with audited transfers, production reservations/releases, issue-linked returns, approved stock adjustments, and FEFO allocation planning. Reservations reduce unreserved stock; FEFO plans do not reserve or issue stock automatically.
- Production-order material planning that scales a QC-passed formulation, matches exact selected lab samples to accepted inventory, allocates lots by FEFO, and emits validated reservation proposals without silently mutating the inventory ledger.
- Operator-entered production execution reconciliation with reservation-linked scale weighments, actual stock issue proposals, unused reservation releases, per-ingredient variances, and human-reviewed mass-balance reporting.
- Finished-feed batch quality traceability linking configured laboratory tests, sampling records, exact production batches and consumed ingredient lots, with a separate auditable human disposition; no specification limits or release authority are inferred.
- Finished-goods stock ledger with a strict human-release gate, package-level stock accounting, customer-order reservations before dispatch, dispatch history, and append-only quality hold / hold-release controls.
- Iran-first regulatory source register and a jurisdiction-aware compliance engine that activates only rules verified against current official primary texts; unverified limits remain inactive and report as not assessed.
- Separate literature-source registry and regional/product-specific ingredient composition statistics with mean, SD, min/max and sample counts; literature values cannot masquerade as supplier-lot laboratory analyses.
- Strict input validation: NaN, Infinity, booleans, strings and missing values are rejected with explicit errors.
- Independent quality-control recalculation (batch weight, ingredient bounds, nutrients, cost) that does not reuse optimizer code or trust its output.
- Nine-stage software manufacturing simulation: starts only after a successful QC, requires the exact QC-approved ingredient quantities, rejects invalid quantities, and stops at the first failing stage.
- Automated tests with pytest and a GitHub Actions workflow (`.github/workflows/tests.yml`) that runs them on every push and pull request.

See [formulation analysis](docs/formulation-analysis.md) for nutrient margins and ingredient contributions. See [production order planning](docs/production-order-planning.md) for the order contract, FEFO allocation, and reservation boundary. See [production execution](docs/production-execution.md) for actual weighment records, inventory issue/release proposals, and reconciliation limitations. See [finished-product batch quality](docs/product-batch-quality.md) for sampling, laboratory evidence, lot genealogy and human batch disposition. See [finished-goods inventory](docs/finished-goods.md) for batch stock, packaging, customer dispatches and quality holds.

## Ingredient data intake

When laboratory certificates are not yet available, use [the non-runnable ingredient data intake template](examples/ingredient-data-intake.template.json) and follow [the ingredient data intake guide](docs/ingredient-data-intake.md). This worksheet is deliberately not a validated catalogue: do not pass it to the formulation CLI or fill missing laboratory evidence with invented values.

## Laboratory nutrient test planning

When laboratory analyses are not yet available, generate a test request checklist for the exact selected profile/phase and every ingredient:

```powershell
python -m src.laboratory_test_plan_cli .\\path\\to\\lab-test-plan-request.json --output .\\reports\\lab-test-plan.json
```

The planner resolves the source-backed nutrient panel, requires explicit layer age/feed-intake assumptions where applicable, and keeps finished-feed constraints separate from ingredient acceptance limits. See [laboratory nutrient test planning](docs/laboratory-test-planning.md). It does not create sample IDs, results, safety limits, or regulatory approvals.

## Profile-aware nutrient evidence preflight

Before a formulation, audit whether every selected ingredient sample has a measured laboratory result for every nutrient required by its selected profile and phase:

```powershell
python -m src.nutrient_coverage_cli .\\path\\to\\coverage-request.json --output .\\reports\\nutrient-coverage.json
```

The request uses the profile/phase, phase observation, ingredient catalogue and exact sample selection; layer daily-intake requirements need explicit `feed_intake`. See [measured nutrient coverage](docs/nutrient-coverage.md). A complete coverage report is not a safety, adequacy, regulatory or feed-release approval.

## Isolated research/demo mode

Run the reference-based, two-ingredient crude-protein blending exercise with `python -m src.research_demo --output .\\reports\\research-demo-report.json`. This mode is deliberately separate from operational formulation: it uses Feedipedia aggregate reference means, transparent calculated as-fed values, and fictional XTS test credits. It is not a complete poultry diet and must not be used to manufacture or feed birds. See [research/demo mode](docs/research-demo-mode.md).

## Requirements
Python 3.10+ and the dependencies in requirements.txt.

## Run
Install dependencies with: python -m pip install -r requirements.txt
Run the legacy educational demo with: `python -m src.main`
Run an integrated species-aware formulation from a JSON request with: `python -m src.profile_main path/to/request.json --output path/to/report.json`. For controlled pilot calculations using real lot evidence, add `"operational_mode": true`; this enforces measured nutrient results, supplier/lot identity, quality-indicator evidence, human lot acceptance, and exact available stock. It still blocks feed release while Iranian regulatory rules are not verified. See [controlled operational pilot mode](docs/operational-mode.md). (omit `requirements` to load source-backed phase requirements; supply `feed_intake` for layer daily-intake data and `allow_provisional_reference_basis: true` to acknowledge the provisional Ross basis; optionally set `require_lot_dossiers: true` and provide `lot_dossiers` to block optimization unless every selected sample matches a validated lot dossier; for the stricter receipt gate, set `require_lot_intake_reviews: true` and provide `lot_intake_reviews` entries containing each dossier plus its operator-configured intake checklist, so any selected lot on hold or with an unconfigured checklist blocks optimization; add `require_lot_dispositions: true` and a human `disposition` record to every entry to require explicit `accepted_for_use` before optimization; optionally set `require_inventory_availability: true`, supply `inventory_ledger` and `inventory_as_of_date` to cap each selected ingredient's maximum inclusion at the remaining book stock for its exact lot/sample)
Create a production-order material plan from a successful QC-passed formulation report, ingredient catalogue, and current inventory ledger with: `python -m src.production_order_cli path/to/order.json path/to/formulation-report.json path/to/ingredient-catalog.json path/to/inventory-ledger.json --output path/to/production-order-plan.json` (a ready plan contains reservation events to append transactionally; it does not reserve stock by itself). Reconcile operator-entered actual production weighments against the persisted reservation ledger with: `python -m src.production_execution_cli path/to/execution.json path/to/order-plan.json path/to/inventory-ledger-with-reservations.json --output path/to/execution-reconciliation.json` (the report proposes stock issues and unused reservation releases; persist them transactionally only after review). Validate finished-product sampling and laboratory evidence with: `python -m src.product_batch_quality_cli path/to/finished-product-sample.json path/to/production-execution-report.json path/to/production-order-plan.json --output path/to/batch-quality-report.json`; add `--disposition path/to/batch-disposition.json` to record a linked human decision. Required tests/specification references are operator-configured; no numeric acceptance limits or software release authorization are inferred. Evaluate finished-goods stock with: `python -m src.finished_goods_cli path/to/finished-goods-ledger.json --as-of-date YYYY-MM-DD --output path/to/finished-goods-stock-report.json`. The same CLI supports non-persisted `--propose-reservation` and `--propose-dispatch` events; see [finished-goods workflow](docs/finished-goods.md) for exact arguments and append/commit requirements. Only a batch with complete configured quality evidence and an explicit human release decision may be received into finished-goods stock.

Convert a completed ingredient-data intake worksheet into a validated catalogue with: `python -m src.ingredient_data_intake_cli path/to/completed-intake.json --output data/ingredient_catalog.json`. This command never fills missing values or invents laboratory evidence; see [ingredient data intake](docs/ingredient-data-intake.md).
Validate a lot dossier and verify the exact laboratory report file against its recorded SHA-256 with: `python -m src.ingredient_lot_cli path/to/lot-dossier.json --report-file path/to/lab-report.pdf --output path/to/integrity-report.json`. This detects file changes relative to the recorded fingerprint but does not authenticate the issuing laboratory or certify report contents; see [ingredient data intake](docs/ingredient-data-intake.md).

Append a supplier quotation without overwriting the source catalogue with: `python -m src.supplier_price_cli path/to/ingredient-catalog.json path/to/supplier-quote.json --output path/to/ingredient-catalog.updated.json --ingredient-id corn --legacy-quote-id corn-existing-price`. Add `--activate` only when the new quote should become the optimizer's active price. To activate an already retained quote, omit the quote file and use `--select-quote-id quote-id`. The CLI preserves history, validates the resulting catalogue, and refuses to overwrite an existing output file; see [ingredient data intake](docs/ingredient-data-intake.md).

Validate an ingredient-lot dossier with: `python -m src.ingredient_lot_cli path/to/lot-dossier.json --output path/to/lot-review.json` (a valid report remains `not_assessed` for safety and requires human review).
Validate ingredient-lot dossiers against catalogue samples with: `python -m src.ingredient_catalog_lot_cli path/to/ingredient-catalog.json path/to/lot-dossiers.json --output path/to/catalog-lot-links.json` (this opt-in identity/provenance check does not assess safety or release lots).
Review lot receipt evidence with: `python -m src.ingredient_intake_cli path/to/lot-dossier.json path/to/intake-checklist.json --output path/to/intake-review.json`. A complete checklist is still not a lot-release decision. Record and validate a human lot disposition with: `python -m src.ingredient_disposition_cli path/to/lot-dossier.json path/to/intake-checklist.json path/to/lot-disposition.json --output path/to/disposition-report.json`. Human acceptance is recorded separately and does not authorize software release or certify safety. Evaluate the inventory ledger with: `python -m src.ingredient_inventory_cli path/to/inventory-ledger.json --as-of YYYY-MM-DD --output path/to/inventory-report.json`. Add `--fefo-ingredient corn --fefo-quantity-kg 750` to produce a planning-only FEFO allocation alongside the balance report. Transfers, reservations, reservation releases, returns and approved adjustments are documented in [docs/ingredient-inventory.md](docs/ingredient-inventory.md). Receipts remain quarantined until a structurally valid human acceptance event; issues are blocked for held, rejected, expired, or insufficient stock.
Run tests with: `pytest -q`

## Error handling
- `InvalidInputError` (optimizer) and `InvalidQCInputError` (QC; also a `ValueError`) signal malformed input.
- `OptimizationError` signals an infeasible or failed LP; `QualityControlError` signals a failed QC check; `ManufacturingError` signals a QC gate or stage failure (its `.log` shows where the simulation stopped).
- `python -m src.main` prints `ERROR: ...` and exits with code 1 on any of these.

## Sample data notice
The legacy generic example in `data/formulation.json` uses illustrative educational prices, nutrient values, and formulation limits; it is not a validated poultry diet. Source-transcribed requirements and literature ingredient reference profiles are separately labelled and carry their own provenance and limitations. Nutrient values now carry explicit units and analytical basis. The sample uses as-fed values; protein is stored as a fraction and energy in kcal/kg. The objective cost includes raw ingredients only, not industrial processing costs.

## Independent species profiles
Separate broiler and commercial layer reference profiles are available in `data/species_profiles.json`, with validation and phase-selection helpers in `src/species_profiles.py`. Broiler phases are age-based; layer rearing phases use body-weight checkpoints; layer production phases use hen-day production and peak-relative transitions. The integrated `src/formulation_pipeline.py` connects profile/phase selection, source-attributed nutrient requirements, explicit layer daily-intake conversion, selected ingredient laboratory samples, LP optimization, independent QC, and the nine-stage manufacturing simulation. Source-transcribed Ross and Hy-Line reference values are stored in `data/nutrient_requirements.json`; Ross values remain basis-gated where the source does not state as-fed versus dry matter. No unverified ingredient analyses are embedded as recommendations. Iranian regulatory evidence datasets are kept separate from active legal rules: [historical aflatoxin evidence](data/historical/iran-aflatoxin-5925-secondary-evidence.json), [maize and soybean standard evidence](data/historical/iran-commodity-standards-1445-800-evidence.json), and [mycotoxin/heavy-metal standard evidence](data/historical/iran-mycotoxin-heavy-metal-standard-evidence.json). See [docs/ingredient-inventory.md](docs/ingredient-inventory.md), [schemas/ingredient-inventory-ledger.schema.json](schemas/ingredient-inventory-ledger.schema.json), and [examples/ingredient-inventory-ledger.template.json](examples/ingredient-inventory-ledger.template.json). See [docs/catalogue-to-lot-traceability.md](docs/catalogue-to-lot-traceability.md), [docs/ingredient-lot-traceability.md](docs/ingredient-lot-traceability.md), [docs/ingredient-lot-intake-review.md](docs/ingredient-lot-intake-review.md), and [schemas/ingredient-lot-intake-review.schema.json](schemas/ingredient-lot-intake-review.schema.json), [schemas/ingredient-lot-disposition.schema.json](schemas/ingredient-lot-disposition.schema.json). See [docs/iran-regulatory-profile.md](docs/iran-regulatory-profile.md), [docs/ingredient-quality-indicators.md](docs/ingredient-quality-indicators.md), [docs/species-profiles.md](docs/species-profiles.md), [docs/nutrient-requirements.md](docs/nutrient-requirements.md), [docs/formulation-pipeline.md](docs/formulation-pipeline.md), and [docs/ingredient-data-quality.md](docs/ingredient-data-quality.md) for the workflow and scientific/data safeguards. Literature composition ranges are available for screening through `src.ingredient_reference`; they are not optimizer inputs. Start a real ingredient import from [examples/ingredient-catalog.template.json](examples/ingredient-catalog.template.json); validate its structure and provenance with `python -m src.ingredient_catalog_cli path/to/catalog.json --output path/to/validation.json` and review [schemas/ingredient-catalog.schema.json](schemas/ingredient-catalog.schema.json). The existing generic sample formulation remains an educational legacy example and is not represented as a species-specific diet.

## Nutrient units and analytical basis
Every formulation nutrient must declare a non-empty `unit` and a `basis` (`as_fed` or `dry_matter`). Each ingredient must declare matching `nutrient_units` and `nutrient_basis`. Unit and basis mismatches are rejected. No automatic conversion is performed; mixing dry-matter and as-fed values requires moisture data and an explicit conversion outside this version. See [docs/nutrient-units.md](docs/nutrient-units.md).

## Manufacturing scope
Receiving, grinding, batching, mixing, conditioning, pelleting, cooling, quality control, and packaging are simulated in software. The manufacturing gate requires the quantity snapshot returned by a successful QC check and compares each ingredient amount using an absolute tolerance of 1e-9 kg. The application does not control machinery or perform physical measurements.

## Reference
You, J., Ellis, J. L., Tulpan, D., & Malpass, M. C. (2024). Review: Recent advances and future technologies in poultry feed manufacturing. World's Poultry Science Journal, 80(3), 643-655. https://doi.org/10.1080/00439339.2024.2323536

The cited review provides background context. The specific implementation and sample optimization model are independent educational work and are not attributed to the article's authors.


### Ingredient intake readiness report

Run a non-invasive completeness check before catalogue conversion:

```powershell
python -m src.ingredient_data_readiness_cli .\\examples\\ingredient-data-intake.template.json --output .\\reports\\ingredient-data-readiness.json
```

This identifies missing ingredient, price, sample, laboratory and nutrient-provenance fields; separates measured from predicted/calculated nutrient entries; and highlights missing supplier/lot identity. It does not fill or alter data, and catalogue validation success is not operational approval. See [ingredient data intake](docs/ingredient-data-intake.md).


Measured nutrient evidence is now explicitly linked to its enclosing sample laboratory report through `laboratory_report_id`. Profile-aware coverage and the ingredient-data readiness report reject missing or mismatched report links; this is a traceability check, not laboratory authenticity or safety certification.


## Profile-aware laboratory intake readiness

To see exactly which laboratory nutrient results are still missing for a selected broiler or layer phase, combine the intake worksheet with a profile request using [the example request template](examples/profiled-intake-readiness.request.template.json). Run:

```powershell
python -m src.profiled_intake_readiness_cli .\\path\\to\\profiled-intake-request.json --output .\\reports\\profiled-intake-readiness.json
```

The report audits every sample against every required nutrient and distinguishes missing results, predicted/calculated values, semantic metadata mismatches, and measured results whose report ID does not match the sample's exact laboratory report. It preserves the worksheet unchanged and performs no implicit unit, analytical-basis, digestibility, or energy-system conversions. It is an evidence-gap report, not laboratory authentication, ingredient acceptance, nutritional adequacy, feed safety, Iranian legal conformity, or authorization to manufacture/feed. See [the workflow guide](docs/profiled-intake-readiness.md).


## Append-only laboratory result transcription

Once an actual laboratory report is available, manually transcribe measured results using the [laboratory transcription template](examples/laboratory-transcription.template.json) and validate/append them to a catalogue that already passes the canonical validator:

```powershell
python -m src.laboratory_transcription_cli .\\data\\ingredient-catalog.json .\\data\\lab-transcription.json --output .\\reports\\lab-transcription-receipt.json
```

The receipt contains a new `updated_catalogue` and an append summary. It requires exact ingredient, sample and laboratory report identity, validates canonical nutrient semantics and provenance, and refuses to overwrite an existing nutrient result. Both input files remain unchanged and the output path must be new. This is manual transcription only: no OCR, inferred values, unit/basis/digestibility/energy conversion, laboratory authentication, feed safety or release approval. See [the workflow guide](docs/laboratory-transcription.md) and [JSON Schema](schemas/laboratory-transcription.schema.json).
