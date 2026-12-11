# Black Label Hunter — public, sanitized notes

This repository is public. **No specimen identifiers, storage paths, Drive IDs, valuations, project references or
per-card measurements are kept here.** Those live in a local, gitignored `private/black_label_hunter/` directory.

## Aggregate status (no per-card data)
- Inventory reconciled: 1,293 raw, 450 slabs; screening target 1,743 cards.
- Stored-engine screens are **preliminary and unvalidated**; nothing is excluded on them.
- Physical image audits completed: 0. Validated measurements: 0. Submission-qualified cards: 0.

## Tooling
- `tools/black_label_hunter/build_registers.py` – builds registers from a private DB export (writes to `private/`).
- `tools/black_label_hunter/acquire_images.py` – resumable, hash-verified original-image acquisition.
  Credentials come only from environment variables (`GDRIVE_ACCESS_TOKEN` with drive.readonly scope only, `SUPABASE_URL`, `SUPABASE_READ_KEY`). Minimum access: a read-only database/storage role (or signed URLs limited to the 14 priority files). The tool refuses to start if a service-role key is set..
  Acquisition integrity (hash/size match against the importer's recorded hash) is **not** identity or orientation verification;
  manifests record `identity_verified: false`, `orientation_verified: false` until a human review.
- `tests/test_black_label_hunter.py` – synthetic fixtures and a localhost server only: `python3 -I tests/test_black_label_hunter.py`.

## Order of operations
1. Owner: restrict Drive sharing; make the repo private; copy `private/` off the container.
2. Dry run. 3. Real acquisition (with `--protected-roster`). 4. `--verify-existing`. 5. Identity/orientation review. 6. Frozen-engine measurement.
See `MAC_RUNBOOK.md` for expected outputs. Engine reference is the frozen tree 45bc3215e8b2a4cd5dffcae0ca5fc70ab6d2bf8d on Python 3.12.13, verified byte-identical; `main` is not the reference.

## Run (authorized machine)
```
python3 tools/black_label_hunter/acquire_images.py --register-dir private/black_label_hunter \
    --out private/originals --only-priority --dry-run
python3 tools/black_label_hunter/acquire_images.py --register-dir private/black_label_hunter \
    --out private/originals --only-priority --protected-roster private/protected_roster_sha256.txt
python3 tools/black_label_hunter/acquire_images.py --register-dir private/black_label_hunter \
    --out private/originals --only-priority --verify-existing
```
Not executed by the author of this document; outputs must be inspected before any claim of success.
