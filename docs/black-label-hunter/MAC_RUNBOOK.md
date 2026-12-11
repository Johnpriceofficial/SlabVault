# Black Label Hunter — authorized-Mac runbook (NOT YET EXECUTED)

No step below has been run by the author. Inspect each output before proceeding. Do owner steps first: (a) set the Drive originals and parent folder to Restricted, (b) make SlabVault private, (c) copy `private/` off the cloud container.
Population separation: export the SHA-256s of the GradeIQ protected roster/overlay to `private/protected_roster_sha256.txt` first; any acquired image that matches is quarantined and never measured. Nothing from this audit may tune, qualify or promote anything in GradeIQ.
Expected: dry run prints `14 planned`; acquisition ends with `not_yet_acquired: 0` and exit 0; a PROTECTED_ROSTER_MATCH, HASH_MISMATCH or SIZE_MISMATCH item stays in `quarantine/` and the exit code is non-zero. Never paste credentials into chat or Git;
export them in the shell session only. Keep everything under the gitignored `private/` directory.

```bash
set -euo pipefail
# 1. Project revision (public tooling) + private working dir
git clone https://github.com/johnpriceofficial/slabvault.git ~/slabvault   # or: git -C ~/slabvault pull
cd ~/slabvault && git checkout claude/black-label-hunter-audit-mjw323
mkdir -p private/black_label_hunter private/originals
# 2. Copy the private registers you saved from the cloud session into private/black_label_hunter/ (raw_register.csv, slab_register.csv)
ls -l private/black_label_hunter/*.csv
# 3. Dependencies (acquisition script is stdlib-only). GradeIQ engine needs the interpreter it pins (3.12.13):
git clone git@github.com:Johnpriceofficial/gradeiq-engine.git ~/gradeiq-engine
# Real-card runs use the FROZEN tree 45bc3215e8b2a4cd5dffcae0ca5fc70ab6d2bf8d (NOT main 57ff8c6). Verify before any read:
git -C ~/gradeiq-engine checkout 45bc3215e8b2a4cd5dffcae0ca5fc70ab6d2bf8d
python3 -I tools/black_label_hunter/verify_frozen_tree.py --repo ~/gradeiq-engine --commit 45bc3215e8b2a4cd5dffcae0ca5fc70ab6d2bf8d   # must end FROZEN_TREE_VERIFIED; hashes every file's bytes, flags extras (e.g. .pyc). Record the printed tree/listing hash.
python3 --version   # compare with the engine's pinned 3.12.13; create the venv from that interpreter
# 4. Credentials from your own secret store, env only (do not echo)
read -rs GDRIVE_ACCESS_TOKEN; export GDRIVE_ACCESS_TOKEN
read -rs SUPABASE_READ_KEY; export SUPABASE_READ_KEY   # read-only role or anon key; the tool refuses service_role
export SUPABASE_URL="https://<your-project-ref>.supabase.co"
# 5. Self-test, plan, then acquire the 14 priority files (6 raw scans + 8 slab images)
python3 -I tests/test_black_label_hunter.py
python3 tools/black_label_hunter/acquire_images.py --register-dir private/black_label_hunter --out private/originals --only-priority --dry-run
python3 tools/black_label_hunter/acquire_images.py --register-dir private/black_label_hunter --out private/originals --only-priority --protected-roster private/protected_roster_sha256.txt
# 6. Integrity re-hash of everything acquired
python3 tools/black_label_hunter/acquire_images.py --register-dir private/black_label_hunter --out private/originals --only-priority --verify-existing
shasum -a 256 private/originals/*/* > private/originals/SHA256SUMS.local
```
Then, manually and recorded in `private/`: (7) identity — compare printed set number/name/holo pattern with the register and the
slab label cert; (8) orientation — confirm front/back of each panel by eye (do not trust the AI read; #301 was read as rotated 180°;
re-check #152); (9) run the approved GradeIQ measurement entry point under the pinned interpreter on the verified panels; (10) write
per-card evidence (image hashes, perimeter, printed-boundary overlays, four axes ± uncertainty) to `private/evidence/<card>/`;
(11) save `private/checkpoint.json`. Acceptance, condition audit and exact-print reference rules are unchanged from the directive:
centering alone never qualifies a card; directional-light physical inspection is required.

## Independent review verdict on the acquisition package
- Expected hashes come only from the importer ledger `source_sha256` (Drive) and stored image hashes (slabs); items without one are
  labelled `OK_NO_EXPECTED_HASH` and are never reported as verified. Hash scope is confirmed only by an observed match.
- Verified by tests: atomic `.part`→rename, truncation, 404/500, hash/size mismatch quarantine, resume, torn manifest lines,
  duplicate keys/content, safe filenames, no credentials in outputs, bit-flip detection with `--verify-existing`.
- Not verifiable by software: physical identity and orientation (manifest keeps both `false`); original-resolution preservation is
  bytes-identical only (no decoding/re-encoding occurs). Tests passing is not grading accuracy.
- Known limits: the Drive connector in this cloud session refuses >10 MB files, so real downloads exercise the Drive REST path for the
  first time on your Mac; treat the first run as a trial and inspect the manifest.
