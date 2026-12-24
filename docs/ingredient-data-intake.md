# Ingredient data intake (before laboratory reports are available)

This workflow is for collecting the information needed to build a validated ingredient catalogue. It is intentionally separate from the optimizer input.

## Current status

A user may not yet have laboratory certificates for corn, soybean meal, wheat, or other ingredients. That does not block software development, but it does mean the application must not claim that a real lot has been analysed or that a resulting diet is ready for use.

Use `examples/ingredient-data-intake.template.json` as a **collection worksheet in JSON form only**. It contains null placeholders and is deliberately not valid against `schemas/ingredient-catalog.schema.json`. Do not pass it to `src.profile_main`, `src.ingredient_catalog_cli`, or any production formulation command.

## Information to collect for each ingredient

### 1. Identity and inclusion bounds
- Stable `ingredient_id` and the exact display name used in formulation requests.
- Ingredient class where known (for example cereal, protein, oil, mineral, premix).
- Minimum and maximum inclusion in kilograms for the selected batch size. These are formulation/operator constraints, not universal nutritional or legal limits. Do not invent them; obtain them from a qualified nutritionist, supplier specification, or a verified applicable source.

### 2. Price evidence
- Price per kilogram, currency, quote date, provider, source/reference, and retrieval timestamp.
- Use one currency and one price basis across all ingredients in a single optimization.
- The catalogue schema requires a three-letter ISO currency code. If a quote is in toman, preserve that original unit and quote in the source reference and convert explicitly to IRR for the numeric field (1 toman = 10 rials). Do not mix toman and rial values.
- Prices from the legacy educational `data/ingredients.json` are illustrative and must not be treated as current Iranian market prices.

### 3. Sample and laboratory evidence
- Sample ID, sampling date, moisture fraction, laboratory name, report ID, report date, and report reference.
- Record supplier and lot ID when available.
- For each nutrient result, preserve the exact nutrient identifier expected by the application's requirement profile, numeric value, unit, analytical method, result type, analytical form, basis (`as_fed` or `dry_matter`), and source.
- For energy, explicitly distinguish the energy system (for example ME or AMEn). For amino acids, distinguish total from SID. For phosphorus, distinguish total, available, and digestible forms. Never infer one from another.
- Do not convert dry-matter values to as-fed, infer missing nutrients, or silently select the newest sample. The formulation pipeline requires explicit sample selection and preserves analytical metadata.

## When no laboratory certificate exists

Do not create a fake sample, laboratory name, report ID, sample date, or measured nutrient result. Instead:
1. Keep the ingredient in the intake worksheet while gathering supplier and price information.
2. Find an appropriate published reference dataset for a separate, clearly labelled research/demo workflow, if that workflow is explicitly enabled.
3. Keep literature/reference values distinct from measured lot results. A literature value is not a laboratory analysis of the user's ingredient lot.
4. For an operational formulation, obtain representative sampling and a suitable laboratory report before treating the selected ingredient data as measured lot data.

## Validation boundary

The validated catalogue in `schemas/ingredient-catalog.schema.json` requires complete ingredient price provenance and at least one complete sample with nutrient analyses. The validator checks structure and metadata; it does not certify analytical accuracy, safety, Iranian legal compliance, or suitability for birds.

The next stage after completing the worksheet is to transform verified records into `data/ingredient_catalog.json`, validate it, and create a complete formulation request with explicit `sample_selection`. Until then, the intake worksheet is not runnable.


## Convert a completed worksheet

After entering only real, documented supplier, price, sample, laboratory and quality data, convert the worksheet to the validated operational catalogue:

```powershell
python -m src.ingredient_data_intake_cli .\examples\ingredient-data-intake.completed.json --output .\data\ingredient_catalog.json
python -m src.ingredient_catalog_cli .\data\ingredient_catalog.json --output .\reports\ingredient-catalog-validation.json
```

The converter removes worksheet-only metadata and runs the same strict catalogue validator used by the application. It does not fill nulls, invent report IDs, create laboratory results, infer ingredient values, or convert nutrient units/bases. The output is written only if the completed worksheet passes validation. A valid catalogue is still not automatically operational: use explicit sample selection and the controlled operational pilot gates described in [operational mode](operational-mode.md).
