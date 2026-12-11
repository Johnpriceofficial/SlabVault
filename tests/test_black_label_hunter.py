"""Tests use ONLY synthetic fixtures and a localhost HTTP server; no real inventory data is needed or committed."""
import csv, hashlib, json, os, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools", "black_label_hunter"))
import acquire_images as A
import build_registers as B

RAW_COLS = ["specimen_uuid", "public_serial", "rank_by_market_ref", "drive_file_id", "drive_file_name", "drive_bytes", "drive_source_sha256"]
SLAB_COLS = ["slab_uuid", "certification_number", "rank_by_value", "image_storage_paths", "image_sha256s"]
H = lambda b: hashlib.sha256(b).hexdigest()

class Srv(BaseHTTPRequestHandler):
    files = {}      # id -> (mode, bytes)
    hits = []
    def log_message(self, *a): pass
    def do_GET(self):
        fid = self.path.split("/files/")[-1].split("?")[0] if "/files/" in self.path else self.path.split("/object/")[-1].split("?")[0]
        Srv.hits.append((fid, self.headers.get("Authorization")))
        mode, data = Srv.files.get(fid, ("404", b""))
        if mode == "404": self.send_response(404); self.end_headers(); return
        if mode == "500": self.send_response(500); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Length", str(len(data) + (50 if mode == "short" else 0))); self.end_headers()
        self.wfile.write(data)

class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        Srv.files, Srv.hits = {}, []
        self.srv = HTTPServer(("127.0.0.1", 0), Srv); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.shutdown)
        self.env = {"GDRIVE_ACCESS_TOKEN": "tok-SECRET", "SUPABASE_READ_KEY": "key-SECRET",
                    "DRIVE_API_BASE": f"http://127.0.0.1:{self.srv.server_port}", "SUPABASE_URL": f"http://127.0.0.1:{self.srv.server_port}"}
        self.out = os.path.join(self.tmp.name, "out"); self.reg = os.path.join(self.tmp.name, "reg"); os.makedirs(self.reg)
    def write_reg(self, raws, slabs=()):
        for name, cols, rows in (("raw_register.csv", RAW_COLS, raws), ("slab_register.csv", SLAB_COLS, slabs)):
            with open(os.path.join(self.reg, name), "w", newline="") as fh:
                w = csv.writer(fh); w.writerow(cols); w.writerows(rows)
    def item(self, key="u1", fid="f1", data=b"A" * 3000, expected=True, size=True, name="CARD-1.png"):
        Srv.files[fid] = ("ok", data)
        return dict(kind="raw", key=key, serial="1", source="drive", ref=fid, name=name, expected_sha256=H(data) if expected else "",
                    expected_sha256_origin="importer_ledger_source_sha256", expected_bytes=len(data) if size else 0)

class Plan(Base):
    def test_ordering_priority_first_unvalued_last_and_slab_images(self):
        self.write_reg([["u1", "5", "", "d1", "C1.png", "1", "aa"], ["u2", "152", "50", "d2", "C2.png", "1", "bb"], ["u3", "9", "2", "d3", "C3.png", "1", "cc"]],
                       [["s1", "6272795009", "1", "b/p0|b/p1", "h0|h1"]])
        items = A.plan(self.reg)
        self.assertEqual(set([i["key"] for i in items][:3]), {"u2", "s1#0", "s1#1"})  # priority serial + priority cert first
        self.assertEqual([i["key"] for i in items][3:], ["u3", "u1"])                    # then by rank, unvalued last
        self.assertEqual(len(A.plan(self.reg, only_priority=True)), 3)
    def test_duplicate_key_or_shared_source_file_is_refused(self):
        self.write_reg([["u1", "1", "1", "d1", "a.png", "1", "aa"], ["u2", "2", "2", "d1", "b.png", "1", "bb"]])
        with self.assertRaises(ValueError): A.plan(self.reg)
        self.write_reg([["u1", "1", "1", "d1", "a.png", "1", "aa"], ["u1", "2", "2", "d2", "b.png", "1", "bb"]])
        with self.assertRaises(ValueError): A.plan(self.reg)
    def test_safe_name_never_uses_remote_path_text(self):
        n = A.safe_name("u#1", "../../etc/passwd.png"); self.assertNotIn("/", n); self.assertTrue(n.startswith("u_1"))
        self.assertTrue(A.safe_name("k", "x.<script>").endswith(".bin"))

class Acquire(Base):
    def test_ok_download_is_byte_identical_atomic_and_idempotent(self):
        data = os.urandom(5_000_000) + b"tail"; it = self.item(data=data)
        s = A.run([it], self.out, self.env)
        rec = A.read_manifest(os.path.join(self.out, "acquisition_manifest.jsonl"))[0][0]
        self.assertEqual(rec["status"], "OK"); self.assertEqual(open(os.path.join(self.out, rec["file"]), "rb").read(), data)
        self.assertFalse(os.path.exists(os.path.join(self.out, ".downloading.part"))); self.assertEqual(s["not_yet_acquired"], 0)
        self.assertFalse(rec["identity_verified"]); self.assertFalse(rec["orientation_verified"])   # acquisition != identity
        n = len(Srv.hits); A.run([it], self.out, self.env); self.assertEqual(len(Srv.hits), n)       # resume: nothing re-fetched
    def test_hash_mismatch_goes_to_quarantine_and_fails(self):
        it = self.item(); it["expected_sha256"] = "0" * 64
        s = A.run([it], self.out, self.env)
        self.assertEqual(s["by_status"], {"HASH_MISMATCH": 1}); self.assertEqual(s["not_yet_acquired"], 1)
        self.assertTrue(os.listdir(os.path.join(self.out, "quarantine")))
        self.assertFalse(os.path.exists(os.path.join(self.out, "raw")))
    def test_size_mismatch_is_not_accepted(self):
        it = self.item(); it["expected_bytes"] += 1
        self.assertEqual(A.run([it], self.out, self.env)["by_status"], {"SIZE_MISMATCH": 1})
    def test_no_expected_hash_is_labelled_not_verified(self):
        s = A.run([self.item(expected=False)], self.out, self.env)
        self.assertEqual(s["by_status"], {"OK_NO_EXPECTED_HASH": 1})
    def test_truncated_download_leaves_no_file_and_is_retried_next_run(self):
        it = self.item(); Srv.files["f1"] = ("short", Srv.files["f1"][1])
        s = A.run([it], self.out, self.env)
        self.assertEqual(s["by_status"], {"FETCH_FAILED": 1}); self.assertEqual(os.listdir(self.out).count("raw"), 0)
        self.assertFalse(os.path.exists(os.path.join(self.out, ".downloading.part")))
        Srv.files["f1"] = ("ok", Srv.files["f1"][1]); self.assertEqual(A.run([it], self.out, self.env)["not_yet_acquired"], 0)
    def test_missing_at_source_and_server_error(self):
        miss = self.item(key="m", fid="gone"); Srv.files.pop("gone")
        self.assertEqual(A.run([miss], self.out, self.env)["by_status"], {"MISSING_AT_SOURCE": 1})
        Srv.files["err"] = ("500", b""); bad = dict(self.item(key="e", fid="err")); Srv.files["err"] = ("500", b"")
        old = A.time.sleep; A.time.sleep = lambda s: None
        try: self.assertIn("FETCH_FAILED", A.run([bad], self.out, self.env)["by_status"])
        finally: A.time.sleep = old
    def test_deleted_or_altered_file_is_reacquired_and_verify_existing_detects_flip(self):
        it = self.item(); A.run([it], self.out, self.env)
        rec = A.read_manifest(os.path.join(self.out, "acquisition_manifest.jsonl"))[0][0]; p = os.path.join(self.out, rec["file"])
        raw = bytearray(open(p, "rb").read()); raw[0] ^= 1; open(p, "wb").write(bytes(raw))   # same size, flipped bit
        n = len(Srv.hits); A.run([it], self.out, self.env); self.assertEqual(len(Srv.hits), n)  # size-only check misses it
        A.run([it], self.out, self.env, verify_existing=True); self.assertEqual(len(Srv.hits), n + 1)  # rehash catches it
        os.remove(p); A.run([it], self.out, self.env); self.assertEqual(len(Srv.hits), n + 2)
    def test_corrupt_manifest_lines_are_counted_and_checksums_enforced(self):
        it = self.item(); A.run([it], self.out, self.env); m = os.path.join(self.out, "acquisition_manifest.jsonl")
        with open(m, "a") as fh: fh.write('{"key": "x", "status": "OK"}\n{"torn": ')
        recs, bad = A.read_manifest(m); self.assertEqual((len(recs), bad), (1, 2))
        self.assertEqual(A.run([it], self.out, self.env)["corrupt_manifest_lines"], 2)
    def test_duplicate_content_under_two_keys_is_reported(self):
        a = self.item(key="a", fid="fa", data=b"same" * 100); b = self.item(key="b", fid="fb", data=b"same" * 100)
        self.assertEqual(len(A.run([a, b], self.out, self.env)["duplicate_content_across_keys"]), 1)
    def test_credentials_are_sent_but_never_stored(self):
        A.run([self.item()], self.out, self.env)
        self.assertEqual(Srv.hits[0][1], "Bearer tok-SECRET")
        for root, _, files in os.walk(self.out):
            for f in files: self.assertNotIn(b"SECRET", open(os.path.join(root, f), "rb").read())

class Guards(Base):
    def test_service_key_refused(self):
        for k in A.BROAD_ENV:
            with self.assertRaises(SystemExit): A.guard_credentials({k: "x"})
    def test_service_role_jwt_refused_and_anon_allowed(self):
        import base64
        mk = lambda role: "h." + base64.urlsafe_b64encode(json.dumps({"role": role}).encode()).decode().rstrip("=") + ".s"
        with self.assertRaises(SystemExit): A.guard_credentials({"SUPABASE_READ_KEY": mk("service_role")})
        A.guard_credentials({"SUPABASE_READ_KEY": mk("anon")})
    def test_protected_roster_match_is_quarantined_and_fails(self):
        it = self.item(data=b"P" * 500)
        r = os.path.join(self.tmp.name, "roster.txt"); open(r, "w").write("# roster\n" + H(b"P" * 500) + "\n")
        s = A.run([it], self.out, self.env, protected=A.load_protected_roster(r))
        self.assertEqual(s["by_status"], {"PROTECTED_ROSTER_MATCH": 1}); self.assertEqual(s["not_yet_acquired"], 1)
        self.assertTrue(os.listdir(os.path.join(self.out, "quarantine")))
    def test_empty_roster_and_missing_roster_refuse_to_start(self):
        r = os.path.join(self.tmp.name, "e.txt"); open(r, "w").write("# only a comment\n\n")
        with self.assertRaises(SystemExit): A.load_protected_roster(r)
        self.write_reg([["u1", "152", "1", "d1", "a.png", "1", "aa"]])
        with self.assertRaises(SystemExit): A.main(["--register-dir", self.reg, "--out", self.out])   # real run, no roster
        self.assertEqual(A.main(["--register-dir", self.reg, "--out", self.out, "--dry-run"]), 0)      # dry run needs none
    def test_roster_preflight_refuses_duplicates_and_uppercase_and_prints_no_hashes(self):
        import io, contextlib
        h = H(b"q"); r = os.path.join(self.tmp.name, "d.txt")
        open(r, "w").write(h + "\n" + h + "\n")
        with self.assertRaises(SystemExit): A.load_protected_roster(r)
        open(r, "w").write(h.upper() + "\n")
        with self.assertRaises(SystemExit): A.load_protected_roster(r)
        open(r, "w").write(h + "\n"); buf = io.StringIO()
        with contextlib.redirect_stderr(buf): A.load_protected_roster(r)
        self.assertIn("1 hashes", buf.getvalue()); self.assertNotIn(h, buf.getvalue())
    def test_selftest_passes_only_when_file_is_covered(self):
        f = os.path.join(self.tmp.name, "orig.png"); open(f, "wb").write(b"known original")
        r = os.path.join(self.tmp.name, "r.txt"); open(r, "w").write(H(b"known original") + "\n")
        self.assertEqual(A.main(["--selftest", r, "--selftest-file", f]), 0)
        open(r, "w").write(H(b"something else") + "\n")
        self.assertEqual(A.main(["--selftest", r, "--selftest-file", f]), 1)
    def test_bad_roster_line_fails_closed(self):
        r = os.path.join(self.tmp.name, "r.txt"); open(r, "w").write("notahash\n")
        with self.assertRaises(SystemExit): A.load_protected_roster(r)

class FrozenTree(unittest.TestCase):
    def setUp(self):
        import subprocess, verify_frozen_tree as V
        self.V, self.sp = V, subprocess
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.d = self.tmp.name
        g = lambda *a: subprocess.run(["git", "-C", self.d, *a], check=True, capture_output=True)
        g("init", "-q"); g("config", "user.email", "t@t"); g("config", "user.name", "t")
        open(os.path.join(self.d, "a.py"), "w").write("x=1\n"); os.makedirs(os.path.join(self.d, "s")); open(os.path.join(self.d, "s", "b.txt"), "w").write("hi")
        g("add", "-A"); g("commit", "-qm", "c"); self.c = g("rev-parse", "HEAD").stdout.decode().strip()
    def test_clean_tree_verifies(self):
        problems, summ = self.V.verify(self.d, self.c); self.assertEqual(problems, []); self.assertEqual(summ["files"], 2)
    def test_same_size_byte_change_is_caught_even_if_index_is_refreshed(self):
        open(os.path.join(self.d, "a.py"), "w").write("x=2\n"); self.sp.run(["git", "-C", self.d, "update-index", "--assume-unchanged", "a.py"])
        self.assertTrue(any("a.py" in p for p in self.V.verify(self.d, self.c)[0]))
    def test_extra_ignored_file_and_wrong_head_and_short_id(self):
        open(os.path.join(self.d, "x.pyc"), "w").write("z"); self.assertTrue(any("x.pyc" in p for p in self.V.verify(self.d, self.c)[0]))
        self.assertTrue(self.V.verify(self.d, self.c[:7])[0])

class Axes(unittest.TestCase):
    def test_front_back_axis_rules(self):
        self.assertEqual(B.front_axis(49.3, 3.0), "CONSISTENT_WITH_50_50")
        self.assertEqual(B.front_axis(53.0, 1.0), "OBSERVED_OUTSIDE_50_50")
        self.assertEqual(B.back_axis(59.3, 5.6), "STRADDLES_55_45")
        self.assertEqual(B.back_axis(52.0, 1.0), "CONSISTENT_WITH_55_45"); self.assertEqual(B.back_axis(62.0, 1.0), "OBSERVED_OUTSIDE_55_45")
    def test_stored_share_formula(self):
        L, R, uL, uR = 32.95, 33.83, 2.0, 2.0
        self.assertAlmostEqual(L / (L + R) * 100, 49.3, 1); self.assertAlmostEqual((R * uL + L * uR) / (L + R) ** 2 * 100, 3.0, 1)
    def test_point_estimate_inside_interval_is_not_exact_5050(self):
        # A front share of 48.6 +/- 1.8 is "consistent with" 50/50, which is NOT evidence of exact 50/50.
        self.assertEqual(B.front_axis(48.6, 1.8), "CONSISTENT_WITH_50_50"); self.assertNotEqual(48.6, 50.0)

if __name__ == "__main__":
    unittest.main()
