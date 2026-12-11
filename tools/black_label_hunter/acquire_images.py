#!/usr/bin/env python3
"""Resumable, read-only acquisition of ORIGINAL card images for the Black Label Hunter (run on an authorized machine).

This tool proves ACQUISITION INTEGRITY only: the bytes saved are the bytes the source served, and (when a trusted
expected hash exists) they match it. It does NOT prove which physical card or which face an image shows; that needs a
separate, independent identity and orientation review.

Sources (read-only):
  raw cards -> original scanner PNG in Google Drive      (one side-by-side image per specimen)
  slabs     -> cert images in Supabase Storage           (bucket/path)
Credentials are read ONLY from the environment, never written to disk or logged:
  GDRIVE_ACCESS_TOKEN (drive.readonly scope ONLY), SUPABASE_URL, SUPABASE_READ_KEY (a read-only role key, never service_role)
  The tool REFUSES TO START if SUPABASE_SERVICE_KEY / SUPABASE_SERVICE_ROLE_KEY is set or the read key decodes to role service_role.
Register inputs live in a PRIVATE, gitignored directory and are never committed:
  <register-dir>/raw_register.csv, <register-dir>/slab_register.csv

Guarantees: streamed download to *.part, length check, fsync, atomic rename; originals are never modified; hash mismatches
go to quarantine/ and fail the run; manifest records are individually checksummed and resumable; no fabricated hashes.
Expected hashes come from the importer's own records (raw: cvp_drive_file_ledger.source_sha256; slabs: cvp_slab_images.sha256).
Those are trusted source records, not independent verification, and their exact hashing scope is confirmed only by a match.

  python3 -I acquire_images.py --register-dir private/black_label_hunter --out ./originals [--only-priority] [--dry-run] [--verify-existing]
Exit code 0 only when every attempted item is OK.
"""
import argparse, csv, hashlib, http.client, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

PRIORITY_RAW_SERIALS = {"152", "771", "772", "786", "282", "301"}
PRIORITY_CERTS = {"6272795009", "6228927021", "6228927022", "6161798138"}
DONE = {"OK", "OK_NO_EXPECTED_HASH"}
TERMINAL = DONE | {"HASH_MISMATCH", "SIZE_MISMATCH", "MISSING_AT_SOURCE", "PROTECTED_ROSTER_MATCH"}
BROAD_ENV = ("SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY")

def guard_credentials(environ):
    """Refuse broader-than-needed credentials. Returns nothing; raises SystemExit. Never prints values."""
    for k in BROAD_ENV:
        if environ.get(k): raise SystemExit(f"refusing to start: {k} is set (bypasses row-level security). Unset it and use SUPABASE_READ_KEY.")
    tok = environ.get("SUPABASE_READ_KEY", "")
    if tok.count(".") == 2:
        import base64
        try:
            pad = tok.split(".")[1]; role = json.loads(base64.urlsafe_b64decode(pad + "=" * (-len(pad) % 4))).get("role")
        except Exception:
            role = None
        if role == "service_role": raise SystemExit("refusing to start: SUPABASE_READ_KEY is a service_role key.")

def load_protected_roster(path):
    """Preflight + load. One lowercase SHA-256 per line ('#' comments allowed). Refuses (never repairs) a roster that is
    unreadable, empty, malformed, contains uppercase hex, or contains duplicate hashes. Prints only counts, never hashes.
    Each hash MUST be the SHA-256 of the ORIGINAL FILE BYTES (what this tool hashes on download), never of decoded pixels."""
    hs, total = set(), 0
    with open(path) as fh:
        for n, line in enumerate(fh, 1):
            t = line.split("#")[0].strip()
            if not t: continue
            total += 1
            if re.fullmatch(r"[0-9a-fA-F]{64}", t) is None: raise SystemExit(f"protected roster line {n} is not a SHA-256")
            if t != t.lower(): raise SystemExit(f"protected roster line {n} has uppercase hex (mixed case refused; normalise to lowercase and re-export)")
            if t in hs: raise SystemExit(f"protected roster line {n} duplicates an earlier hash (refused)")
            hs.add(t)
    if not hs: raise SystemExit("protected roster is empty: refusing to start (an empty roster enforces nothing)")
    print(f"roster preflight OK: {len(hs)} hashes", file=sys.stderr)
    return frozenset(hs)

CHUNK = 1 << 20

def selftest(roster_path, sample_path):
    """Prove a known original file is quarantined by the real finalize() path under this roster. Returns exit code."""
    import shutil, tempfile
    protected = load_protected_roster(roster_path)
    h = hashlib.sha256(); n = 0
    with open(sample_path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""): h.update(chunk); n += len(chunk)
    with tempfile.TemporaryDirectory() as td:
        part = os.path.join(td, ".p"); shutil.copyfile(sample_path, part)
        item = {"expected_sha256": "", "expected_bytes": 0, "kind": "selftest", "key": "selftest", "name": "x.png",
                "expected_sha256_origin": "", "ref": "selftest", "source": "local"}
        rec = finalize(item, n, h.hexdigest(), td, part, protected)
    ok = rec["status"] == "PROTECTED_ROSTER_MATCH"
    print(f"SELFTEST {'PASS: file is in the roster and would be quarantined' if ok else 'FAIL: file is NOT covered by the roster'} (roster hashes: {len(protected)})")
    return 0 if ok else 1

def sha256_bytes(b): return hashlib.sha256(b).hexdigest()

def safe_name(key, name):
    """File name derived from the stable physical-copy key; never from remote text (no path traversal)."""
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", key)[:80]
    ext = os.path.splitext(name or "")[1]
    ext = ext if re.fullmatch(r"\.[A-Za-z0-9]{1,5}", ext or "") else ".bin"
    return stem + ext

def plan(register_dir, only_priority=False):
    """Ordered work list (priority copies first, then raw by value desc with unvalued last, then slabs by value desc).
    Raises on duplicate keys or a Drive file id shared by two specimens: two physical copies must never share a source file."""
    items = []
    with open(os.path.join(register_dir, "raw_register.csv"), newline="") as fh:
        for r in csv.DictReader(fh):
            if not r["drive_file_id"]: continue
            prio = r["public_serial"] in PRIORITY_RAW_SERIALS
            rank = int(r["rank_by_market_ref"]) if r["rank_by_market_ref"] else 10**9
            items.append(dict(kind="raw", key=r["specimen_uuid"], serial=r["public_serial"], source="drive", ref=r["drive_file_id"],
                              name=r["drive_file_name"], expected_sha256=(r["drive_source_sha256"] or "").lower(),
                              expected_sha256_origin="importer_ledger_source_sha256", expected_bytes=int(r["drive_bytes"] or 0),
                              order=(0 if prio else 1, rank, int(r["public_serial"])), priority=prio))
    with open(os.path.join(register_dir, "slab_register.csv"), newline="") as fh:
        for r in csv.DictReader(fh):
            prio = r["certification_number"] in PRIORITY_CERTS
            paths = [p for p in r["image_storage_paths"].split("|") if p]
            shas = r["image_sha256s"].split("|") if r["image_sha256s"] else []
            for i, p in enumerate(paths):
                items.append(dict(kind="slab", key=f'{r["slab_uuid"]}#{i}', cert=r["certification_number"], source="supabase", ref=p,
                                  name=os.path.basename(p), expected_sha256=(shas[i] if i < len(shas) else "").lower(),
                                  expected_sha256_origin="storage_record_sha256", expected_bytes=0,
                                  order=(0 if prio else 2, int(r["rank_by_value"]), i), priority=prio))
    keys, refs = set(), {}
    for it in items:
        if it["key"] in keys: raise ValueError("duplicate physical-copy key " + it["key"])
        keys.add(it["key"])
        if refs.setdefault((it["source"], it["ref"]), it["key"]) != it["key"]:
            raise ValueError("source file shared by two keys: " + it["ref"])
    items.sort(key=lambda x: x["order"])
    return [i for i in items if i["priority"]] if only_priority else items

def request_for(item, env):
    if item["source"] == "drive":
        base = env.get("DRIVE_API_BASE") or "https://www.googleapis.com"
        url = f"{base.rstrip('/')}/drive/v3/files/{urllib.parse.quote(item['ref'])}?alt=media&supportsAllDrives=true"
        hdr = {"Authorization": "Bearer " + env["GDRIVE_ACCESS_TOKEN"]}
    else:
        bucket, _, path = item["ref"].partition("/")
        url = f"{env['SUPABASE_URL'].rstrip('/')}/storage/v1/object/{bucket}/{urllib.parse.quote(path)}"
        hdr = {"Authorization": "Bearer " + env["SUPABASE_READ_KEY"], "apikey": env["SUPABASE_READ_KEY"]}
    return urllib.request.Request(url, headers=hdr)

def download(item, env, part_path, retries=3):
    """Stream to part_path; return (bytes_written, sha256). Raises on short reads; retries 429/5xx and network errors."""
    last = None
    for attempt in range(retries):
        try:
            h, n = hashlib.sha256(), 0
            with urllib.request.urlopen(request_for(item, env), timeout=120) as resp, open(part_path, "wb") as out:
                declared = resp.headers.get("Content-Length")
                while True:
                    chunk = resp.read(CHUNK)
                    if not chunk: break
                    out.write(chunk); h.update(chunk); n += len(chunk)
                out.flush(); os.fsync(out.fileno())
            if declared is not None and n != int(declared):
                raise OSError(f"short read {n} of {declared}")
            return n, h.hexdigest()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404) or attempt == retries - 1: raise
            last = e
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as e:  # incl. IncompleteRead
            last = e
            if attempt == retries - 1: raise
        time.sleep(min(2 ** attempt, 8))
    raise last  # pragma: no cover

def finalize(item, n, digest, out, part_path, protected=frozenset()):
    """Compare with the expected size/hash, move the file atomically into place (or quarantine) and build the record."""
    exp = item["expected_sha256"]
    if digest in protected: status = "PROTECTED_ROSTER_MATCH"  # quarantined, never measured
    elif exp and digest != exp: status = "HASH_MISMATCH"
    elif item["expected_bytes"] and n != item["expected_bytes"]: status = "SIZE_MISMATCH"
    else: status = "OK" if exp else "OK_NO_EXPECTED_HASH"
    sub = os.path.join(out, "quarantine" if status not in DONE else item["kind"]); os.makedirs(sub, exist_ok=True)
    final = os.path.join(sub, safe_name(item["key"], item["name"]))
    os.replace(part_path, final)  # atomic on the same filesystem
    return {"key": item["key"], "physical_id": item["key"].split("#")[0], "kind": item["kind"], "serial": item.get("serial"),
            "cert": item.get("cert"), "file": os.path.relpath(final, out), "bytes": n, "sha256": digest,
            "expected_sha256": exp or None, "expected_sha256_origin": item["expected_sha256_origin"] if exp else None,
            "expected_bytes": item["expected_bytes"] or None, "status": status, "source": item["source"],
            "source_ref": item["ref"], "identity_verified": False, "orientation_verified": False,
            "acquired_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

def seal(rec):
    body = json.dumps(rec, sort_keys=True, separators=(",", ":"))
    return json.dumps(dict(rec, record_sha256=sha256_bytes(body.encode())), sort_keys=True)

def read_manifest(path):
    """Valid records only; returns (records, corrupt_line_count). A torn last line from a crash is skipped and counted."""
    recs, bad = [], 0
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if not line: continue
            try:
                r = json.loads(line); claimed = r.pop("record_sha256")
                if sha256_bytes(json.dumps(r, sort_keys=True, separators=(",", ":")).encode()) != claimed: raise ValueError
                recs.append(r)
            except (ValueError, KeyError, TypeError):
                bad += 1
    return recs, bad

def append_record(path, rec):
    with open(path, "a") as fh:
        fh.write(seal(rec) + "\n"); fh.flush(); os.fsync(fh.fileno())

def still_valid(rec, out, rehash):
    p = os.path.join(out, rec.get("file", ""))
    if not os.path.isfile(p) or os.path.getsize(p) != rec.get("bytes"): return False
    if rehash:
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for c in iter(lambda: fh.read(CHUNK), b""): h.update(c)
        return h.hexdigest() == rec.get("sha256")
    return True

def run(items, out, env, verify_existing=False, protected=frozenset()):
    os.makedirs(out, exist_ok=True)
    manifest = os.path.join(out, "acquisition_manifest.jsonl")
    recs, corrupt = read_manifest(manifest)
    latest = {r["key"]: r for r in recs}
    todo = [i for i in items if not (i["key"] in latest and latest[i["key"]]["status"] in TERMINAL
                                     and (latest[i["key"]]["status"] not in DONE or still_valid(latest[i["key"]], out, verify_existing)))]
    results = []
    for it in todo:
        need = "GDRIVE_ACCESS_TOKEN" if it["source"] == "drive" else "SUPABASE_READ_KEY"
        if not env.get(need): raise SystemExit(f"missing environment variable {need}")
        part = os.path.join(out, ".downloading.part")
        os.makedirs(out, exist_ok=True)
        try:
            n, digest = download(it, env, part)
            rec = finalize(it, n, digest, out, part, protected)
        except urllib.error.HTTPError as e:
            rec = {"key": it["key"], "status": "MISSING_AT_SOURCE" if e.code == 404 else "FETCH_FAILED", "http_status": e.code, "source_ref": it["ref"]}
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            rec = {"key": it["key"], "status": "FETCH_FAILED", "error": type(e).__name__, "source_ref": it["ref"]}
        finally:
            if os.path.exists(part): os.remove(part)
        append_record(manifest, rec); results.append(rec)
    recs, corrupt = read_manifest(manifest)
    final = {r["key"]: r for r in recs}
    seen = {}
    dup = []
    for r in final.values():
        if r.get("sha256"):
            if r["sha256"] in seen: dup.append((seen[r["sha256"]], r["key"]))
            seen[r["sha256"]] = r["key"]
    summary = {"planned": len(items), "attempted_now": len(todo), "corrupt_manifest_lines": corrupt,
               "by_status": {s: sum(1 for k in (i["key"] for i in items) if final.get(k, {}).get("status") == s) for s in
                             sorted({r["status"] for r in final.values()})},
               "not_yet_acquired": sum(1 for i in items if final.get(i["key"], {}).get("status") not in DONE),
               "duplicate_content_across_keys": dup}
    return summary

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--register-dir"); ap.add_argument("--out")
    ap.add_argument("--selftest", metavar="ROSTER", help="with --selftest-file: prove a known original is quarantined by ROSTER")
    ap.add_argument("--selftest-file", metavar="FILE")
    ap.add_argument("--only-priority", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--protected-roster", required=False, help="file of protected SHA-256s (GradeIQ roster+overlay); matches are quarantined")
    ap.add_argument("--verify-existing", action="store_true", help="re-hash files already acquired")
    a = ap.parse_args(argv)
    if a.selftest or a.selftest_file:
        if not (a.selftest and a.selftest_file): raise SystemExit("--selftest needs ROSTER and --selftest-file")
        return selftest(a.selftest, a.selftest_file)
    if not (a.register_dir and a.out): raise SystemExit("--register-dir and --out are required")
    guard_credentials(os.environ)
    if not a.dry_run and not a.protected_roster:
        raise SystemExit("refusing to start: --protected-roster is required for real acquisition (population separation)")
    protected = load_protected_roster(a.protected_roster) if a.protected_roster else frozenset()
    items = plan(a.register_dir, a.only_priority)
    if a.dry_run:
        print(f"{len(items)} planned")
        for i in items[:20]: print(i["kind"], i.get("serial") or i.get("cert"), i["source"], i["name"])
        return 0
    env = {k: os.environ.get(k, "") for k in ("GDRIVE_ACCESS_TOKEN", "SUPABASE_URL", "SUPABASE_READ_KEY", "DRIVE_API_BASE")}
    s = run(items, a.out, env, a.verify_existing, protected)
    print(json.dumps(s, indent=1))
    return 0 if s["not_yet_acquired"] == 0 and not s["corrupt_manifest_lines"] and not any(
        k not in DONE for k in s["by_status"]) else 1

if __name__ == "__main__":
    sys.exit(main())
