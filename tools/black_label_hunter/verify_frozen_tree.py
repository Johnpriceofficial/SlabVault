#!/usr/bin/env python3
"""Byte-level check that a working tree equals a frozen git commit. Read-only; prints no file contents.

  python3 -I verify_frozen_tree.py --repo ~/gradeiq-engine --commit 45bc3215e8b2a4cd5dffcae0ca5fc70ab6d2bf8d

Checks: HEAD is exactly the full commit id; for EVERY file in the commit's tree the on-disk bytes hash (git blob SHA-1,
recomputed from disk, not from the index) to the committed blob; no extra files exist on disk (untracked or ignored,
excluding .git); modes match. Prints the tree id and a SHA-256 over the sorted (mode, path, blob) listing.
Exit 0 only if everything matches. Does not prove the commit is the *right* reference; the owner supplies that id."""
import argparse, hashlib, os, re, subprocess, sys

def git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True).stdout

def verify(repo, commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit): return ["commit must be a full 40-hex id"], None
    problems = []
    head = git(repo, "rev-parse", "HEAD").decode().strip()
    if head != commit: problems.append(f"HEAD is {head}, expected {commit}")
    entries = []
    for rec in git(repo, "ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0"):
        if not rec: continue
        meta, path = rec.split(b"\t", 1); mode, typ, blob = meta.decode().split()
        entries.append((mode, path.decode("utf-8", "surrogateescape"), blob))
    expected = {p for _, p, _ in entries}
    for mode, path, blob in entries:
        full = os.path.join(repo, path)
        if mode == "160000": continue  # submodule pointer: not hashed here
        if mode == "120000":
            ok = os.path.islink(full) and subprocess.run(["git", "-C", repo, "hash-object", "--stdin"], input=os.readlink(full).encode(), capture_output=True).stdout.decode().strip() == blob
        elif not os.path.isfile(full) or os.path.islink(full): ok = False
        else:
            ok = git(repo, "hash-object", "--no-filters", "--", full).decode().strip() == blob
            if ok and ((mode == "100755") != bool(os.stat(full).st_mode & 0o111)): problems.append(f"mode differs: {path}")
        if not ok: problems.append(f"content differs or missing: {path}")
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d != ".git"]
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), repo)
            if rel not in expected: problems.append(f"extra file not in frozen tree: {rel}")
    listing = "".join(f"{m} {p} {b}\n" for m, p, b in sorted(entries, key=lambda e: e[1]))
    summary = {"tree": git(repo, "rev-parse", f"{commit}^{{tree}}").decode().strip(), "files": len(entries),
               "listing_sha256": hashlib.sha256(listing.encode("utf-8", "surrogateescape")).hexdigest()}
    return problems, summary

def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--repo", required=True); ap.add_argument("--commit", required=True)
    a = ap.parse_args(argv)
    problems, summary = verify(os.path.expanduser(a.repo), a.commit)
    print("summary:", summary)
    for p in problems[:50]: print("MISMATCH:", p)
    print("FROZEN_TREE_VERIFIED" if not problems else f"FROZEN_TREE_NOT_VERIFIED ({len(problems)} problems)")
    return 0 if not problems else 1

if __name__ == "__main__":
    sys.exit(main())
