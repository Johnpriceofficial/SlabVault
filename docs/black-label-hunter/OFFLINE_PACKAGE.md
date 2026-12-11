# Offline audit package (NOT YET EXECUTED)

Status: specified and unit-tested for planning/hash logic only. No original image has been downloaded by this project in
this session, so **no measurement in this repo comes from an original image**.

Why offline: the cloud session's proxy blocks gradedcardvalue.com, beckett.com and the Supabase storage host, and the
Google Drive connector refuses the raw scanner originals (13-14 MB PNG, limit 10 MB). Both are session limits, not grading results.

## Contents
| Item | Where |
|---|---|
| Inventory (1,293 raw incl. 289 unvalued; 450 slabs: 434 CGC Pristine 10 + 16 PSA 10) | `data/black_label_hunter/raw_register.csv`, `slab_register.csv` |
| Physical-copy ids | `specimen_uuid` (raw), `slab_uuid` + `certification_number` (slabs); rank is informational only |
| Image locations + recorded SHA-256 | register columns `drive_file_id`, `drive_source_sha256`, `image_storage_paths`, `image_sha256s` |
| Preserved candidates and the Eevee tie | `data/black_label_hunter/candidates.json` |
| Resume checkpoint | `data/black_label_hunter/checkpoint.json`; per-run state `originals/acquisition_manifest.jsonl` |
| Acquisition + tests | `tools/black_label_hunter/acquire_images.py`, `tests/test_black_label_hunter.py` |
| Register rebuild | `tools/black_label_hunter/build_registers.py`, `QUERIES.sql` |

Measurement: use the validated GradeIQ centering worker (the Drive project files `centering_black_label.py`,
`centering_worker.py`, `centering_report.py` and the `gradeiq` package, which is not in this repo). It was deliberately not
re-implemented or modified here. Requirements: Python 3.12 (the Drive `.pyc` files are cpython-312), the `gradeiq` package from the local repo.

## Commands (authorized Mac)
```
git clone https://github.com/Johnpriceofficial/SlabVault && cd SlabVault && git checkout claude/black-label-hunter-audit-mjw323
python3 -I tests/test_black_label_hunter.py                       # 5 tests should pass
export GDRIVE_ACCESS_TOKEN=...   SUPABASE_URL=https://vszbpqhmahqpzcwocmkw.supabase.co   SUPABASE_SERVICE_KEY=...   # never commit these
python3 -I tools/black_label_hunter/acquire_images.py --register-dir data/black_label_hunter --out ~/blh-originals --only-priority --dry-run
python3 -I tools/black_label_hunter/acquire_images.py --register-dir data/black_label_hunter --out ~/blh-originals --only-priority   # 14 files first
python3 -I tools/black_label_hunter/acquire_images.py --register-dir data/black_label_hunter --out ~/blh-originals                      # full run, resumable
```
Check `acquisition_manifest.jsonl`: every record must be `OK`. `HASH_MISMATCH` means the file differs from the recorded hash
(or the recorded hash is not a whole-file SHA-256: investigate, do not ignore). Raw ledger hash semantics are unconfirmed.

## Per-card result schema (`results/<specimen_uuid or slab_uuid>.json`)
`id, serial_or_cert, image_files[{file, sha256}], measurements{front,back}{left_share, top_share, uncertainty_pts, method, engine_version},
corners[4]{face,state}, edges[4], surface{front,back}, exact_print_refs[{cert, subgrades, verified}], variables{name: VERIFIED_PASS|VERIFIED_FAIL|
CONSISTENT_WITHIN_UNCERTAINTY|UNRESOLVED|NOT_OBSERVABLE|PHYSICAL_INSPECTION_REQUIRED}, disqualifier, final_status (Phase 13), validated_by, saved_at`.
Each result must reference the image sha256 it came from.
