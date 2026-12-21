# Ingredient quality and safety indicators

## Scope and separation

Sample-level quality indicators are stored separately from nutrient analyses. They are never mapped into the ingredient matrix or LP optimizer. This layer records traceable laboratory evidence and review warnings; it does not certify feed safety, release a lot, or make an automatic pass/fail decision.

Each result records:
- registered `metric_id` and exact unit;
- numeric result, analytical method and result origin (`measured`, `predicted`, or `calculated`);
- test date and the laboratory report ID matching the sample's `analysis_report.report_id`.

The ingredient may optionally declare `ingredient_class` so the validator can check whether an indicator is applicable. Supported classes include `cereal_grain`, `cereal_byproduct`, `soybean_meal`, `full_fat_soy`, `added_fat_oil`, `oilseed_meal`, `protein_meal`, and `other`.

## Registered indicator families

- Mycotoxins: aflatoxin B1, DON, zearalenone, ochratoxin A, fumonisins B1+B2, and T-2+HT-2.
- Soy processing: urease activity, KOH protein solubility, PDI, and trypsin-inhibitor activity.
- Lipid quality/oxidation: peroxide value, free fatty acids, and acid value.

The registry `data/quality_indicator_definitions.json` defines identifiers, units, applicability and interpretation notes. It deliberately contains no universal legal thresholds. Do not compare unlike units or methods, and do not infer a combined toxin result unless the laboratory report explicitly defines the sum.

## Interpretation cautions

University of Georgia poultry extension notes that urease is an indirect marker that is useful for detecting underprocessing but is less reliable for detecting overprocessing; KOH protein solubility and PDI provide complementary information. These indicators should be interpreted together and with the exact processing method/product class, not as isolated universal pass/fail cut-offs.

For lipid oxidation, peroxide value is a primary oxidation indicator but a single peroxide value may not describe the full oxidation state; secondary oxidation indicators can add information. Free-fatty-acid percentage and acid value are distinct metrics and are not silently converted.

For mycotoxins, simultaneous multi-toxin testing is useful because co-occurrence can occur. The current EU Commission Recommendation (EU) 2026/1801 replaces earlier guidance recommendations for DON, zearalenone, ochratoxin A, T-2/HT-2 and fumonisins. Legal maxima and guidance values differ by analyte, feed material, complete feed, animal category and jurisdiction. Aflatoxin B1 also has a separate EU feed-law framework. Therefore this software stores test results but does not embed jurisdiction-free thresholds; a future compliance layer must be explicitly configured against a dated legal source and material/species scope.

## Validation behavior

`src/ingredient_quality.py` validates exact units, finite non-negative values, method, result type, test date, report linkage, duplicate metrics and optional ingredient-class applicability. It does not convert units, create missing results, or block optimization solely because no indicator panel is present. Instead it emits a clear review warning. Absence of a result is never interpreted as a zero concentration or proof of safety.

Run the catalogue validator as before:

```powershell
python -m src.ingredient_catalog_cli .\\data\\my-ingredient-catalog.json --output .\\reports\\ingredient-validation.json
```
