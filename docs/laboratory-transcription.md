# Append-only laboratory result transcription

This workflow is for manually transcribing values from an actual laboratory report into an existing, validated ingredient catalogue. It does not perform PDF extraction or OCR.

## Inputs

1. A catalogue that already passes the canonical catalogue validator.
2. A transcription JSON object with:
   - operator-assigned `transcription_id`, `transcribed_by`, and timezone-aware `transcribed_at`;
   - exact `ingredient_id`, `sample_id`, and `report_id`;
   - a non-empty `results` object keyed by canonical nutrient ID.

Every result must include a finite non-negative numeric value, `result_type: measured`, analysis method, exact laboratory report ID, unit, basis, analytical form, explicit nullable digestibility and energy fields, and complete provenance.

## Run

```powershell
python -m src.laboratory_transcription_cli .\data\ingredient-catalog.json .\data\lab-transcription.json --output .\reports\lab-transcription-receipt.json
```

The output is a receipt containing `updated_catalogue`, an append summary, and deterministic SHA-256 fingerprints of the input catalogue, transcription payload, and updated catalogue. The output path must not already exist. Both input files remain unchanged.

## Safety and audit boundaries

- Ingredient, sample, and report identifiers must match exactly.
- The report ID must equal the selected sample's `analysis_report.report_id`.
- Existing nutrient IDs cannot be overwritten. Duplicate entries are rejected.
- Only measured results are accepted. Predicted/calculated values are not lab transcription.
- Nutrient ID, unit, analytical form and metadata are checked against the canonical nutrient definitions.
- No unit, as-fed/dry-matter, total/digestible, SID, ME/AMEn or other conversion is attempted.
- The operator must manually preserve the report's value and analytical semantics. No OCR or interpretation is performed.
- The receipt documents transcription, not authenticity, laboratory accreditation, sample representativeness, method suitability, truth of the value, ingredient acceptance, feed safety, Iranian legal conformity or authorization to manufacture/feed.

Keep the original report file and verify its SHA-256 separately with the laboratory-report integrity workflow. A matching hash proves byte integrity only, not authenticity or correctness.

    
## Strict JSON parsing

The CLI rejects duplicate object keys and non-standard numeric constants such as `NaN` and `Infinity` before validation. This prevents a JSON parser from silently discarding an earlier nutrient value or accepting non-standard numeric tokens. Failed input parsing never creates the output receipt.


## Exact field validation

The Python validator also rejects unknown or missing fields at the transcription, nutrient-result and provenance levels, matching the JSON Schema's closed-object policy. This catches misspelled field names rather than silently ignoring them. Nullable semantic fields such as `digestibility_method` and `energy_system` must be explicitly present.


## Content-integrity fingerprints

The receipt computes SHA-256 over deterministic JSON serialization (UTF-8, sorted object keys, compact separators). Reformatting JSON or changing object-key order does not change a fingerprint; changing a recorded value does. These hashes help detect accidental content changes and compare records, but do not prove who created a file, authenticate a laboratory or report, establish a trusted timestamp, or verify scientific truth. Preserve the original signed report and its separate file hash.


The receipt structure is specified in [the receipt JSON Schema](../schemas/laboratory-transcription-receipt.schema.json); the transcription input contract is in [the transcription JSON Schema](../schemas/laboratory-transcription.schema.json).
