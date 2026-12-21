# Iran feed regulatory profile

## Jurisdiction and authority

The current target market is Iran (`IR`). The profile prioritizes the Iran National Standards Organization (INSO), with applicable implementing requirements from the Iran Veterinary Organization and Ministry of Agriculture-Jahad. INSO identifies itself as Iran's competent national standards body; the official standards portal is `https://standard.isiri.gov.ir/`. Standards were announced as freely accessible through that portal in 1404.

## Research register (not yet a legally verified rulebook)

`data/iran_feed_regulations.json` records candidate standards and discovery evidence; its structure is described by `schemas/iran-feed-regulations.schema.json`:
- INSO 5925: maximum tolerances for mycotoxins in food and feed.
- INSO 6872: HPLC test method for aflatoxins B and G.
- INSO 9338: ochratoxin A test method for cereals and cereal products.
- INSO 9471: hygienic code of practice for prevention/reduction of aflatoxin B1 in feed.
- INSO 7570: sampling of feed, poultry feed and aquaculture feed.
- INSO 1445: feed-grade maize specifications and test methods (3rd revision, 2018 text reviewed; current status unverified).
- INSO 800: feed-grade soybean meal specifications and test methods (3rd revision, 2015 text reviewed; current status unverified).
- INSO 47: barley production code of practice (not a feed-grade barley specification/test method; current status unverified).

This is a discovery list, not a claim that every cited edition is current, mandatory, or applicable to every feed. Revision, effective date, mandatory status, commodity scope and exact tables must be confirmed from the official primary text in the INSO portal before implementation as binding rules.

## Important unresolved aflatoxin conflict

A 1399/2020 news report attributed values of 5 and 20 `ppm` to an INSO committee decision, with different animal groups. A later report quoted 5 `ppb` as a general feed limit. These values conflict by both unit and scope. Neither is activated in the software. The official current INSO 5925 text and any binding circulars must resolve the discrepancy, including whether the news unit was a transcription error.

## Compliance engine

`src/feed_compliance.py` provides a jurisdiction-aware evaluator. It only accepts rules marked `verified_active`, supported by `official_primary` source metadata, with exact units, ingredient class, animal category, feed type, and effective dates. It does not convert units or infer missing rules.

Statuses:
- `conforming_to_evaluated_rules`: passed every matched verified rule; not a blanket safety certificate.
- `nonconforming`: at least one matched verified rule failed.
- `requires_review`: a matched rule lacks a test result or the reported unit does not match.
- `not_assessed`: no verified active rule matched the scope/date.

The Iran profile currently has an intentionally empty `rules` array. Consequently the engine returns `not_assessed` rather than a false pass until primary documents are verified. No legal thresholds are fabricated or inferred from secondary news.

## Sources and links

- Official INSO standards portal: https://standard.isiri.gov.ir/
- ISO member profile identifies INSO as Iran's sole competent national standards organization: https://www.iso.org/member/1803.html
- INSO 127 (7th revision, 1399) references standards 5925, 6872 and 9338: https://www.iria.org.ir/wp-content/uploads/2021/08/127.pdf
- 1399 report of the committee discussion of aflatoxin limits (secondary reporting): https://www.tasnimnews.ir/fa/news/1399/04/02/2291348/
- 2026 customs-regulatory document references INSO 5925 for mycotoxin testing: https://tsesco.com/fa/wp-content/uploads/2026/11/regulations-auto/customs-auto-39793-e8588d7634be09326ba63b46b717d5492e2f518d4b9cd0e8b1ce74a3b8322127.pdf

This software is decision support only. Final legal interpretation and lot release remain with the competent authority and qualified responsible personnel.


## Historical 5925 evidence reviewed (not enforceable)

A 2011 peer-reviewed review identifies **INSO 5925, first edition (2001)** as the source for a historical table of Iranian aflatoxin limits. Its table distinguishes feed materials, supplements and complete feed, and separates B1 from total B1+B2+G1+G2. It reports the concentrations in ng/g (numerically equivalent to µg/kg). This is valuable evidence about the structure of the earlier standard, but it does not establish that the 2001 edition remains current or mandatory.

A 2015 IITA/ILRI technical policy paper independently reproduces Iranian feed limits in ppb and also differentiates maize, oilseed meals, premixes, complete feed and animal groups. This is secondary historical evidence, not the current legal text. The extracted source-specific rows are preserved separately in `data/historical/iran-aflatoxin-5925-secondary-evidence.json`; they are marked `legal_effect: none` and are tested to ensure they cannot become active rules accidentally.

The 2011 review reports 30 ng/g for total aflatoxins in corn, while the 2015 technical paper reports 20 ppb for maize (numerically comparable units). This is a second discrepancy beyond the 2020 ppm/ppb issue and may reflect a revision, matrix differences or secondary-source transcription. It remains unresolved.

The 2 July 1399 report from the Ministry of Agriculture-Jahad announcement, republished by Tasnim, says 5 and 20 **ppm** for two broad groups. Compared with the historical tables that report values in ng/g or ppb, this is a 1,000-fold unit discrepancy if the same numerical values were intended. We cannot silently change ppm to ppb, nor conclude that the report is definitely a typo. It requires the official committee resolution and the current INSO 5925 text.

**Implementation decision:** all of the above are stored as historical evidence and conflicts only. `rules` remains empty; no legal thresholds are activated. The next required primary evidence is the official current INSO 5925 PDF/record including revision, approval and effective dates, complete tables, footnotes and any corrigenda or binding circulars.


## Commodity-standard text review: INSO 1445 and 800

The available reproduced text for **INSO 1445 (3rd revision, 2018)** identifies the scope as bulk or packaged feed-grade maize for livestock, poultry and aquatic animals. Its foreword says the edition was approved on 12 March 2018 and replaces the 1997 edition. The reviewed text defines physical inspection categories (broken/damaged kernels, foreign matter, other grains and total defects), bulk density, and chemical characteristics. The chemical table explicitly uses an **as-fed** basis: moisture, total ash, acid-insoluble ash, crude protein, fat and crude fibre. Its normative references include INSO 13535 and 12004 for sampling, 6872 for aflatoxin B/G, 5925 for mycotoxin tolerances, and separate methods for moisture, ash, protein, fat, fibre, heavy metals, arsenic, mercury, pesticide residues and microbiology.

The available reproduced text for **INSO 800 (3rd revision, 2015)** states approval on 1394/09/02 and replacement of INSO 800:1381. Its scope includes packaged and bulk soybean meal for livestock, poultry and aquatic animals. It distinguishes meal with hull from dehulled meal, and its reviewed tables include crude fibre, crude protein, moisture, ash, acid-insoluble ash and urease activity, plus additional processing-quality indicators such as KOH protein solubility, PDI and trypsin-inhibitor activity. It also contains separate heavy-metal, aflatoxin and microbiological sections and cites sampling/sample-preparation and analytical methods.

The extracted edition-specific observations are preserved in `data/historical/iran-commodity-standards-1445-800-evidence.json`. This is **research evidence only**: the maize copy is hosted outside INSO (gov.pl), and the soybean-meal copy is a third-party reproduction. The documents identify themselves as INSO texts, but neither hosting location establishes that the edition remains current or mandatory. Consequently, the catalogue records revision/year as discovered metadata while keeping both documents `candidate_pending_primary_verification`; no values have been added to the active compliance rules. The evidence file and tests explicitly guard this boundary.

The 800 text also includes a few OCR/table-layout ambiguities; uncertain fields (for example, the fat row) were deliberately not transcribed. Before using any of these values operationally, obtain the current official INSO portal copies, visually verify the Persian tables and footnotes, check corrigenda/revisions and mandatory status, and confirm the applicable sampling and test-method editions.


### Correction to the barley-standard candidate

The earlier catalogue description of **INSO 47** as a feed-grade barley specification was incorrect. The available historical standards index identifies it as **“Cereals and their products — Barley — Code of practice for production”** (first edition; the retrieved index does not establish a publication year or current status). It is now classified as `code_of_practice`, with no claim that it defines feed-barley acceptance limits. A separate secondary customs-regulatory source says feed barley testing includes characteristics, mycotoxins and heavy metals, but does not identify INSO 47 as the source of those requirements. The third-party numeric table previously associated with “standard 47” is not imported as a legal rule. The current applicable feed-barley specification and test-method standards remain an open research item.


## Newer reproduced editions: mycotoxins and heavy metals

A reproduced copy identifies **INSO 5925, first revision, 1399/2020**. Its table structure includes separate rows for maize and barley and headings for aflatoxin B1, total aflatoxins (B1+B2+G1+G2), ochratoxin A, zearalenone, deoxynivalenol, patulin and fumonisins. This is important edition evidence because the older 2001 reference is not the only known edition. However, the available copy is hosted on a third-party document platform, and its right-to-left OCR does not preserve all numeric columns and units reliably. Numeric cells have therefore not been transcribed into executable rules.

A reproduced copy identifies **INSO 12968, first revision, 1400/2021**, covering maximum levels of heavy metals and test methods in food and feed. Its scope includes feed and feed materials; the reproduced tables include arsenic, cadmium, lead and mercury and indicate a feed-table reference basis of 12% moisture. The document also points to a separate sampling standard, but the extracted number is not reliable enough to encode. A 1391/2012 government circular reproduced by a secondary legal database made INSO 12968 mandatory for imported wheat and other cereals at that time. That historical import-specific circular does not establish current general mandatory status for all domestic feed materials.

A reproduced cover for **INSO 6872, Amendment No. 1 (October 2013 / Mehr 1392)** identifies the HPLC method for aflatoxins B and G using immunoaffinity cleanup. This is a test-method document, not a contaminant tolerance rule. INSO 127, 7th revision (1399/2020), also cites 5925 and 6872 among its normative references.

These findings are recorded in `data/historical/iran-mycotoxin-heavy-metal-standard-evidence.json`. All three records remain research evidence only. No numeric values have been activated. The next verification step is to obtain the official current INSO portal editions, visually confirm table columns, units, moisture basis and footnotes, check amendments and mandatory declarations, and identify the correct current sampling method.
