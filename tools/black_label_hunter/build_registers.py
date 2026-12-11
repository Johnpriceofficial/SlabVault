#!/usr/bin/env python3
"""Build the per-card Black Label Hunter registers from read-only gcv-production query dumps.

Usage: python3 -I build_registers.py RAW_DUMP SLAB_DUMP DRIVE_DUMP SLABIMG_DUMP OUTDIR
Each dump is the saved result of the SQL listed in docs/black-label-hunter/QUERIES.sql (JSON array, optionally
wrapped by the Supabase MCP <untrusted-data-...> tags). Nothing here writes to any database.

Interpretation of stored centering (verified by reproducing the stored numbers, see docs/black-label-hunter/ENGINE_FINDINGS.md):
  horizontal_near_percent = LEFT/(LEFT+RIGHT)*100, vertical_near_percent = TOP/(TOP+BOTTOM)*100  (NOT worse-side share)
  *_interval_points       = +/- percentage points, worst-case linear propagation of side pixel uncertainties.
Classifications are PRELIMINARY database triage of an unvalidated engine; nothing is disqualified by them.
"""
import csv, json, re, sys, os

def load(path):
    t = open(path, encoding="utf-8").read()
    try:
        w = json.loads(t)
        if isinstance(w, dict) and "result" in w: t = w["result"]
    except ValueError:
        pass
    m = re.search(r"<untrusted-data-[^>]+>\s*(\[.*\])\s*</untrusted-data", t, re.S)
    return json.loads(m.group(1) if m else t)

def f(x):
    return None if x in (None, "") else float(x)

def jd(x):
    return json.loads(x) if isinstance(x, str) else x

def front_axis(share, u):
    if share is None or u is None: return "NOT_MEASURED"
    return "CONSISTENT_WITH_50_50" if abs(share - 50) <= u else "OBSERVED_OUTSIDE_50_50"

def back_axis(share, u, limit=5.0):  # limit: worse side may be at most 55 => |share-50| <= 5
    if share is None or u is None: return "NOT_MEASURED"
    d = abs(share - 50)
    if d + u <= limit: return "CONSISTENT_WITH_55_45"
    if d - u > limit: return "OBSERVED_OUTSIDE_55_45"
    return "STRADDLES_55_45"

def face_state(status, reason):
    return {"MEASURED": None, "IMPRECISE": "IMPRECISE", "NOT_MEASURABLE": "NOT_MEASURABLE"}.get(status, "NO_RECORD")

def classify(r):
    fs, bs = r.get("fs"), r.get("bs")
    fa = [front_axis(f(r.get("fh")), f(r.get("fhi"))), front_axis(f(r.get("fv")), f(r.get("fvi")))] if fs == "MEASURED" else ["NOT_MEASURED"]*2
    ba = [back_axis(f(r.get("bh")), f(r.get("bhi"))), back_axis(f(r.get("bv")), f(r.get("bvi")))] if bs == "MEASURED" else ["NOT_MEASURED"]*2
    if fs != "MEASURED":
        prelim = "FRONT_UNRESOLVED_" + (fs or "NO_RECORD")
    elif any(a == "OBSERVED_OUTSIDE_50_50" for a in fa):
        prelim = "FRONT_OBSERVED_OUTSIDE_UNVALIDATED"
    elif bs != "MEASURED":
        prelim = "FRONT_CONSISTENT_BACK_UNRESOLVED_" + (bs or "NO_RECORD")
    elif any(a == "OBSERVED_OUTSIDE_55_45" for a in ba):
        prelim = "BACK_OBSERVED_OUTSIDE_UNVALIDATED"
    elif any(a == "STRADDLES_55_45" for a in ba):
        prelim = "BACK_STRADDLES_LIMIT"
    else:
        prelim = "POTENTIAL_CANDIDATE_ON_STORED_CENTERING"
    return fa, ba, prelim

def main(raw, slab, drive, slabimg, out):
    os.makedirs(out, exist_ok=True)
    raws = load(raw)
    dr = {d["sn"]: d for d in load(drive)}
    # valued ranking: market reference desc, ties share a rank (competition ranking); stable key = specimen uuid
    valued = sorted([r for r in raws if r.get("mr") is not None], key=lambda r: (-r["mr"], r["sn"]))
    rank, last, pos = {}, None, 0
    for i, r in enumerate(valued, 1):
        if r["mr"] != last: pos, last = i, r["mr"]
        rank[r["sn"]] = pos
    cols = ["specimen_uuid", "public_serial", "display_code", "rank_by_market_ref", "market_reference_usd", "fmv_status",
            "card_name", "card_number", "set_name", "language", "finish", "variant", "card_type", "identity_outcome",
            "front_status", "front_reason", "front_left_share", "front_top_share", "front_h_pm_pts", "front_v_pm_pts",
            "front_h_axis", "front_v_axis", "back_status", "back_reason", "back_left_share", "back_top_share",
            "back_h_pm_pts", "back_v_pm_pts", "back_h_axis", "back_v_axis", "preliminary_triage",
            "final_screening_status", "front_image_sha256", "back_image_sha256", "front_geometry_px", "back_geometry_px",
            "drive_file_id", "drive_file_name", "drive_bytes", "drive_source_sha256", "public_front_path", "public_back_path"]
    rows = []
    for r in sorted(raws, key=lambda r: (rank.get(r["sn"], 10**9), r["sn"])):
        fa, ba, prelim = classify(r)
        d = dr.get(r["sn"], {})
        rows.append([r["sid"], r["sn"], r.get("dc"), rank.get(r["sn"]), None if r.get("mr") is None else r["mr"]/100, r.get("fm"),
                     r.get("nm"), r.get("no"), r.get("st"), r.get("lg"), r.get("fn"), r.get("vr"), r.get("ct"), r.get("oc"),
                     r.get("fs"), r.get("fr"), r.get("fh"), r.get("fv"), r.get("fhi"), r.get("fvi"), fa[0], fa[1],
                     r.get("bs"), r.get("br"), r.get("bh"), r.get("bv"), r.get("bhi"), r.get("bvi"), ba[0], ba[1], prelim,
                     "INSUFFICIENT_EVIDENCE",  # no card has validated evidence; nothing is DISQUALIFIED by triage
                     r.get("fsha"), r.get("bsha"), json.dumps({"b": jd(r.get("fb")), "u": jd(r.get("fu"))}) if r.get("fb") else "",
                     json.dumps({"b": jd(r.get("bb")), "u": jd(r.get("bu"))}) if r.get("bb") else "",
                     d.get("did"), d.get("dn"), d.get("dbytes"), d.get("dsha"), r.get("fpath"), r.get("bpath")])
    with open(os.path.join(out, "raw_register.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(cols); w.writerows(rows)
    # slabs
    imgs = {}
    for i in load(slabimg): imgs.setdefault(i["sid"], []).append(i)
    slabs = load(slab)
    scols = ["slab_uuid", "inventory_code", "certification_number", "grader", "grade", "designation", "card_name", "card_number",
             "set_name", "language", "finish", "variation", "edition", "value_usd", "value_kind", "pricecharting_usd", "rank_by_value",
             "image_count", "image_storage_paths", "image_sha256s", "image_source", "final_screening_status"]
    srows = []
    for i, s in enumerate(slabs, 1):
        im = imgs.get(s["sid"], [])
        srows.append([s["sid"], s["ic"], s["cert"], s["gr"], s["g"], s["gd"], s["nm"], s["no"], s["st"], s["lg"], s["fn"], s["vr"], s["ed"],
                      None if s.get("fv") is None else s["fv"]/100, s.get("fk"), None if s.get("pc") is None else s["pc"]/100, i,
                      len(im), "|".join(x["path"] for x in im), "|".join(x["sha"] or "" for x in im),
                      "|".join(sorted({x["src"] or "" for x in im})), "INSUFFICIENT_EVIDENCE"])
    with open(os.path.join(out, "slab_register.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(scols); w.writerows(srows)
    print(len(rows), "raw rows;", len(srows), "slab rows;", sum(1 for r in rows if r[3] is None), "raw without market value")
    from collections import Counter
    print(Counter(r[cols.index("preliminary_triage")] for r in rows))

if __name__ == "__main__":
    main(*sys.argv[1:6])
