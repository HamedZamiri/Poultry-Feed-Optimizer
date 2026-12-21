# Poultry-Feed-Optimizer

Least-cost poultry feed formulation and manufacturing workflow simulation using linear programming.

## Features
- Least-cost formulation using SciPy's HiGHS linear programming solver.
- Extensible nutrient minimum and maximum constraints.
- Independent, source-attributed broiler and layer profile catalogue with species-specific phase selection and validation.
- Source-backed Ross and Hy-Line nutrient reference catalogue, including SID identity, daily layer intake, age-banded calcium/phosphorus, and explicit safeguards for unspecified analytical basis.
- Ingredient inclusion bounds and fixed batch mass.
- Traceable ingredient sample ingestion with laboratory report IDs, analysis dates, nutrient-specific methods, result origin, and a JSON Schema template.
- Separate, report-linked ingredient safety/quality indicators (mycotoxins, soybean heat-processing markers, and lipid quality) with exact-unit and ingredient-class validation; indicators never enter the LP matrix.
- Lot-level traceability dossiers linking supplier, receipt, sample, laboratory report, analytical results, accreditation evidence and timezone-aware chain-of-custody events; dossier validation never certifies safety or feeds the LP.
- Operator-configurable receipt reviews for delivery documents, explicitly required laboratory indicators and physical inspection evidence, with audit trails and hold flags; no default legal checklist or automatic lot release.
- Separate auditable human lot dispositions (accepted for use, rejected, or hold) linked to exact lot/sample/receipt identities, decision maker, authority reference, timestamp, rationale, and evidence references; authorization is not independently authenticated and software never authorizes release.
- Lot-level book inventory event ledger for receipt, human disposition and production issue; quarantines stock on receipt, blocks held/rejected/expired lots and over-issues, and derives balances rather than trusting manually entered stock totals.
- Iran-first regulatory source register and a jurisdiction-aware compliance engine that activates only rules verified against current official primary texts; unverified limits remain inactive and report as not assessed.
- Separate literature-source registry and regional/product-specific ingredient composition statistics with mean, SD, min/max and sample counts; literature values cannot masquerade as supplier-lot laboratory analyses.
- Strict input validation: NaN, Infinity, booleans, strings and missing values are rejected with explicit errors.
- Independent quality-control recalculation (batch weight, ingredient bounds, nutrients, cost) that does not reuse optimizer code or trust its output.
- Nine-stage software manufacturing simulation: starts only after a successful QC, requires the exact QC-approved ingredient quantities, rejects invalid quantities, and stops at the first failing stage.
- Automated tests with pytest and a GitHub Actions workflow (`.github/workflows/tests.yml`) that runs them on every push and pull request.

## Requirements
Python 3.10+ and the dependencies in requirements.txt.

## Run
Install dependencies with: python -m pip install -r requirements.txt
Run the legacy educational demo with: `python -m src.main`
Run an integrated species-aware formulation from a JSON request with: `python -m src.profile_main path/to/request.json --output path/to/report.json` (omit `requirements` to load source-backed phase requirements; supply `feed_intake` for layer daily-intake data and `allow_provisional_reference_basis: true` to acknowledge the provisional Ross basis; optionally set `require_lot_dossiers: true` and provide `lot_dossiers` to block optimization unless every selected sample matches a validated lot dossier; for the stricter receipt gate, set `require_lot_intake_reviews: true` and provide `lot_intake_reviews` entries containing each dossier plus its operator-configured intake checklist, so any selected lot on hold or with an unconfigured checklist blocks optimization; add `require_lot_dispositions: true` and a human `disposition` record to every entry to require explicit `accepted_for_use` before optimization; optionally set `require_inventory_availability: true`, supply `inventory_ledger` and `inventory_as_of_date` to cap each selected ingredient's maximum inclusion at the remaining book stock for its exact lot/sample)
Validate an ingredient-lot dossier with: `python -m src.ingredient_lot_cli path/to/lot-dossier.json --output path/to/lot-review.json` (a valid report remains `not_assessed` for safety and requires human review).
Validate ingredient-lot dossiers against catalogue samples with: `python -m src.ingredient_catalog_lot_cli path/to/ingredient-catalog.json path/to/lot-dossiers.json --output path/to/catalog-lot-links.json` (this opt-in identity/provenance check does not assess safety or release lots).
Review lot receipt evidence with: `python -m src.ingredient_intake_cli path/to/lot-dossier.json path/to/intake-checklist.json --output path/to/intake-review.json`. A complete checklist is still not a lot-release decision. Record and validate a human lot disposition with: `python -m src.ingredient_disposition_cli path/to/lot-dossier.json path/to/intake-checklist.json path/to/lot-disposition.json --output path/to/disposition-report.json`. Human acceptance is recorded separately and does not authorize software release or certify safety. Evaluate the inventory ledger with: `python -m src.ingredient_inventory_cli path/to/inventory-ledger.json --as-of YYYY-MM-DD --output path/to/inventory-report.json`. Receipts remain quarantined until a structurally valid human acceptance event; issues are blocked for held, rejected, expired, or insufficient stock.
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
