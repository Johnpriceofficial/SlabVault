#!/usr/bin/env python3
"""Resumable, read-only acquisition of original card images for the Black Label Hunter (run on an AUTHORIZED machine).

Sources (nothing is modified remotely):
  raw cards  -> original scanner PNG in Google Drive      (drive_file_id in raw_register.csv)
  slabs      -> CGC-API cert images in Supabase Storage   (image_storage_paths in slab_register.csv, bucket/path)
Credentials come ONLY from the environment and are never written to disk or logged:
  GDRIVE_ACCESS_TOKEN   OAuth access token with drive.readonly
  SUPABASE_URL          https://<ref>.supabase.co
  SUPABASE_SERVICE_KEY  service-role key (read-only use here)
Every file is hashed with SHA-256 and compared with the hash on record; a mismatch is recorded, never silently accepted.
Originals are saved byte-for-byte. State lives in OUT/acquisition_manifest.jsonl, so a rerun skips finished items.

  python3 -I acquire_images.py --register-dir data/black_label_hunter --out ./originals [--limit N] [--only-priority] [--dry-run]
"""
import argparse, csv, hashlib, json, os, sys, time, urllib.error, urllib.parse, urllib.request

PRIORITY_RAW_SERIALS = {"152", "771", "772", "786", "282", "301"}      # Eevee ex 174 tie, Pikachu, Abomasnow (all-axes-consistent on stored data)
PRIORITY_CERTS = {"6272795009", "6228927021", "6228927022", "6161798138"}

def sha256_bytes(b): return hashlib.sha256(b).hexdigest()

def plan(register_dir, only_priority=False):
    """Ordered work list: priority copies first, then raw by value desc (unvalued last), then slabs by value desc."""
    items = []
    with open(os.path.join(register_dir, "raw_register.csv"), newline="") as fh:
        for r in csv.DictReader(fh):
            if not r["drive_file_id"]: continue
            prio = r["public_serial"] in PRIORITY_RAW_SERIALS
            rank = int(r["rank_by_market_ref"]) if r["rank_by_market_ref"] else 10**9
            items.append(dict(kind="raw", key=r["specimen_uuid"], serial=r["public_serial"], source="drive", ref=r["drive_file_id"],
                              name=r["drive_file_name"], expected_sha256=r["drive_source_sha256"], expected_bytes=int(r["drive_bytes"] or 0),
                              order=(0 if prio else 1, rank, int(r["public_serial"])), priority=prio))
    with open(os.path.join(register_dir, "slab_register.csv"), newline="") as fh:
        for r in csv.DictReader(fh):
            prio = r["certification_number"] in PRIORITY_CERTS
            paths = [p for p in r["image_storage_paths"].split("|") if p]
            shas = r["image_sha256s"].split("|") if r["image_sha256s"] else []
            for i, p in enumerate(paths):
                items.append(dict(kind="slab", key=f'{r["slab_uuid"]}#{i}', cert=r["certification_number"], source="supabase", ref=p,
                                  name=os.path.basename(p), expected_sha256=shas[i] if i < len(shas) else "", expected_bytes=0,
                                  order=(0 if prio else 2, int(r["rank_by_value"]), i), priority=prio))
    items.sort(key=lambda x: x["order"])
    return [i for i in items if i["priority"]] if only_priority else items

def fetch(item, env):
    if item["source"] == "drive":
        url = f"https://www.googleapis.com/drive/v3/files/{urllib.parse.quote(item['ref'])}?alt=media&supportsAllDrives=true"
        hdr = {"Authorization": "Bearer " + env["GDRIVE_ACCESS_TOKEN"]}
    else:
        bucket, _, path = item["ref"].partition("/")
        url = f"{env['SUPABASE_URL'].rstrip('/')}/storage/v1/object/{bucket}/{urllib.parse.quote(path)}"
        hdr = {"Authorization": "Bearer " + env["SUPABASE_SERVICE_KEY"], "apikey": env["SUPABASE_SERVICE_KEY"]}
    with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=120) as resp:
        return resp.read()

def done_keys(manifest):
    keys = set()
    if os.path.exists(manifest):
        for line in open(manifest):
            try:
                rec = json.loads(line)
                if rec.get("status") in ("OK", "HASH_MISMATCH"): keys.add(rec["key"])
            except ValueError: pass
    return keys

def store(item, data, out):
    """Write the bytes unmodified and return the manifest record (hash compared with the recorded one)."""
    digest = sha256_bytes(data)
    exp = (item["expected_sha256"] or "").lower()
    status = "OK" if (not exp or digest == exp) else "HASH_MISMATCH"
    sub = os.path.join(out, item["kind"]); os.makedirs(sub, exist_ok=True)
    fname = f'{item["key"].replace("#", "_")}__{item["name"]}'
    path = os.path.join(sub, fname)
    with open(path, "wb") as fh: fh.write(data)
    return {"key": item["key"], "kind": item["kind"], "serial": item.get("serial"), "cert": item.get("cert"), "file": os.path.relpath(path, out),
            "bytes": len(data), "sha256": digest, "expected_sha256": exp or None, "hash_check": "NO_EXPECTED_HASH" if not exp else status,
            "source": item["source"], "source_ref": item["ref"], "status": status, "acquired_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--register-dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--only-priority", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    items = plan(a.register_dir, a.only_priority)
    os.makedirs(a.out, exist_ok=True)
    manifest = os.path.join(a.out, "acquisition_manifest.jsonl")
    todo = [i for i in items if i["key"] not in done_keys(manifest)]
    if a.limit: todo = todo[: a.limit]
    print(f"{len(items)} planned, {len(todo)} to do")
    if a.dry_run:
        for i in todo[:20]: print(i["kind"], i.get("serial") or i.get("cert"), i["source"], i["name"])
        return 0
    env = {k: os.environ.get(k, "") for k in ("GDRIVE_ACCESS_TOKEN", "SUPABASE_URL", "SUPABASE_SERVICE_KEY")}
    for it in todo:
        need = "GDRIVE_ACCESS_TOKEN" if it["source"] == "drive" else "SUPABASE_SERVICE_KEY"
        if not env[need]: sys.exit(f"missing environment variable {need}")
        try:
            rec = store(it, fetch(it, env), a.out)
        except (urllib.error.URLError, OSError) as e:
            rec = {"key": it["key"], "status": "FETCH_FAILED", "error": type(e).__name__, "source_ref": it["ref"]}
        with open(manifest, "a") as fh: fh.write(json.dumps(rec) + "\n")
        print(rec["status"], it["key"])
    return 0

if __name__ == "__main__":
    sys.exit(main())
