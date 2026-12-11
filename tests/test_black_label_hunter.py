import csv, hashlib, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools", "black_label_hunter"))
import acquire_images as A
import build_registers as B
REG = os.path.join(os.path.dirname(__file__), "..", "data", "black_label_hunter")

class Plan(unittest.TestCase):
    def test_inventory_counts_and_priority_first(self):
        items = A.plan(REG)
        raws = [i for i in items if i["kind"] == "raw"]; slabs = [i for i in items if i["kind"] == "slab"]
        self.assertEqual(len(raws), 1293); self.assertEqual(len({i["key"] for i in raws}), 1293)
        self.assertEqual(len({i["key"] for i in slabs}), len(slabs)); self.assertGreaterEqual(len(slabs), 894)
        head = items[: sum(1 for i in items if i["priority"])]
        self.assertTrue(all(i["priority"] for i in head))
        self.assertEqual({i.get("serial") for i in head if i["kind"] == "raw"}, A.PRIORITY_RAW_SERIALS)
        self.assertEqual({i.get("cert") for i in head if i["kind"] == "slab"}, A.PRIORITY_CERTS)

    def test_six_candidates_and_tie_are_distinct_physical_copies(self):
        rows = {r["public_serial"]: r for r in csv.DictReader(open(os.path.join(REG, "raw_register.csv")))}
        ids = {rows[s]["specimen_uuid"] for s in ("152", "771", "772", "786")}
        self.assertEqual(len(ids), 4)
        self.assertEqual({rows[s]["rank_by_market_ref"] for s in ("152", "771", "772", "786")}, {"71"})
        self.assertEqual(rows["771"]["card_name"], "Eevee ex"); self.assertEqual(rows["282"]["card_name"], "Pikachu")

class Store(unittest.TestCase):
    def test_bytes_written_unmodified_and_hash_checked(self):
        data = b"\x89PNG-original-bytes"
        item = dict(kind="raw", key="k1", name="CARD-1.png", source="drive", ref="x", serial="1", expected_sha256=hashlib.sha256(data).hexdigest())
        with tempfile.TemporaryDirectory() as d:
            rec = A.store(item, data, d)
            self.assertEqual(rec["status"], "OK"); self.assertEqual(open(os.path.join(d, rec["file"]), "rb").read(), data)
            bad = A.store(dict(item, key="k2", expected_sha256="0" * 64), data, d)
            self.assertEqual(bad["status"], "HASH_MISMATCH")

class Axes(unittest.TestCase):
    def test_front_back_axis_rules(self):
        self.assertEqual(B.front_axis(49.3, 3.0), "CONSISTENT_WITH_50_50")
        self.assertEqual(B.front_axis(53.0, 1.0), "OBSERVED_OUTSIDE_50_50")
        self.assertEqual(B.back_axis(59.3, 5.6), "STRADDLES_55_45")      # Pikachu 282 back: unresolved, never a pass
        self.assertEqual(B.back_axis(52.0, 1.0), "CONSISTENT_WITH_55_45")
        self.assertEqual(B.back_axis(62.0, 1.0), "OBSERVED_OUTSIDE_55_45")

    def test_stored_share_formula_reproduced(self):  # Pikachu 282 front, stored bordersPx/sideUncertaintyPx
        L, R, uL, uR = 32.95, 33.83, 2.0, 2.0
        share = L / (L + R) * 100; pm = (R * uL + L * uR) / (L + R) ** 2 * 100
        self.assertAlmostEqual(share, 49.3, 1); self.assertAlmostEqual(pm, 3.0, 1)

if __name__ == "__main__":
    unittest.main()
