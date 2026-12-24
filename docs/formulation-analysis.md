# Formulation explainability and nutrient-margin analysis

The integrated formulation pipeline attaches a post-optimization analysis report.

## Reported information

- Ingredient inclusion in kg and percentage of the batch.
- Ingredient cost and share of total ingredient cost.
- Achieved concentration for every selected nutrient constraint.
- Distance above each minimum and below each maximum, in the same unit as the requirement.
- Constraints close to a boundary under a configurable relative tolerance (default 1e-4).
- Arithmetic contribution of each ingredient to each achieved nutrient concentration.
- Counts of measured, predicted and calculated ingredient analyses used for each nutrient.
- Ingredient inclusion concentration: largest share, top-three share, Herfindahl index, and effective ingredient count.
- Per-nutrient contribution concentration: the number and share of ingredients contributing each nutrient, with the same concentration indicators.

The contribution is calculated as ingredient quantity multiplied by its analysis value and divided by batch weight. It is a mass-balance explanation only; it does not estimate digestibility, biological response, uncertainty, or causality.

## Interpretation

A small minimum margin means the formulation is close to the lower constraint; a small maximum margin means it is close to the upper constraint. The binding label is a numerical proximity indicator, not proof that the constraint is biologically limiting. Predicted or calculated inputs are explicitly counted and generate a warning; the software does not invent confidence scores.

The analysis runs after independent QC and does not change the LP solution, nutrient constraints, ingredient sample selection, or price objective. Nutrient identity, analytical basis, SID, total/available/digestible mineral forms and ME/AMEn remain distinct.

The concentration indicators describe mathematical dependence on a small number of ingredients or nutrient sources. The Herfindahl index is reported on a 0–10,000 scale; the effective count is the reciprocal concentration expressed as an equivalent number of equally weighted sources. These metrics have no built-in pass/fail threshold. They do not prove supply-chain resilience, substitution feasibility, nutrient robustness, or biological performance.

This report does not certify feed safety, Iranian legal compliance, ingredient release, nutritional performance in birds, or robustness to laboratory and price uncertainty. Actual requirements, ingredient analyses, and practical safety margins still require qualified review.


When a normalized nutrient analysis carries `laboratory_report_id`, the corresponding per-ingredient nutrient contribution retains that identifier in the explainability output. This keeps the report-level link visible beside the mathematical contribution. It does not independently authenticate the laboratory report or measurement.
