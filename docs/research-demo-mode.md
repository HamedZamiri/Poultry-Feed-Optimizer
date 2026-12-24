# Research/demo mode

The isolated example in `examples/research-demo/` exercises the legacy linear-programming optimizer and independent quality-control calculation without pretending that laboratory certificates or Iranian market prices exist.

## What it demonstrates

- A 100 kg, two-ingredient blending problem.
- One explicitly illustrative crude-protein constraint.
- Reference composition statistics attributed to Feedipedia.
- Explicit arithmetic to derive approximate as-fed crude-protein values from published dry-matter and dry-matter-percentage means.
- Fictional test-credit prices using `XTS`, not IRR, toman, USD, or market quotations.
- Optimization and independent QC, with a report that carries source provenance and warnings.

## What it does not demonstrate

This is **not a complete poultry feed formulation**. It models only crude protein for maize and soybean meal. It omits metabolizable energy, SID amino acids, minerals, fibre, vitamins, enzymes, additives, mycotoxins, heavy metals, ingredient quality, species/strain/phase requirements, Iranian legal checks, and real inventory/lot evidence. The 18% protein target is a software-test constraint only, not a bird requirement or legal limit.

## Run on Windows PowerShell

From the repository root:

```powershell
python -m src.research_demo --output .\reports\research-demo-report.json
```

The command reads the three files under `examples/research-demo/`. It writes a JSON report with `mode: research_demo_only`, the optimizer solution, independent QC, reference provenance, and explicit limitations. It does not run the manufacturing simulator and does not create an operational ingredient catalogue.

## Data provenance and arithmetic

The maize reference is the Feedipedia North Africa and Middle East regional table. Its published means are 86.2% dry matter and 8.8% crude protein on a dry-matter basis. The demonstration computes:

`0.088 × 0.862 = 0.075856` (7.5856% crude protein as-fed, approximate).

The soybean meal type 48 reference is the Feedipedia compiled dataset. Its published means are 88.0% dry matter and 52.6% crude protein on a dry-matter basis. The demonstration computes:

`0.526 × 0.88 = 0.46288` (46.288% crude protein as-fed, approximate).

These are products of aggregate means, not paired-sample as-fed means. They are calculated reference values, not measured results. Sources:
- [Feedipedia: Maize grain, North Africa and Middle-east](https://www.feedipedia.org/node/11661)
- [Feedipedia: Soybean meal](https://www.feedipedia.org/node/674)

The price values (1.0 and 2.0 XTS/kg) are arbitrary test credits. They are chosen only to exercise least-cost optimization and have no relationship to Iranian supplier prices.

## Safety boundary

A successful optimization and QC result means only that this deliberately simplified mathematical example satisfies its own input constraint and software checks. It is not a nutritional adequacy assessment, safety assessment, legal compliance decision, lot acceptance, manufacturing release, or recommendation to feed birds. Do not copy these data into `data/ingredient_catalog.json` or any operational request.
