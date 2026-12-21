# Nutrient requirement data contract

## Scope

`src/nutrient_requirements.py` provides a validated representation of poultry nutrient requirements. It deliberately contains no numeric Ross or Hy-Line nutrient specifications yet. The sample values used in tests are synthetic and exist only to test unit handling.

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

This module does not yet change the LP optimizer or independent quality-control module. The next step is to map validated concentration requirements into the existing optimizer contract and to keep daily-intake requirements outside that contract until an explicit feed-intake conversion has been completed.


## Profile-scoped optimizer adapter

`build_optimizer_constraints(requirements, profile_id=..., phase_id=...)` is the boundary between the typed requirement model and the existing generic LP contract.

Every item in a requirement set must:
- carry the exact selected `profile_id` and `phase_id`;
- resolve to a phase that exists inside that profile;
- have a unique semantic `nutrient_id`;
- be a validated `diet_concentration` requirement.

The adapter returns a dictionary keyed by semantic nutrient ID. Each value contains the optimizer's `min`, `max`, `unit`, and `basis` fields, plus analytical identity and source provenance. The existing optimizer and independent QC can ignore the additional metadata while still validating the numeric constraint.

Daily-intake requirements are deliberately rejected by this adapter. They must first pass through `convert_daily_intake_to_concentration` with an explicit feed-intake value, unit, and basis. The adapter does not create ingredient nutrient analyses or automatically connect any reference values to the LP. Ingredient matrices must use the same semantic nutrient IDs, analytical forms, units, and basis before a species-specific optimization can safely run.
