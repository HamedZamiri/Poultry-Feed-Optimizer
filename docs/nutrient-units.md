# Nutrient units and analytical basis

Every nutrient constraint in formulation.json must declare both a canonical unit and an analytical basis:
- `unit`: a non-empty unit string. The unit must match exactly for every ingredient supplying that nutrient.
- `basis`: `as_fed` or `dry_matter`.

Each ingredient declares:
- `nutrient_units`: a nutrient-to-unit mapping.
- `nutrient_basis`: the analytical basis shared by its nutrient profile.

The optimizer and independent QC reject missing metadata, unsupported bases, unit mismatches, and basis mismatches. No automatic conversion is performed. This is deliberate: dry-matter and as-fed values cannot be mixed without moisture data and an explicit conversion.

The `fraction` unit is constrained to [0, 1] for both ingredient values and formulation limits. Other units are compared literally; the application does not infer or convert between e.g. kcal/kg and MJ/kg.

The sample dataset uses as-fed values, protein as a fraction, and energy in kcal/kg. These remain illustrative educational values, not validated feed specifications.
