# Black Label Hunter — execution checkpoint 2026-12-11

Sources actually read (read-only): Google Drive project docs (`CENTERING_TRIAGE_AND_BLACK_LABEL_HUNTER.md`,
`BECKETT_BLACK_LABEL_GATE.md`; scripts `centering_black_label*.py` located, NOT inspected) and Supabase project
`gcv-production` (tables cvp_slabs, cvp_card_specimens, cvp_raw_card_pipeline/assessments/valuations,
cvp_raw_centering_measurements). No image pixels were available: gradedcardvalue.com, beckett.com, the Supabase
storage host and all other tested hosts return HTTP 403 from the agent proxy (`CONNECT tunnel failed`, no site headers).

## Inventory reconciliation (live DB, 2026-12-11)
- Raw specimens: 1,293 active (1,065 EXACT_PRINTING_VERIFIED, 10 OWNER_CONFIRMED, 218 need review/unidentified/not-a-card). 1,004 have a market guide value.
- Raw #771 Eevee ex 174 = $15.36 and #282 Pikachu 160 = $37.07: match the historical record (rank 71 overall / 22).
- Raw rank 71 is a 4-way tie at $15.36: serials 152, 771, 772, 786 (Eevee ex 174). 152/772/786 are separate physical copies;
  whether the earlier audit covered them is NOT recorded anywhere recoverable.
- CGC Pristine 10: English 30, Japanese 348+54 (=402), Korean 1, Simplified Chinese 1 — matches the historical counts exactly.
- PSA 10: 16 (English 5, Japanese 8, Korean 1, language unspecified 2).
- All six preserved candidate certs exist in inventory: 6272795009 Magikarp 203/193 ($263.91, code 1168), 6228927021 Bulbasaur 037 ($49.85, 1174),
  6228927022 Bulbasaur 037 ($49.85, 1175), 6161798138 Rowlet 043 ($27.32, 1164); raw 771 and 282 above.
- No slab has front/back image paths in cvp_slabs; slab images live in storage (not reachable).

## Raw screening from stored centering measurements (rank >= 71, 934 cards with a value)
Stored engine `gcv-raw-scan-centering/1|2` (in-sample, NOT validated under the project's own VALIDATION_GATE).
Front classification used |share-50| vs stored interval; interval semantics assumed +/-points (unconfirmed).
- 662 front NOT_MEASURABLE; 17 IMPRECISE; 227 front observed outside 50/50 even with interval (PRELIMINARY finding only, not a disqualification);
  28 front consistent with 50/50.
- All 28 have back NOT_MEASURABLE (PRINTED_BORDER_NOT_FOUND / CARD_EDGES_NOT_FOUND) => back centering UNRESOLVED => none can advance.
- Highest-value of the 28: Moltres Fossil 27 (serial 218, $10.42, front 50.6/49.9), Lt. Surge's Pikachu Gym Heroes 81 (430, $6.48),
  Pokemon GO Charizard 010 (1055, $5.41), Dusclops Stormfront 35 (1047, $4.38). All low value; none is a Black Label economics candidate.
- Candidate 771 stored: both faces NOT_MEASURABLE (CARD_EDGE_UNRESOLVED / PRINTED_BORDER_NOT_FOUND) — earlier manual measurements are not in the DB.
- Candidate 282 stored: front 49.3/49.9 MEASURED; back IMPRECISE (59.3 H +/-5.6) — conflicts with the earlier manual 53.4/46.6; unresolved.

## Status
SUBMISSION QUALIFIED: 0. Nothing here changes the six candidates' status. Not done: slab screening (no images), Beckett standards re-verification
(site blocked; Drive gate doc dated 2026-11-07 records 50/50 front, 55/45 back), population/market data, exact-print references, corner/edge/surface audit.

## Update (continuation, same day)
- Per-card registers committed: `data/black_label_hunter/raw_register.csv` (1,293 raw, 289 unvalued kept), `slab_register.csv` (450), `candidates.json`, `checkpoint.json`.
- Engine units verified by reproducing stored numbers (`ENGINE_FINDINGS.md`): shares are LEFT/TOP shares, intervals are +/- percentage points. Earlier triage assumption confirmed.
- Pikachu #282 back "conflict" explained: stored back has a 12 px left-border uncertainty (59.3 +/- 5.6); manual 53.4/46.6 lies at the interval edge. Unresolved, not rejected.
- Triage is now labelled PRELIMINARY for every card; no card is DISQUALIFIED. 955 fronts unresolved, 280 observed outside 50/50 (unvalidated), 22 imprecise, 33 front-consistent with unresolved back, 1 with all four axes consistent.
- New unvalidated lead: raw #301 Abomasnow TG01 (no market value). Stored front 48.6/48.9, back 47.8/49.1, all consistent. Needs images, validation, and a value/population check before any decision.
- Raw originals live in Drive (one 13-14 MB PNG per specimen, `drive_file_id` in the register) and are refused by the Drive connector (10 MB limit). Slab images (2 CGC-API images per cert, 447 of 450 slabs) are in Supabase Storage, blocked by the proxy. Offline acquisition package: `OFFLINE_PACKAGE.md`.
- Earlier 73-card register: not found in Drive (searched titles/text for audit, centering, Black Label, scan), the DB or the repo. Historical results stay unverified.
- Not modified: production DB, measurement engine. Tests: `python3 -I tests/test_black_label_hunter.py` (5 pass).
