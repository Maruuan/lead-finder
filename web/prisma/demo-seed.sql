-- FICTIONAL demo data for the online demo (DEMO_MODE=true). Every clinic, person and number here is made up.
-- Runs only when the clinics table is empty, so it never touches real data.
DO $$
DECLARE
  src bigint; c bigint; b bigint; cp bigint; ct bigint; camp bigint;
  r record;
BEGIN
  IF EXISTS (SELECT 1 FROM clinics) THEN
    RAISE NOTICE 'demo seed skipped: clinics already present';
    RETURN;
  END IF;

  INSERT INTO sources (kind, note, captured_by, captured_at) VALUES ('import', 'DEMO: fictional sample data', 'demo-seed', now()) RETURNING id INTO src;

  FOR r IN SELECT * FROM (VALUES
    ('Nile Smile Dental (demo)',  'nile smile dental demo',  '{Dental}',        'nilesmile-demo.eg',  'Zamalek',          'Cairo',      30.0626, 31.2197, '+20220000101', 'qualified',   22,20,16,10,14),
    ('Al Shifa Derma (demo)',     'al shifa derma demo',     '{Dermatology}',   NULL,                 'Haram',            'Giza',       29.9870, 31.1400, '+20220000102', 'researching', 18,22,12, 8,13),
    ('Pharos Ortho (demo)',       'pharos ortho demo',       '{Orthopedics}',   'pharos-demo.eg',     'Raml',             'Alexandria', 31.2001, 29.9187, '+20330000103', 'new',         20,15,14, 6, 9),
    ('Delta Kids Clinic (demo)',  'delta kids clinic demo',  '{Pediatrics}',    NULL,                 'Mohandessin',      'Giza',       30.0570, 31.2000, '+20220000104', 'qualified',   21,21,15,12,13),
    ('Cairo Vision Eye (demo)',   'cairo vision eye demo',   '{Ophthalmology}', 'cairovision-demo.eg','Dokki',            'Giza',       30.0380, 31.2120, '+20220000105', 'new',         16,12,10, 7,12),
    ('Glow Aesthetic (demo)',     'glow aesthetic demo',     '{Dermatology}',   NULL,                 'Fifth Settlement', 'Cairo',      30.0074, 31.4913, '+20220000106', 'researching', 23,24,17, 9,14),
    ('Heliopolis Physio (demo)',  'heliopolis physio demo',  '{Physiotherapy}', 'heliophysio-demo.eg','Heliopolis',       'Cairo',      30.0911, 31.3220, '+20220000107', 'deprioritized',10, 8, 6, 5,10),
    ('Smouha Dental Care (demo)', 'smouha dental care demo', '{Dental}',        NULL,                 'Smouha',           'Alexandria', 31.2156, 29.9553, '+20330000108', 'new',         17,19,11, 7, 8),
    ('Maadi Women Health (demo)', 'maadi women health demo', '{Gynecology}',    'mwh-demo.eg',        'Maadi',            'Cairo',      29.9602, 31.2569, '+20220000109', 'qualified',   24,18,18,11,15),
    ('October Fertility (demo)',  'october fertility demo',  '{Fertility}',     NULL,                 '6th of October',   'Giza',       29.9720, 30.9440, '+20220000110', 'new',         19,16,13, 6, 9)
  ) AS t(name, norm, spec, dom, area, city, lat, lng, phone, status, s1, s2, s3, s4, s5)
  LOOP
    INSERT INTO clinics (name, name_normalized, specialties, website, website_domain, status, owner_notes, source_id, created_at, updated_at)
      VALUES (r.name, r.norm, r.spec::text[], CASE WHEN r.dom IS NULL THEN NULL ELSE 'https://' || r.dom END, r.dom, r.status::clinic_status, '', src, now(), now())
      RETURNING id INTO c;
    INSERT INTO branches (clinic_id, name, address, area, city, lat, lng, public_phone, source_id, created_at, updated_at)
      VALUES (c, r.area, 'Demo street ' || c, r.area, r.city, r.lat, r.lng, r.phone, src, now(), now()) RETURNING id INTO b;
    INSERT INTO contact_points (clinic_id, channel, value, value_hash, is_business_listing, data_class, source_id, created_at)
      VALUES (c, 'phone', r.phone, encode(sha256(convert_to('phone:' || r.phone, 'UTF8')), 'hex'), true, 'B', src, now());
    INSERT INTO lead_scores (clinic_id, commercial, marketing_opportunity, scale_growth, decision_maker_access, geography, total, band, rationale, computed_at)
      VALUES (c, r.s1, r.s2, r.s3, r.s4, r.s5, r.s1 + r.s2 + r.s3 + r.s4 + r.s5,
              CASE WHEN r.s1+r.s2+r.s3+r.s4+r.s5 >= 80 THEN '80+' WHEN r.s1+r.s2+r.s3+r.s4+r.s5 >= 60 THEN '60-79'
                   WHEN r.s1+r.s2+r.s3+r.s4+r.s5 >= 40 THEN '40-59' ELSE '<40' END,
              '{"note": "Demo score — fictional"}', now());
  END LOOP;

  -- A person (personal data, class P) with an evidenced permission from a field visit.
  SELECT id INTO c FROM clinics WHERE name_normalized = 'nile smile dental demo';
  INSERT INTO contacts (clinic_id, full_name, role, role_verified, verification_method, data_class, source_id, created_at, updated_at)
    VALUES (c, 'Dr. Demo Person', 'Owner', true, 'met during field visit', 'P', src, now(), now()) RETURNING id INTO ct;
  INSERT INTO contact_points (clinic_id, contact_id, channel, value, value_hash, is_business_listing, data_class, source_id, created_at)
    VALUES (c, ct, 'email', 'owner@nilesmile-demo.eg', encode(sha256(convert_to('email:owner@nilesmile-demo.eg', 'UTF8')), 'hex'), false, 'P', src, now())
    RETURNING id INTO cp;
  INSERT INTO permissions (contact_point_id, channel, purpose, method, obtained_at, evidence_text, scope, recorded_by, status, created_at)
    VALUES (cp, 'email', 'Send Menes Lab introduction and proposal', 'field_visit', now() - interval '3 days',
            'DEMO: Owner agreed during visit to receive one email with our case studies.', 'Menes Lab services', 'demo-seed', 'active', now());

  -- Field visits: one done (decision-maker met), two planned.
  INSERT INTO field_visits (clinic_id, branch_id, assigned_to, planned_for, route_cluster, status, outcome, person_reached, next_action, follow_up_on, notes, created_at, updated_at)
    SELECT c, (SELECT id FROM branches WHERE clinic_id = c LIMIT 1), 'founder', current_date - 3, 'Zamalek/Dokki', 'done', 'decision_maker_met',
           'Dr. Demo Person (owner)', 'Send case studies by email', current_date + 4, 'DEMO visit notes', now(), now();
  INSERT INTO field_visits (clinic_id, branch_id, assigned_to, planned_for, route_cluster, status, notes, created_at, updated_at)
    SELECT cl.id, br.id, 'founder', current_date + 2, 'Giza west', 'planned', '', now(), now()
    FROM clinics cl JOIN branches br ON br.clinic_id = cl.id WHERE cl.name_normalized IN ('delta kids clinic demo', 'october fertility demo');

  -- Pipeline + approvals + interactions.
  INSERT INTO opportunities (clinic_id, source_channel, stage, value_egp, owner, created_at, updated_at)
    SELECT id, 'field', 'meeting', 40000, 'founder', now(), now() FROM clinics WHERE name_normalized = 'nile smile dental demo';
  INSERT INTO opportunities (clinic_id, source_channel, stage, value_egp, owner, created_at, updated_at)
    SELECT id, 'remote', 'qualified', 40000, 'founder', now(), now() FROM clinics WHERE name_normalized = 'maadi women health demo';
  INSERT INTO approvals (type, subject_ref, prepared_context, recommended_action, status, created_at)
    SELECT 'opportunity', 'opportunity:' || o.id, '{"summary": "DEMO: owner met in person, interested in a content audit"}', 'Approve a 30-min meeting', 'pending', now()
    FROM opportunities o JOIN clinics cl ON cl.id = o.clinic_id WHERE cl.name_normalized = 'nile smile dental demo';
  INSERT INTO interactions (clinic_id, contact_id, channel, direction, summary, occurred_at)
    VALUES (c, ct, 'visit', 'out', 'DEMO: visited branch, met the owner, agreed to receive case studies', now() - interval '3 days');

  -- A draft campaign (nothing can be sent: sending is off and nothing is approved).
  INSERT INTO campaigns (name, channel, targeting_rules, status, created_at, updated_at)
    VALUES ('DEMO: Dental clinics Cairo — intro', 'email', '{"specialty": "Dental", "city": "Cairo"}', 'draft', now(), now()) RETURNING id INTO camp;
  INSERT INTO campaign_templates (campaign_id, version, language, body, variables, status, created_at)
    VALUES (camp, 1, 'en', 'Hello {{clinic}}, thank you for meeting us…', '{clinic}', 'draft', now());

  -- Do-not-contact entry and audit trail.
  INSERT INTO suppression_list (scope, value_hash, reason, source, created_at)
    VALUES ('contact_point', encode(sha256(convert_to('phone:+20220000999', 'UTF8')), 'hex'), 'requested_no_contact', 'DEMO: phone call', now());
  INSERT INTO audit_logs (actor, action, entity, entity_id, after, at)
    VALUES ('demo-seed', 'demo_data_loaded', 'source', src::text, '{"clinics": 10}', now());
END $$;
