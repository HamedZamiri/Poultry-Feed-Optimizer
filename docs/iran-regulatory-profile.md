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
- INSO 1445: feed-grade maize specifications and test methods.
- INSO 800: feed-grade soybean meal specifications and test methods.
- INSO 47: feed-grade barley specifications and test methods.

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
