-- Fictional DataStraw demo dataset. Dates and names below are sample data only.
-- Idempotent on organization resource codes and effective assignment keys.
BEGIN;

DO $$
DECLARE org_id uuid;
BEGIN
  SELECT id INTO org_id FROM organizations WHERE name = 'DataStraw Demo Operations' ORDER BY created_at LIMIT 1;
  IF org_id IS NULL THEN
    org_id := gen_random_uuid();
    INSERT INTO organizations (id, name, timezone, settings, created_at)
    VALUES (org_id, 'DataStraw Demo Operations', 'Asia/Kolkata', '{}'::json, now());
  END IF;

  INSERT INTO pods (id, organization_id, code, name, active) VALUES
    (gen_random_uuid(), org_id, 'POD-01', 'Customer Experience', true),
    (gen_random_uuid(), org_id, 'POD-02', 'Growth Operations', true),
    (gen_random_uuid(), org_id, 'POD-03', 'Retention & Care', true),
    (gen_random_uuid(), org_id, 'POD-04', 'Specialist Services', true)
  ON CONFLICT (organization_id, code) DO NOTHING;

  INSERT INTO processes (id, organization_id, code, name, description, required_skills, active) VALUES
    (gen_random_uuid(), org_id, 'CS', 'Customer Support', 'Customer service and issue resolution', '["cs"]'::json, true),
    (gen_random_uuid(), org_id, 'ACC', 'Abandoned Cart Conversions', 'Cart recovery and conversion support', '["acc"]'::json, true),
    (gen_random_uuid(), org_id, 'RET', 'Retention', 'Customer retention support', '["ret"]'::json, true),
    (gen_random_uuid(), org_id, 'NDR', 'Non-Delivery Report Management', 'Delivery exceptions and NDR handling', '["ndr"]'::json, true),
    (gen_random_uuid(), org_id, 'QA', 'Quality Assurance', 'Quality reviews and coaching', '["qa"]'::json, true),
    (gen_random_uuid(), org_id, 'BKO', 'Back Office Operations', 'Back office processing', '["bko"]'::json, true),
    (gen_random_uuid(), org_id, 'BIL', 'Billing Support', 'Billing questions and adjustments', '["bil"]'::json, true),
    (gen_random_uuid(), org_id, 'SOC', 'Social Care', 'Social channel support', '["soc"]'::json, true)
  ON CONFLICT (organization_id, code) DO NOTHING;

  INSERT INTO shifts (id, organization_id, code, name, start_time, end_time, break_minutes, active) VALUES
    (gen_random_uuid(), org_id, 'DAY', 'Day shift', '09:00', '17:00', 60, true),
    (gen_random_uuid(), org_id, 'EVE', 'Evening shift', '13:00', '21:00', 60, true),
    (gen_random_uuid(), org_id, 'CS-SHORT', 'UrbanWear CS window', '06:00', '08:00', 0, true),
    (gen_random_uuid(), org_id, 'ACC-SHORT', 'UrbanWear ACC window', '09:00', '11:00', 0, true),
    (gen_random_uuid(), org_id, 'NDR-SHORT', 'UrbanWear NDR window', '12:00', '14:00', 0, true),
    (gen_random_uuid(), org_id, 'NDR-LITE', 'NDR coverage window', '12:00', '14:00', 0, true)
  ON CONFLICT (organization_id, code) DO NOTHING;

  INSERT INTO brands (id, organization_id, code, name, description, timezone, calendar_days, holiday_policy, active) VALUES
    (gen_random_uuid(), org_id, 'URB', 'UrbanWear', 'Fictional 365-day single-resource multi-process example.', 'Asia/Kolkata', '[0,1,2,3,4,5,6]'::json, 'open', true),
    (gen_random_uuid(), org_id, 'NORTH', 'Northwind Goods', 'Shared customer support process; fictional holidays are closed.', 'Asia/Kolkata', '[0,1,2,3,4,5,6]'::json, 'closed', true),
    (gen_random_uuid(), org_id, 'LUMEN', 'Lumen Home', 'Sunday and fictional public holiday closure with CS calendar override.', 'Asia/Kolkata', '[0,1,2,3,4,5]'::json, 'closed', true),
    (gen_random_uuid(), org_id, 'CEDAR', 'Cedar & Salt', 'CS and NDR use different process calendars.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'closed', true),
    (gen_random_uuid(), org_id, 'MINT', 'Mint & Main', 'Fictional sample brand.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'open', true),
    (gen_random_uuid(), org_id, 'TERRA', 'TerraTrail', 'Fictional sample brand.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'closed', true),
    (gen_random_uuid(), org_id, 'BLOOM', 'Bloom Pantry', 'Fictional sample brand.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'open', true),
    (gen_random_uuid(), org_id, 'MELLOW', 'Mellow Living', 'Fictional sample brand.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'open', true),
    (gen_random_uuid(), org_id, 'PAPER', 'Paper Harbor', 'Fictional sample brand.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'closed', true),
    (gen_random_uuid(), org_id, 'CIRRUS', 'Cirrus Audio', 'Fictional sample brand.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'open', true),
    (gen_random_uuid(), org_id, 'SOLACE', 'Solace Care', 'Fictional sample brand.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'closed', true),
    (gen_random_uuid(), org_id, 'FABLE', 'Fable & Field', 'Fictional sample brand.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'open', true),
    (gen_random_uuid(), org_id, 'WILLOW', 'Willow Market', 'Fictional sample brand.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'closed', true),
    (gen_random_uuid(), org_id, 'NOVA', 'Nova Kitchen', 'Fictional sample brand.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'open', true),
    (gen_random_uuid(), org_id, 'ORBIT', 'Orbit Essentials', 'Fictional sample brand.', 'Asia/Kolkata', '[0,1,2,3,4]'::json, 'closed', true)
  ON CONFLICT (organization_id, code) DO NOTHING;

  INSERT INTO employees (id, organization_id, employee_code, full_name, email, job_title, status, pod_id, joining_date, max_weekly_hours, min_rest_hours, weekly_off_days, preferred_off_days, preferred_shift_ids, skills, active)
  SELECT gen_random_uuid(), org_id, v.code, v.full_name, v.code || '@example.test',
         CASE WHEN v.n IN (1,10,19,28) THEN 'Pod Lead' ELSE 'Operations Associate' END,
         'active', (SELECT id FROM pods WHERE organization_id = org_id AND code = 'POD-' || lpad((((v.n-1)%4)+1)::text, 2, '0')),
         date '2023-01-01', CASE WHEN v.n = 1 THEN 45 ELSE 40 END, CASE WHEN v.n = 1 THEN 1 ELSE 11 END,
         CASE WHEN v.n = 1 THEN '[]'::json WHEN v.n = 7 OR v.n = 9 THEN '[6]'::json ELSE '[5,6]'::json END,
         '[5]'::json, '[]'::json, v.skills::json, true
  FROM (VALUES
    (1,'DS-001','Aarav Mehta','["cs","acc","ndr"]'),(2,'DS-002','Aditi Rao','["cs"]'),
    (3,'DS-003','Kabir Shah','["cs"]'),(4,'DS-004','Mira Nair','["cs"]'),
    (5,'DS-005','Rohan Iyer','["cs"]'),(6,'DS-006','Ishita Sen','["cs"]'),
    (7,'DS-007','Dev Malhotra','["ndr"]'),(8,'DS-008','Anaya Das','["cs"]'),
    (9,'DS-009','Vivaan Kulkarni','["ndr"]'),(10,'DS-010','Sana Kapoor','["cs"]'),
    (11,'DS-011','Arjun Pillai','["acc"]'),(12,'DS-012','Kiara Bose','["ret"]'),
    (13,'DS-013','Neel Banerjee','["ndr"]'),(14,'DS-014','Tara Menon','["qa"]'),
    (15,'DS-015','Reyansh Gupta','["bko"]'),(16,'DS-016','Myra Joshi','["bil"]'),
    (17,'DS-017','Ishaan Bhat','["soc"]'),(18,'DS-018','Zoya Khan','["cs"]'),
    (19,'DS-019','Advik Sethi','["ret"]'),(20,'DS-020','Nisha Thomas','["bil"]'),
    (21,'DS-021','Dhruv Anand','["cs","acc","ndr","ret"]'),(22,'DS-022','Riya Chawla','["cs","acc","ndr","ret"]'),
    (23,'DS-023','Atharv Rao','["cs","acc","ndr","ret"]'),(24,'DS-024','Meera Krishnan','["cs","acc","ndr","ret"]'),
    (25,'DS-025','Arnav Dutta','["cs","acc","ndr","ret"]'),(26,'DS-026','Aanya Verma','["cs","acc","ndr","ret"]'),
    (27,'DS-027','Kian Fernandes','["cs","acc","ndr","ret"]'),(28,'DS-028','Sia Mukherjee','["cs","acc","ndr","ret"]'),
    (29,'DS-029','Parth Desai','["cs","acc","ndr","ret"]'),(30,'DS-030','Navya Reddy','["cs","acc","ndr","ret"]'),
    (31,'DS-031','Samir Roy','["cs","acc","ndr","ret"]'),(32,'DS-032','Aisha Qureshi','["cs","acc","ndr","ret"]'),
    (33,'DS-033','Ritvik Jain','["cs","acc","ndr","ret"]'),(34,'DS-034','Anvi Shetty','["cs","acc","ndr","ret"]'),
    (35,'DS-035','Yash Bansal','["cs","acc","ndr","ret"]'),(36,'DS-036','Diya Suresh','["cs","acc","ndr","ret"]')
  ) AS v(n,code,full_name,skills)
  ON CONFLICT (organization_id, employee_code) DO NOTHING;

  -- Preserve the intended rotational weekday offs for shared Northwind and
  -- Lumen CS coverage when upgrading rows created by the earlier SQL seed.
  UPDATE employees e
  SET weekly_off_days = CASE e.employee_code
    WHEN 'DS-003' THEN '[0,1]'::json
    WHEN 'DS-004' THEN '[2,3]'::json
    WHEN 'DS-006' THEN '[0,1]'::json
  END
  WHERE e.organization_id = org_id
    AND e.employee_code IN ('DS-003','DS-004','DS-006');

  UPDATE pods p SET lead_employee_id=e.id
  FROM employees e
  WHERE p.organization_id=org_id AND e.organization_id=org_id
    AND ((p.code='POD-01' AND e.employee_code='DS-001') OR (p.code='POD-02' AND e.employee_code='DS-010')
      OR (p.code='POD-03' AND e.employee_code='DS-019') OR (p.code='POD-04' AND e.employee_code='DS-028'));

  INSERT INTO public_holidays (id, organization_id, name, date, region, applies_to, active) VALUES
    (gen_random_uuid(), org_id, 'Demo New Cycle', date '2027-01-01', 'Fictional DataStraw demo calendar', '["organization"]'::json, true),
    (gen_random_uuid(), org_id, 'Demo Spring Pause', date '2027-03-20', 'Fictional DataStraw demo calendar', '["organization"]'::json, true),
    (gen_random_uuid(), org_id, 'Demo Midyear Day', date '2027-07-15', 'Fictional DataStraw demo calendar', '["organization"]'::json, true),
    (gen_random_uuid(), org_id, 'Demo Year End', date '2027-12-31', 'Fictional DataStraw demo calendar', '["organization"]'::json, true)
  ON CONFLICT (organization_id, date, region, name) DO NOTHING;

  WITH links(brand_code,process_code,shift_code,days,holiday_policy) AS (VALUES
    ('URB','CS','CS-SHORT',NULL::json,'open'),('URB','ACC','ACC-SHORT',NULL::json,'open'),('URB','NDR','NDR-SHORT',NULL::json,'open'),
    ('NORTH','CS','DAY',NULL::json,NULL),('LUMEN','CS','DAY','[0,1,2,3,4,5,6]'::json,'closed'),
    ('LUMEN','NDR','NDR-LITE','[0,1,2,3,4,5]'::json,'closed'),('CEDAR','CS','DAY','[0,1,2,3,4]'::json,NULL),
    ('CEDAR','NDR','NDR-LITE','[0,1,2,3,4,5]'::json,NULL),
    ('MINT','CS','DAY',NULL::json,NULL),('TERRA','ACC','DAY',NULL::json,NULL),('BLOOM','RET','DAY',NULL::json,NULL),
    ('MELLOW','NDR','DAY',NULL::json,NULL),('PAPER','QA','DAY',NULL::json,NULL),('CIRRUS','BKO','DAY',NULL::json,NULL),
    ('SOLACE','BIL','DAY',NULL::json,NULL),('FABLE','SOC','DAY',NULL::json,NULL),('WILLOW','CS','DAY',NULL::json,NULL),
    ('NOVA','RET','DAY',NULL::json,NULL),('ORBIT','BIL','DAY',NULL::json,NULL)
  )
  INSERT INTO brand_processes (id,brand_id,process_id,calendar_days,holiday_policy,default_shift_id,active)
  SELECT gen_random_uuid(), b.id, p.id, l.days, l.holiday_policy, s.id, true
  FROM links l JOIN brands b ON b.organization_id=org_id AND b.code=l.brand_code
  JOIN processes p ON p.organization_id=org_id AND p.code=l.process_code
  JOIN shifts s ON s.organization_id=org_id AND s.code=l.shift_code
  ON CONFLICT (brand_id, process_id) DO NOTHING;

  -- Keep existing demo installs aligned with the six-day, two-hour NDR window.
  UPDATE brand_processes bp
  SET default_shift_id=s.id
  FROM brands b, processes p, shifts s
  WHERE bp.brand_id=b.id AND bp.process_id=p.id
    AND b.organization_id=org_id AND b.code='LUMEN'
    AND p.organization_id=org_id AND p.code='NDR'
    AND s.organization_id=org_id AND s.code='NDR-LITE';

  -- Keep existing default coverage rules aligned with each process's configured shift.
  UPDATE coverage_requirements cr
  SET shift_id=bp.default_shift_id
  FROM brand_processes bp
  JOIN brands b ON b.id=bp.brand_id
  WHERE cr.brand_process_id=bp.id AND b.organization_id=org_id
    AND cr.date IS NULL AND cr.weekday IS NULL
    AND cr.shift_id IS DISTINCT FROM bp.default_shift_id;

  WITH staff(employee_code,brand_code,process_code,allocation_percent) AS (VALUES
    ('DS-001','URB','CS',40),('DS-001','URB','ACC',30),('DS-001','URB','NDR',30),
    ('DS-002','NORTH','CS',100),('DS-003','NORTH','CS',100),('DS-004','NORTH','CS',100),
    ('DS-005','LUMEN','CS',100),('DS-006','LUMEN','CS',100),('DS-007','LUMEN','NDR',100),
    ('DS-008','CEDAR','CS',100),('DS-009','CEDAR','NDR',100),('DS-010','MINT','CS',100),
    ('DS-011','TERRA','ACC',100),('DS-012','BLOOM','RET',100),('DS-013','MELLOW','NDR',100),
    ('DS-014','PAPER','QA',100),('DS-015','CIRRUS','BKO',100),('DS-016','SOLACE','BIL',100),
    ('DS-017','FABLE','SOC',100),('DS-018','WILLOW','CS',100),('DS-019','NOVA','RET',100),('DS-020','ORBIT','BIL',100)
  )
  INSERT INTO employee_assignments (id,employee_id,brand_process_id,role,allocation_percent,effective_start,active)
  SELECT gen_random_uuid(), e.id, bp.id, 'associate', s.allocation_percent, date '2020-01-01', true
  FROM staff s JOIN employees e ON e.organization_id=org_id AND e.employee_code=s.employee_code
  JOIN brands b ON b.organization_id=org_id AND b.code=s.brand_code
  JOIN processes p ON p.organization_id=org_id AND p.code=s.process_code
  JOIN brand_processes bp ON bp.brand_id=b.id AND bp.process_id=p.id
  ON CONFLICT (employee_id,brand_process_id,effective_start) DO NOTHING;

  INSERT INTO coverage_requirements (id,brand_process_id,min_staff,shift_id)
  SELECT gen_random_uuid(), bp.id, 1, bp.default_shift_id
  FROM brand_processes bp JOIN brands b ON b.id=bp.brand_id
  WHERE b.organization_id=org_id
    AND NOT EXISTS (SELECT 1 FROM coverage_requirements cr WHERE cr.brand_process_id=bp.id AND cr.date IS NULL AND cr.weekday IS NULL);

  -- Older demo seeds accidentally approved this request, making the only MINT
  -- assignee unavailable and the default company-wide month unsatisfiable.
  UPDATE leave_requests l
  SET reason='Sample planned leave request', status='pending'
  FROM employees e
  WHERE l.employee_id=e.id AND e.organization_id=org_id AND e.employee_code='DS-010'
    AND l.reason='Sample approved leave scenario';

  INSERT INTO leave_requests (id,employee_id,leave_type,start_date,end_date,reason,status,created_at)
  SELECT gen_random_uuid(), e.id, 'planned', current_date + 4, current_date + 4, 'Sample planned leave request', 'pending', now()
  FROM employees e WHERE e.organization_id=org_id AND e.employee_code='DS-010'
    AND NOT EXISTS (SELECT 1 FROM leave_requests l WHERE l.employee_id=e.id AND l.reason='Sample planned leave request');
END $$;

COMMIT;
