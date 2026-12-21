# Catalogue-to-lot traceability link

## Purpose

This optional gate verifies that a lot dossier and an ingredient catalogue sample describe the same physical ingredient, lot, supplier, sample and laboratory report. It prevents a sample analysis from being accidentally paired with a dossier for another lot.

## Matching rules

For every supplied dossier, the validator requires exact matches for:

- ingredient ID and ingredient class;
- sample ID and sampling date;
- lot ID;
- supplier name (case-insensitive) and supplier ID when the catalogue records one;
- laboratory name, report ID, report date and report reference;
- report URI when both records provide one.

A missing catalogue lot ID or supplier is not treated as a match. Duplicate dossiers for one sample/lot and orphan dossiers are rejected. Catalogue samples without a dossier are listed as unlinked; they are not silently considered invalid or safe.

## Run

Put one or more dossier objects in a JSON array, then run:

```powershell
python -m src.ingredient_catalog_lot_cli path/to/ingredient-catalog.json path/to/lot-dossiers.json --output path/to/catalog-lot-links.json
```

The report's `all_supplied_dossiers_linked` status means only that every supplied dossier matched one catalogue sample. It does not mean every catalogue sample has a dossier.

## Safety and optimizer boundary

The check does not evaluate legal limits, laboratory accreditation, safety, acceptance or release. It does not alter catalogue records or feed any dossier data into the LP nutrient matrix. Nutrient analyses remain the optimizer's separate input; quality and traceability remain review evidence. An authorized human must decide whether to accept or release a lot.
