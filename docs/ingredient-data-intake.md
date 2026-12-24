# Ingredient data intake (before laboratory reports are available)

This workflow is for collecting the information needed to build a validated ingredient catalogue. It is intentionally separate from the optimizer input.

## Current status

A user may not yet have laboratory certificates for corn, soybean meal, wheat, or other ingredients. That does not block software development, but it does mean the application must not claim that a real lot has been analysed or that a resulting diet is ready for use.

Use `examples/ingredient-data-intake.template.json` as a **collection worksheet in JSON form only**. It contains null placeholders and is deliberately not valid against `schemas/ingredient-catalog.schema.json`. Do not pass it to `src.profile_main`, `src.ingredient_catalog_cli`, or any production formulation command.

## Information to collect for each ingredient

### 1. Identity and inclusion bounds
- Stable `ingredient_id` and the exact display name used in formulation requests.
- Ingredient class where known. For quality-indicator applicability checks, use the registry's exact class identifiers (for example `cereal_grain`, `cereal_byproduct`, `soybean_meal`, `full_fat_soy`, `added_fat_oil`, `oilseed_meal`, `protein_meal`, or `other`); generic labels such as `cereal` or `protein` do not match those registered identifiers. Choose the closest scientifically correct class for the actual ingredient rather than guessing.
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


## Supplier quotation history (optional, versioned)

The catalogue retains the existing active-price fields for backward compatibility. To keep multiple supplier quotations for one ingredient, an ingredient may additionally include a non-empty `price_history` array. Each entry must have a unique, operator-assigned `quote_id`, `price_per_kg`, `price_currency`, `price_as_of`, and complete `price_source` provenance (`provider`, `reference`, `retrieved_at`).

When `price_history` is present, `selected_price_id` is mandatory and must identify exactly one entry. The existing active fields (`price_per_kg`, `price_currency`, `price_as_of`, and `price_source`) must exactly match that selected entry. This deliberate duplication keeps older consumers compatible while preventing the optimizer from silently choosing a quote or using a different quote than the one the operator marked active.

To activate a different quotation:
1. Add the new quote as a new history entry with its original source and date.
2. Keep previous entries; do not overwrite or delete historical quotes as part of normal updates.
3. Set `selected_price_id` to the intended quote.
4. Copy that selected quote's exact amount, currency, date, and source into the existing active-price fields.
5. Re-run catalogue validation and inspect the resulting quote count and active quote ID.

The software validates the structure and active-entry consistency; it cannot technically prevent a person with file-edit access from deleting or rewriting history. Keep controlled backups/version control and restrict write access for audit-grade retention. The operational freshness gate evaluates only the explicitly selected active quote; it does not automatically pick the newest quote. No currency conversion or toman/rial conversion is performed by this history feature.


## Safely adding supplier quotations

For a repeatable update, use the blank worksheet `examples/supplier-price-quote.template.json`. Replace its placeholders only with a real quotation and operator-assigned `quote_id`. The update utility creates a new catalogue file and refuses to overwrite an existing output:

```powershell
python -m src.supplier_price_cli .\data\ingredient-catalog.json .\data\quotes\corn-quote.json --output .\data\ingredient-catalog.updated.json --ingredient-id corn --legacy-quote-id corn-quote-before-history
```

The first time history is initialized for an ingredient, `--legacy-quote-id` is required so the currently active price is retained as a named history entry rather than silently discarded. Choose that identifier from your own controlled record system; the software does not generate a supplier quote ID.

By default, the new quotation is appended but the optimizer continues using the previously active price. To change the optimizer's price explicitly, add `--activate`:

```powershell
python -m src.supplier_price_cli .\data\ingredient-catalog.json .\data\quotes\corn-quote.json --output .\data\ingredient-catalog.with-new-active-price.json --ingredient-id corn --legacy-quote-id corn-quote-before-history --activate
```

For an ingredient that already has `price_history`, omit `--legacy-quote-id`; the utility preserves the current selection unless `--activate` is supplied. The utility validates the complete resulting catalogue before writing. It does not convert currency, calculate prices, invent identifiers, or modify the source catalogue.


To activate a quotation that was previously retained as historical, select its exact `quote_id` without supplying another quote file:

```powershell
python -m src.supplier_price_cli .\data\ingredient-catalog.json --output .\data\ingredient-catalog.quote-selected.json --ingredient-id corn --select-quote-id corn-quote-2026-12
```

This operation copies the selected historical quote's exact amount, currency, date, and source into the active-price fields. It does not delete, reorder, or edit the quotation history. The new catalogue is validated before it is written.


## Laboratory report file integrity (SHA-256)

For a received laboratory report, the dossier can optionally record a cryptographic file fingerprint under `laboratory_report.document_integrity`. This is useful for detecting accidental file replacement or modification after the fingerprint was recorded. It is an integrity control, **not proof that the report was issued by the named laboratory**.

On Windows, calculate the fingerprint and exact file size from the original report file:

```powershell
$report = "E:\\QA\\Reports\\LAB-001.pdf"
Get-FileHash -LiteralPath $report -Algorithm SHA256
(Get-Item -LiteralPath $report).Length
```

Record the returned 64-character SHA-256 digest and byte size in the dossier, together with the original filename, timezone-aware capture timestamp, and the person who recorded the fingerprint:

```json
{
  "document_integrity": {
    "sha256": "[64-character SHA-256 from Get-FileHash]",
    "byte_size": 123456,
    "original_filename": "LAB-001.pdf",
    "captured_at": "2026-12-24T10:00:00+03:30",
    "captured_by": "[operator/reviewer identifier]"
  }
}
```

The example values above are placeholders, not evidence. Replace them only with values obtained from the actual file and the responsible operator. Then verify the dossier against the exact local file:

```powershell
python -m src.ingredient_lot_cli .\\data\\lots\\corn-lot.json --report-file "E:\\QA\\Reports\\LAB-001.pdf" --output .\\reports\\corn-lot-integrity-check.json
```

The verifier streams the file, checks both SHA-256 and byte size, and fails if either differs. A normal dossier validation without `--report-file` reports a recorded digest as `digest_recorded_not_verified`; it does not pretend the file was checked. The verifier does not parse PDF contents, validate a digital signature, contact the laboratory, or independently verify accreditation. For stronger authenticity, obtain the report directly from the issuing laboratory through a trusted channel and independently verify any digital signature/accreditation with its issuing authority. Never interpret a matching hash as safety, regulatory conformity, or release approval.


## Cross-checking catalogue and received-lot evidence

The catalogue sample and its lot dossier are separate records and must be linked by the exact ingredient, sample, lot, supplier, laboratory and report identity. When a report fingerprint is recorded in both records, the linker now requires the SHA-256 digest and byte size to match. A fingerprint recorded in only one record is surfaced as one-sided metadata; it is not treated as independently verified.

If a quality indicator (for example, a registered mycotoxin or processing-quality metric) appears in both the catalogue sample and the dossier, all overlapping fields must agree: value, unit, analytical method, result type, test date and report ID. A mismatch blocks the link rather than silently choosing one value. Indicators present in only one record are explicitly listed in the report so that an operator can reconcile incomplete data. This cross-check does not compare the separate nutrient-analysis matrix with the quality-indicator dossier, does not convert units or analytical bases, and does not create missing results.

Run the linker as before:

```powershell
python -m src.ingredient_catalog_lot_cli .\\data\\ingredient-catalog.json .\\data\\lot-dossiers.json --output .\\reports\\catalog-lot-links.json
```

Review `quality_indicator_alignment` and `document_fingerprint_cross_record_status` for every link. These fields describe record consistency only. They do not authenticate the issuing laboratory, validate the truth of reported measurements, establish Iranian legal compliance, assess feed safety, or authorize lot release.


## Intake worksheet readiness report

Before trying to convert a collection worksheet into a validated catalogue, generate a non-invasive completeness report:

```powershell
python -m src.ingredient_data_readiness_cli .\\examples\\ingredient-data-intake.template.json --output .\\reports\\ingredient-data-readiness.json
```

The report lists missing fields per ingredient and per sample, counts measured/predicted/calculated nutrient entries separately, reports whether supplier and lot identity are present for operational traceability, and attempts the current catalogue validator only when the required worksheet fields are populated. It refuses to overwrite an existing report. It never edits the worksheet, fills placeholders, generates sample or report IDs, infers nutrient results, converts units, or supplies prices.

A successful catalogue validation means only that the data passed the current catalogue validator. It does not mean that the nutrient panel covers the selected broiler/layer phase, that laboratory results are authentic or accurate, that quality-indicator coverage is adequate, or that the formula is ready for operational use. The report explicitly leaves Iranian regulatory assessment, lot dossier/intake/disposition, physical inventory, freshness controls and qualified technical review as separate prerequisites. Quality-indicator panel scope must be decided by qualified QA for each ingredient and intended use; this tool does not invent a universal required panel or numeric acceptance limits.


### Linking each measured nutrient to its laboratory report

For every nutrient analysis with `result_type: "measured"`, include `laboratory_report_id` and set it to the exact `analysis_report.report_id` of the enclosing sample. This prevents a measured value from being counted as operational evidence merely because the sample has a report attached; the individual nutrient result must point to that same report. The catalogue validator, intake readiness report, and profile-aware coverage audit all check this link. Predicted and calculated records may omit this field and remain supplementary only.
