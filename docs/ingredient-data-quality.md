# Ingredient data and quality-control workflow

## Design rule

The catalogue stores two different kinds of information:

1. **Reference composition**: literature or published table values, useful for screening, plausibility checks and identifying missing analyses.
2. **Lot-specific analytical sample**: a supplier/lot sample with laboratory report identity, analysis date, nutrient-specific method and result origin. Only this explicitly selected sample can enter the current optimizer pipeline.

Reference values must never be silently copied into a laboratory sample or passed into the optimizer as if measured.

## Catalogue structure

- `schemas/ingredient-catalog.schema.json`: JSON Schema for the runtime catalogue.
- `examples/ingredient-catalog.template.json`: intentionally empty starter template. It is not a valid optimization input until real ingredient and sample records are supplied.
- `data/ingredient_reference_sources.json`: source registry and applicability cautions. It deliberately contains no universal nutrient concentrations.
- `src/ingredient_catalog.py`: validates catalogue identity, sample identity, sample dates, moisture, laboratory report metadata, prices and explicit sample selection.
- `src/ingredient_matrix.py`: validates every nutrient result against the selected phase requirement, including semantic nutrient ID, unit, analytical basis, analytical form, digestibility method and energy system.

## Required sample provenance

Every sample must include:
- unique `sample_id`, `sampled_at`, `laboratory`, supplier and lot when known;
- measured moisture fraction, expressed as a fraction from 0 to less than 1;
- `analysis_report.report_id`, `analysis_date`, and `report_reference`;
- for every nutrient result, `analysis_method`, `result_type`, and source provenance. Result types are `measured`, `predicted`, or `calculated`; literature values cannot be submitted as sample analyses.

Allowed `result_type` values:
- `measured`: directly measured by the stated method;
- `predicted`: model or NIR prediction;
- `calculated`: derived from other measurements or a documented equation;
Published literature values belong in the reference-source registry, not in a lot sample. The current matrix rejects literature-reference results as optimization inputs.

Do not label a result measured if it is estimated from crude protein or inferred from a table. Record the actual method and report reference. SID values require an appropriate digestibility dataset or a defensible, documented prediction method; a routine proximate analysis does not itself measure SID.

## Nutrient coverage

For the selected phase, each ingredient currently needs the exact set of nutrient IDs used by the formulation. Missing nutrients are not filled with zero, a generic average, or an assumed conversion. The matrix rejects missing and extra IDs, incompatible units/bases/forms, and mismatched digestibility or energy systems.

## Reference sources currently registered

- Feedipedia maize grain: the page includes distinct maize datasets, including high-oil maize. Match the exact commodity before using any table.
- Feedipedia soybean meal: processing and heat treatment affect nutrient availability; distinguish product classes.
- Purdue Extension AS-585-W: background on variation in ingredient nutrient content and amino-acid availability.
- Feedstuffs 2024 ingredient analysis table: a secondary reference table, not a lot-specific laboratory certificate.

These sources are a reading and traceability registry, not a pre-populated nutrient matrix. No numeric ingredient values have been imported as universal defaults.

## Price provenance

Prices are dated separately from sample analyses. Each ingredient price requires currency, effective date, provider/reference and retrieval timestamp. A formulation cannot mix currencies without an explicit exchange-rate workflow. The objective currently covers ingredient cost only, not freight, storage, processing or manufacturing overhead.

## Operational rule before a real formulation

Use a current certificate of analysis for each actual supplier lot, verify product identity and processing class, and select exactly one sample ID per ingredient. Review moisture, analytical methods, sample age, lot identity, and whether predicted/calculated results are suitable for the selected requirement. A nutritionist should review any missing digestibility or energy data before the formulation is treated as production-ready.


## Literature composition reference profiles

`data/ingredient_reference_composition.json` contains literature-derived statistical profiles for:
- Maize grain, Europe.
- Maize grain, North Africa and Middle East.
- Soybean meal type 48.
- Soybean meal high-protein type 50.
- Soybean meal low-protein type 44–46.

Each nutrient metric retains mean, standard deviation (when available), minimum, maximum, sample count, unit, analytical basis and whether the source marks the value as equation-derived. Product classes and geographic tables are separate profiles and must not be merged.

`src/ingredient_reference.py` provides:
- `load_reference_catalog()`
- `list_reference_profiles()`
- `get_reference_profile(profile_id)`
- `compare_sample_to_reference(profile_id, analyses)`

The comparison reports values within or outside the published range and marks unit/basis mismatches as not comparable. It does not convert values, reject a laboratory sample, or pass literature values to the optimizer. An out-of-range value is a prompt for review of identity, method, sampling, processing or regional applicability—not proof that the sample is invalid.

Important distinctions:
- Maize AMEn values in the European table have very small sample counts and are marked equation-derived; they are weak screening references.
- The Middle East maize table does not supply a poultry AMEn value.
- Soybean meal amino-acid tables report total composition as g/16 g nitrogen, not as g/kg ingredient and not as SID.
- Gross energy is not metabolizable energy.
- Total phosphorus is not available or digestible phosphorus.


## Validate a catalogue before use

Run the structural and sample-provenance validator:

```powershell
python -m src.ingredient_catalog_cli .\data\my-ingredient-catalog.json --output .\reports\ingredient-validation.json
```

The command validates catalogue identity, prices, laboratory report metadata, nutrient-specific methods, result origin, units, bases, analytical forms and source provenance. It reports ingredient/sample/analysis counts and exits with code 1 on invalid input. A valid report is not a feed-safety certificate and does not prove that the nutrient results are biologically accurate.


## Lot quality and safety indicators

See [ingredient-quality-indicators.md](ingredient-quality-indicators.md) for the separate, report-linked indicator registry, exact-unit validation, mycotoxin/soy-processing/lipid-quality coverage, and the rule that these results are never passed into the optimizer. The catalogue validator includes indicator counts and review warnings in its JSON report.
