-- Read-only queries used to build data/black_label_hunter/*.csv (gcv-production). Dump each result to a file and pass it to
-- tools/black_label_hunter/build_registers.py. Output aliases must match; do not add write statements.
-- RAW (1,293 active specimens) -- latest measurement per face, current assessment and valuation:
with m as (select distinct on (specimen_id, face) * from cvp_raw_centering_measurements order by specimen_id, face, method_version desc, created_at desc)
select s.public_serial sn, s.id::text sid, s.display_code dc, a.card_name nm, a.card_number no, a.set_name st, a.language lg, a.finish fn, a.variant vr, lower(a.card_type) ct, p.outcome_code oc, v.market_reference_cents mr, v.fmv_status fm,
 f.status fs, f.reason fr, f.horizontal_near_percent fh, f.vertical_near_percent fv, f.horizontal_interval_points fhi, f.vertical_interval_points fvi, f.image_sha256 fsha, f.geometry->'bordersPx' fb, f.geometry->'sideUncertaintyPx' fu,
 b.status bs, b.reason br, b.horizontal_near_percent bh, b.vertical_near_percent bv, b.horizontal_interval_points bhi, b.vertical_interval_points bvi, b.image_sha256 bsha, b.geometry->'bordersPx' bb, b.geometry->'sideUncertaintyPx' bu,
 s.public_front_path fpath, s.public_back_path bpath
from cvp_card_specimens s join cvp_raw_card_pipeline p on p.specimen_id=s.id left join cvp_raw_card_assessments a on a.id=p.current_assessment_id left join cvp_raw_card_valuations v on v.id=p.current_valuation_id
left join m f on f.specimen_id=s.id and f.face='FRONT' left join m b on b.specimen_id=s.id and b.face='BACK'
where s.inventory_kind='RAW' and s.status='ACTIVE' order by s.public_serial;
-- DRIVE originals (one scanner PNG per raw specimen):
select s.public_serial sn, l.drive_file_id did, l.drive_file_name dn, l.byte_size dbytes, l.source_sha256 dsha from cvp_drive_file_ledger l join cvp_card_specimens s on s.id=l.specimen_id order by 1;
-- SLABS (CGC Pristine 10 + PSA 10):
select id::text sid, inventory_code ic, certification_number cert, actual_grader::text gr, exact_grade g, grade_designation gd, card_name nm, card_number no, set_name st, coalesce(language_norm,language) lg, finish fn, variation vr, edition ed, final_value_cents fv, final_value_kind::text fk, pricecharting_value_cents pc from cvp_slabs where (actual_grader::text='CGC' and exact_grade='10' and grade_designation='PRISTINE') or (actual_grader::text='PSA' and exact_grade='10') order by final_value_cents desc nulls last;
-- SLAB IMAGES:
select sl.id::text sid, i.side, i.bucket||'/'||i.object_path path, i.byte_size bytes, i.sha256 sha, i.mime_type mt, i.image_source src from cvp_slabs sl join cvp_slab_images i on i.slab_id=sl.id where (sl.actual_grader::text='CGC' and sl.exact_grade='10' and sl.grade_designation='PRISTINE') or (sl.actual_grader::text='PSA' and sl.exact_grade='10') order by 1, i.created_at;
