# Black Label Hunter — public, sanitized notes

This repository must be PRIVATE before any inventory data is handled. No specimen identifiers, storage paths, Drive IDs,
valuations, project references or per-card measurements are kept in Git; they live in the gitignored `private/` directory.
Aggregate status: 1,293 raw + 450 slabs registered; 0 image audits, 0 validated measurements, 0 submission-qualified cards.
Stored-engine screens are preliminary and unvalidated; nothing is excluded on them.

## Order of operations (owner first)
1. **Owner:** restrict Drive sharing on the originals and their folders; make the repository private; copy `private/` off the
   cloud container and check it against the SHA-256 manifest.
2. **Roster export (owner / GradeIQ operator, on the Mac):** write `private/protected_roster_sha256.txt`. See below.
3. **Roster selftest:** `python3 -I tools/black_label_hunter/acquire_images.py --selftest private/protected_roster_sha256.txt --selftest-file <a known protected original>`
   Expect `SELFTEST PASS`. Anything else is a stop.
4. **Frozen engine:** `python3 -I tools/black_label_hunter/verify_frozen_tree.py --repo ~/gradeiq-engine --commit 45bc3215e8b2a4cd5dffcae0ca5fc70ab6d2bf8d`
   under Python 3.12.13. Expect `FROZEN_TREE_VERIFIED`; anything else is a stop. (`main` is not the reference.)
5. **Dry run:** `acquire_images.py --register-dir private/black_label_hunter --out private/originals --only-priority --dry-run` → `14 planned`.
6. **Real run:** same command without `--dry-run`, plus `--protected-roster private/protected_roster_sha256.txt`, using a
   read-only role key (`SUPABASE_READ_KEY`) and a `drive.readonly` token (`GDRIVE_ACCESS_TOKEN`). Expect `not_yet_acquired: 0`, exit 0.
7. `--verify-existing`, then manual identity/orientation review, then frozen-engine measurement (see `MAC_RUNBOOK.md`).
Nothing above has been executed by the tooling author.

## Protected roster: who exports it and what to confirm
**Exporter:** whoever operates the GradeIQ research folders on the Mac (the roster and overlay exist only there).
Export one lowercase SHA-256 per line, comments with `#`. Confirm all of the following before use:
- **Original file bytes:** each hash is of the original scan file as stored, the same bytes the tool hashes on download
  (not decoded pixels, not a re-encoded or resized copy).
- **Every protected population is included,** i.e. similarity-pending, validation and held-out sets AND the overlay, not just the roster file.
- **Count:** the printed `roster preflight OK: N hashes` equals the number of protected files you expect.
- No uppercase hex and no duplicates (the tool refuses both and prints counts only, never hashes).
The selftest proves coverage only for the one file you try; run it on at least one file from each population.
A real acquisition refuses to start without a valid roster. No Black Label result may tune, qualify or promote anything in GradeIQ.

## Credentials
Minimum access: a read-only database/storage role key and a read-only Drive scope; never the service-role key (the tool refuses
to start if one is set). Credentials come only from environment variables and are never written to disk or logged.

## Tooling and tests
`build_registers.py`, `acquire_images.py`, `verify_frozen_tree.py`; tests use synthetic fixtures and a localhost server only:
`python3 -I tests/test_black_label_hunter.py`. Hash/size checks prove acquisition integrity, not physical identity or orientation
(manifest keeps `identity_verified` and `orientation_verified` false until independently reviewed). Tests are not grading accuracy.
