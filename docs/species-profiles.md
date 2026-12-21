# Independent species nutrition profiles

## Purpose

The application supports separate, selectable nutrition profiles for broilers and commercial laying hens. A profile is not interchangeable with another species profile. Every optimized formulation must be associated with exactly one species, genetic line/reference, production system, and feeding phase.

The current sample formulation in `data/formulation.json` remains an educational legacy example. It is not silently relabelled as a broiler or layer diet. Species profiles and nutrient requirements remain separate domain data, connected to the generic optimizer through the validated formulation pipeline.

## Initial reference profiles

These are documented starting references, not universal requirements:

| Profile ID | Bird / reference | System | Target scope |
|---|---|---|---|
| `broiler_ross_as_hatched_2_0_3_5kg` | Ross as-hatched broiler | Meat production | Target live weight 2.0–3.5 kg |
| `layer_hyline_brown_conventional_2025` | Hy-Line Brown commercial layer | Conventional layer | Rearing and production; economical-performance tables |

The Ross reference is the 2022 Ross Broiler Nutrition Specifications, Table 2. Its feeding phases are Starter (0–10 days), Grower (11–24 days), Finisher 1 (25–39 days), and Finisher 2 (40 days to market). It specifies metabolizable energy, digestible amino acids, total calcium, and available phosphorus. The guide explains that digestible amino-acid specifications are based on standardized ileal digestibility (SID). Crude-protein values are described as typical achievable levels, not requirements in themselves. The guide explicitly says that adjustments may be needed for local conditions and market requirements.

The layer reference is the December 2025 Hy-Line Brown Commercial Layers Performance Guide for conventional systems. Rearing phases are Starter 1, Starter 2, Grower, Developer, and Pre-Lay. The guide recommends changing rearing diets according to target body weight, not age alone. Production phases are Peaking, Layer 2, Layer 3, Layer 4, and Layer 5, with transitions based on flock egg-production level. The executable profile bands follow the guide's Economical Performance values: Layer 3 91–88%, Layer 4 87–83%, and Layer 5 below 83%. The guide provides production nutrient requirements as daily intakes per bird as well as dietary concentration tables.

## Important modelling difference: concentration vs daily intake

Broiler phase tables primarily specify dietary nutrient concentration (for example, percent of feed or kcal/kg).

Layer production recommendations include daily nutrient intake per bird (for example, mg digestible lysine/bird/day and g calcium/bird/day). A daily requirement cannot be copied directly into a feed concentration constraint. For a known expected feed intake:

`required concentration per kg feed = required daily intake per bird / expected daily feed intake per bird`

The conversion must use consistent mass units and an explicit feed-intake assumption. Actual feed intake changes with age, body weight, egg mass, temperature, housing, and flock conditions. The application must therefore request or record expected feed intake (or use an explicitly identified reference assumption) before deriving production-diet concentrations. It must not silently assume one fixed intake for all flocks.

## Nutrient identity and units

The nutrient matrix must distinguish at least:
- Crude protein (CP), which is not a substitute for amino-acid constraints.
- Total amino acids vs standardized ileal digestible (SID) amino acids.
- Total calcium vs available phosphorus vs digestible phosphorus.
- Metabolizable energy (ME), with the energy system and unit recorded.
- Daily intake per bird vs concentration per kg of feed.

Values with different analytical meanings must never share the same nutrient key. For example, `lysine_total` and `lysine_sid` are different nutrients. Likewise, `calcium_total`, `phosphorus_available`, and `phosphorus_digestible` must remain distinct. No implicit conversion between total, digestible, available, as-fed, and dry-matter values is allowed.

Each profile must preserve source attribution at the profile and, where needed, at the individual phase/requirement level: publisher, document title, edition/publication date, table/page, source URL, and retrieval date. A profile must also state whether each value is a minimum, maximum, target range, or informational benchmark.

## Required user inputs before production use

The initial defaults are reference examples. A real formulation must allow the user to select or provide:
- Species and production purpose.
- Genetic line / commercial strain and relevant sex or bird type.
- Broiler target market live weight, or layer variety and production system.
- Feeding phase; for layers, current egg-production rate and egg size / egg mass where applicable.
- Expected daily feed intake for layer production-phase conversion.
- Local feed ingredient matrix, price currency/unit, nutrient analysis basis, and applicable local standards.

Environmental conditions, ingredient quality, health status, feed form, and local legislation may require adjustments. A reference profile must never be presented as a guarantee or as a substitute for a qualified poultry nutritionist.

## Implementation sequence

1. Keep the existing generic optimizer and sample pipeline working.
2. Add a validated species-profile catalogue with unique profile IDs and source metadata.
3. Add phase selection and profile validation independently of LP solving.
4. Extend ingredient matrices with matching SID amino-acid, mineral, and energy data with provenance.
5. Add a dedicated conversion path for layer daily-intake requirements using explicit feed intake.
6. Connect selected phase constraints to the optimizer and independent QC.
7. Add tests proving profile isolation, phase selection, unit/basis checks, source metadata, and daily-intake conversion.
8. Add end-to-end examples for both species and verify that no profile can be accidentally applied to the other species.

## References

1. Aviagen. (2022). *Ross Broiler Nutrition Specifications*, Table 2 (as-hatched broilers, target live weight 2.0–3.5 kg), including notes and Appendix 1. https://eu.aviagen.com/assets/Tech_Center/Ross_Broiler/Ross-BroilerNutritionSpecifications2022-EN.pdf
2. Hy-Line International. (December 2025). *Hy-Line Brown Commercial Layers — Conventional Systems Performance Guide*, especially rearing nutrition (p. 13) and production nutrition (pp. 14–17). https://www.hyline.com/filesimages/Hy-Line-Products/Hy-Line-Product-PDFs/Brown/BRN%20STD%20ENG.pdf

Both references describe recommendations that require context-specific interpretation. The values are not automatically universal across strains, geographies, management systems, or ingredient matrices.


## Catalogue implementation (schema version 1)

The first executable catalogue lives in `data/species_profiles.json` and is loaded through `src/species_profiles.py`.

Public functions:
- `load_profile_catalog()` loads and validates the catalogue.
- `list_profiles(species=...)` lists profiles, optionally filtered to `broiler` or `layer`.
- `get_profile(profile_id)` returns a profile by stable ID.
- `get_phase(profile_id, phase_id)` resolves a phase only inside that profile; a phase ID from another species/profile cannot be substituted.
- `validate_phase_observation(phase, observation)` checks the observation against the selected phase's selection rule.

Broiler phase selection is age-in-days based. Layer rearing phase selection is based on the guide's target body-weight checkpoints, not a rigid age-only switch. Layer production selection uses hen-day egg production; Peaking and Layer 2 additionally require the flock's peak hen-day production so the two-percentage-point transition is calculated relative to that peak. These checks select a reference phase only; they do not yet formulate nutrients.

No numerical nutrient constraints are currently embedded in the catalogue. This is intentional: layer production requirements may be daily intakes per bird and must be reconciled with explicit feed intake, while nutrient identities and analytical bases must remain distinct. Source-backed requirement records now live in `data/nutrient_requirements.json` and are validated through `src/reference_requirements.py`. Hy-Line rearing concentration requirements are available for all five rearing phases; they use SID amino acids and are basis-gated because the guide does not explicitly state as-fed versus dry matter. Ross Table 2 requirements are available behind an explicit confirmation gate because the source does not state as-fed versus dry-matter basis. Hy-Line production-phase daily intakes and age-banded calcium/phosphorus requirements are available from the December 2025 guide; they require explicit feed-intake conversion before LP optimization.
