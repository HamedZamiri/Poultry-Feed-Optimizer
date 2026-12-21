# Nutrient requirement data contract

## Scope

`src/nutrient_requirements.py` provides a validated representation of poultry nutrient requirements. Source-transcribed Ross and Hy-Line reference data are stored separately in `data/nutrient_requirements.json` and loaded through `src/reference_requirements.py`. Synthetic test values remain separate from the reference catalogue.

## Semantic nutrient IDs

The ID carries the analytical meaning. Examples:
- `crude_protein`: crude protein.
- `lysine_total` and `lysine_sid`: total lysine and standardized-ileal-digestible lysine are different constraints.
- `calcium_total`, `phosphorus_available`, and `phosphorus_digestible`: distinct mineral measures.
- `metabolizable_energy_me` and `metabolizable_energy_amen`: distinct energy systems.

The model validates analytical form and requires `digestibility_method: SID` for SID amino-acid IDs. Energy IDs require an explicit `energy_system`.

## Measurement basis and units

Every requirement declares `measurement_basis`:
- `diet_concentration`: `basis` is `as_fed` or `dry_matter`. Supported mass units are fraction, g/kg and mg/kg; energy units are kcal/kg and MJ/kg.
- `daily_intake_per_bird`: `basis` is `per_bird_per_day`. Supported mass units are g/bird/day and mg/bird/day; energy units are kcal/bird/day and MJ/bird/day.

No conversion between total, digestible, available, SID, ME, or AMEn is performed.

## Layer daily-intake conversion

`convert_daily_intake_to_concentration` divides the daily nutrient amount by a caller-supplied feed intake per bird per day. Feed intake must include its value, unit (g/bird/day or kg/bird/day), and analytical basis (as-fed or dry matter). The output carries that basis forward and records the exact feed-intake assumption used.

For example, a synthetic requirement of 800 mg/bird/day at an explicitly supplied 110 g feed/bird/day becomes 7,272.727 mg/kg feed. This is a unit-conversion example, not a Hy-Line recommendation. No default feed intake is assumed.

## Source provenance

Each requirement must include publisher, document title, edition, page/table, HTTPS URL, and ISO retrieval date. The requirement model preserves this metadata through conversion. The reference profile's citation is not silently substituted for requirement-level source provenance.

## Integration boundary

Validated concentration requirements are mapped to the generic LP through `build_optimizer_constraints`. Daily-intake requirements are converted only when an explicit feed-intake value, unit, and basis are provided. The integrated `src/formulation_pipeline.py` can load reference requirements by exact profile and phase, convert layer daily intakes, and connect them to the ingredient matrix, optimizer, independent QC, and manufacturing simulation.


## Profile-scoped optimizer adapter

`build_optimizer_constraints(requirements, profile_id=..., phase_id=...)` is the boundary between the typed requirement model and the existing generic LP contract.

Every item in a requirement set must:
- carry the exact selected `profile_id` and `phase_id`;
- resolve to a phase that exists inside that profile;
- have a unique semantic `nutrient_id`;
- be a validated `diet_concentration` requirement.

The adapter returns a dictionary keyed by semantic nutrient ID. Each value contains the optimizer's `min`, `max`, `unit`, and `basis` fields, plus analytical identity and source provenance. The existing optimizer and independent QC can ignore the additional metadata while still validating the numeric constraint.

Daily-intake requirements are deliberately rejected by this adapter. They must first pass through `convert_daily_intake_to_concentration` with an explicit feed-intake value, unit, and basis. The adapter does not create ingredient nutrient analyses. The reference loader supplies source-attributed requirements to the integrated pipeline, but ingredient matrices must still use the same semantic nutrient IDs, analytical forms, units, and basis before a species-specific optimization can safely run.


## Ingredient nutrient analysis matrix

The module `src/ingredient_matrix.py` defines a source-attributed ingredient analysis contract. Each ingredient stores `nutrient_analyses`, keyed by semantic nutrient ID (for example `lysine_sid` or `metabolizable_energy_amen`). Each analysis stores its numeric `value`, `unit`, analytical `basis`, `analytical_form`, any applicable digestibility method or energy system, and its own source provenance.

`validate_ingredient_matrix(ingredients, requirements)` rejects missing or extra nutrient IDs, mismatched units or analytical meaning, invalid values, duplicate ingredient names, and missing/invalid provenance. It does not infer digestible values from total amino-acid values, available phosphorus from total phosphorus, or one energy system from another.

`prepare_optimizer_inputs(ingredients, requirements)` is a guarded adapter to the existing generic LP input format. It preserves semantic nutrient IDs as optimizer keys and carries the matching unit and basis metadata. The current optimizer contract supports one analytical basis per formulation, so mixed as-fed and dry-matter requirements are rejected rather than silently combined. The adapter does not invent ingredient composition values and no species-specific feed optimization is enabled until suitable analysis data and source references are supplied.

Illustrative data shape (not a composition recommendation):

```json
{
  "name": "Example ingredient",
  "price_per_kg": 0.30,
  "nutrient_analyses": {
    "lysine_sid": {
      "value": 2.1,
      "unit": "g/kg",
      "basis": "as_fed",
      "analytical_form": "digestible",
      "digestibility_method": "SID",
      "source": {
        "publisher": "Laboratory or authoritative database",
        "document_title": "Actual analysis report",
        "edition": "Actual edition/date",
        "page_or_table": "Actual page/table",
        "url": "https://example.org/report.pdf",
        "retrieved_date": "2026-12-21"
      }
    }
  }
}
```


## Versioned ingredient catalogue and sample selection

`src/ingredient_catalog.py` provides a versioned catalogue contract for ingredient identity, current price, inclusion bounds, and multiple analytical samples per ingredient. Each sample records its own sample ID, sampling date, moisture fraction, laboratory, optional supplier and lot ID, and nutrient analysis records. Price currency is explicit; price-source metadata can be retained alongside the ingredient.

Use `validate_catalog(catalog)` to validate catalogue structure, then `build_selected_ingredient_matrix(catalog, sample_selection, requirements)` to select exactly one named sample for every ingredient and validate its nutrient analyses against the selected requirement map. The caller must choose sample IDs explicitly. The code never silently selects the newest sample, substitutes missing nutrient values, or converts dry matter to as-fed using moisture data. Moisture is retained as metadata for a future explicit conversion step, not applied automatically.

This supports different lab results and supplier lots without overwriting history. The selected sample metadata is returned separately so the final formulation report can identify which sample and lot supported each ingredient analysis. No real ingredient composition or market price values are bundled as recommendations.


Ingredient prices are also traceable: each ingredient must include a three-letter currency code, `price_as_of` date, and `price_source` with provider, reference, and retrieval timestamp. A selected formulation cannot combine prices in different currencies. Currency conversion is intentionally outside this module; normalize prices to one currency with an explicit, dated exchange-rate source before optimization.


## Source-backed reference catalogue

`data/nutrient_requirements.json` contains:
- Ross Table 2 (2022) reference constraints for Starter, Grower, Finisher 1, and Finisher 2. SID amino acids, ME, total calcium, available phosphorus, electrolytes, magnesium, choline, and linoleic acid are kept as distinct semantic requirements. Crude-protein values are stored as informational typical values only, not optimizer constraints, in line with Aviagen's footnote.
- Hy-Line Brown (December 2025) daily nutrient-intake recommendations for Peaking and Layer 2–5 under the guide's Economical Performance section. The reference set includes ME ranges, SID amino-acid minimums, sodium, chloride, linoleic acid, and choline. Crude protein is retained as a typical informational value only.
- Hy-Line age-banded calcium, available phosphorus, and digestible phosphorus daily intakes for weeks 18–33, 34–48, 49–62, 63–76, and 77+.

Use `get_reference_requirements(profile_id, phase_id)` to load phase requirements. Layer production groups are daily intakes and must be converted using explicit flock feed intake. Use `get_age_based_reference_requirements(profile_id, phase_id, age_weeks)` to add the appropriate calcium/phosphorus group.

**Ross basis safeguard:** Aviagen specifies ME and SID methodology, but Table 2 does not explicitly label the dietary analytical basis as as-fed or dry matter. Its entries are marked `basis_status: provisional`. The loader refuses to return them unless `allow_provisional_basis=True` is explicitly supplied. This is an explicit acknowledgement of the provisional as-fed interpretation, not a claim that the source states it. Confirm the basis before real formulation use.

**Hy-Line phase bands:** The December 2025 Economical Performance guide gives Layer 3 as 91–88%, Layer 4 as 87–83%, and Layer 5 as below 83%. The profile phase catalogue matches these printed bands. The source presents integer percentage bands; gaps between bands are not silently interpolated.

The reference catalogue is not a universal prescription. It is specific to the named commercial line and cited guide edition, and local conditions, ingredient matrix, feed intake, management, and regulations still require review.


The Hy-Line layer profile also includes rearing concentration groups for Starter 1, Starter 2, Grower, Developer, and Pre-Lay (page 13). SID amino acids are used rather than the parallel total-amino-acid column because the guide says total amino-acid recommendations are appropriate only for corn/soybean-meal diets; SID recommendations should be followed when other ingredients are used. Crude-protein values are reference-only typical values, not LP constraints. These rearing concentration values are marked provisional for the same source-basis ambiguity as the Ross table and are not returned by the loader without explicit acknowledgement.

The Pre-Lay phase has an additional selection gate: at least 15 weeks of age and before the first egg. The phase observation must explicitly provide both `age_weeks` and `first_egg_occurred`.
