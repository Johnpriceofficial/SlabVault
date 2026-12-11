# Stored centering engine: what the numbers mean (2026-12-11)

Source: `cvp_raw_centering_measurements` (gcv-production), engine `gcv-raw-scan-centering/1` and `/2`, profile
`gcv-flatbed-600dpi/1`; recovered GradeIQ files (`centering_black_label.py`, `CENTERING_ENGINE_AUDIT.md`,
`GEOMETRY_CENTERING_V0_1.md`, `BECKETT-CENTERING-2026-11-23.json`). The recovered scripts import the `gradeiq.*`
modules, which are NOT in the Drive folder or this repo, so the Hunter itself could not be executed here.

## Units, verified by reproducing the stored values
Pikachu 160 (#282) front, stored `bordersPx` left 32.95, right 33.83, top 33.05, bottom 33.22 and `sideUncertaintyPx`
2, 2, 0.8, 0.9:
- `horizontal_near_percent` 49.3 = L/(L+R) = **left share** (not the worse-side share); `vertical_near_percent` 49.9 = top share.
- `horizontal_interval_points` 3.0 = (R·uL + L·uR)/(L+R)² × 100 = **± percentage points**, a worst-case linear
  propagation of pixel uncertainties (the root-sum-square would be 2.1). Vertical: 1.28, stored 1.2.
- Borders are in pixels of the stored 1144×1500 image, not millimetres.
So a front axis is consistent with 50/50 when |share − 50| ≤ interval, and a back axis is judged against |share − 50| ≤ 5.
The triage in `data/black_label_hunter/raw_register.csv` uses exactly this.

## Pikachu #282 back conflict
Stored back: left 59.08 px / right 40.50 px, **left uncertainty 12 px** (status IMPRECISE), top 50.79 / bottom 45.51.
Left share 59.3 ± 5.6 gives [53.7, 64.9]; the earlier manual 53.4/46.6 sits at the lower edge of that interval, so the two
are not in real conflict, but the stored number cannot support a pass. The large left uncertainty means the printed
left boundary was poorly located. Rotation −0.87° on the back and +0.89° on the front is also notable. Status: UNRESOLVED.

## Why the stored engine cannot reject anything
- `CENTERING_ENGINE_AUDIT.md` and the gate record physical accuracy **UNVERIFIED**, scanner qualification FAIL,
  production grading BLOCKED; the validation gate means an unvalidated measurement never excludes a card.
- `GEOMETRY_CENTERING_V0_1.md`: borderless/full-art cards return UNRESOLVED; many modern holos have no usable frame.
- 955 raw fronts and 1,188 raw backs (of 1,291 measured specimens) are NOT_MEASURABLE (PRINTED_BORDER_NOT_FOUND / CARD_EDGE_UNRESOLVED).
- The Beckett anchors in the recovered policy match the working standard (front 50/50 all around, back 55/45 or better,
  four 10 subgrades), but they were captured 2026-11-23 and were not re-checked against Beckett's site today.

## Eevee ex 174 / CARD-0177
Raw #152 is the file `CARD-0177.png`, the real regression fixture named in `GEOMETRY_CENTERING_V0_1.md`, whose original
FRONT/BACK panel labels were found reversed in an earlier audit. Treat any older measurement keyed to CARD-0177 with care.
