-- Generated from backend/app/models/entities.py. Apply through Alembic in deployed environments.

BEGIN;

CREATE TABLE IF NOT EXISTS organizations (
	id UUID NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	timezone VARCHAR(64) NOT NULL, 
	settings JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS brands (
	id UUID NOT NULL, 
	organization_id UUID NOT NULL, 
	code VARCHAR(24) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	description TEXT NOT NULL, 
	timezone VARCHAR(64) NOT NULL, 
	calendar_days JSON NOT NULL, 
	holiday_policy VARCHAR(32) NOT NULL, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organization_id, code), 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS operating_calendars (
	id UUID NOT NULL, 
	organization_id UUID NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	scope VARCHAR(24) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS pods (
	id UUID NOT NULL, 
	organization_id UUID NOT NULL, 
	code VARCHAR(24) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	lead_employee_id UUID, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organization_id, code), 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS processes (
	id UUID NOT NULL, 
	organization_id UUID NOT NULL, 
	code VARCHAR(24) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	description TEXT NOT NULL, 
	required_skills JSON NOT NULL, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organization_id, code), 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS public_holidays (
	id UUID NOT NULL, 
	organization_id UUID NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	date DATE NOT NULL, 
	region VARCHAR(80) NOT NULL, 
	applies_to JSON NOT NULL, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organization_id, date, region, name), 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS shifts (
	id UUID NOT NULL, 
	organization_id UUID NOT NULL, 
	code VARCHAR(24) NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	start_time TIME WITHOUT TIME ZONE NOT NULL, 
	end_time TIME WITHOUT TIME ZONE NOT NULL, 
	break_minutes INTEGER NOT NULL, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organization_id, code), 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS user_profiles (
	id UUID NOT NULL, 
	organization_id UUID NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	full_name VARCHAR(160) NOT NULL, 
	role VARCHAR(32) NOT NULL, 
	employee_id UUID, 
	password_hash VARCHAR(255), 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organization_id, email), 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_logs (
	id UUID NOT NULL, 
	organization_id UUID NOT NULL, 
	actor_id UUID, 
	action VARCHAR(80) NOT NULL, 
	entity_type VARCHAR(80) NOT NULL, 
	entity_id UUID NOT NULL, 
	details JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
	FOREIGN KEY(actor_id) REFERENCES user_profiles (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS brand_processes (
	id UUID NOT NULL, 
	brand_id UUID NOT NULL, 
	process_id UUID NOT NULL, 
	calendar_days JSON, 
	holiday_policy VARCHAR(32), 
	default_shift_id UUID, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (brand_id, process_id), 
	FOREIGN KEY(brand_id) REFERENCES brands (id) ON DELETE CASCADE, 
	FOREIGN KEY(process_id) REFERENCES processes (id) ON DELETE RESTRICT, 
	FOREIGN KEY(default_shift_id) REFERENCES shifts (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS employees (
	id UUID NOT NULL, 
	organization_id UUID NOT NULL, 
	employee_code VARCHAR(32) NOT NULL, 
	full_name VARCHAR(160) NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	job_title VARCHAR(120) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	pod_id UUID, 
	joining_date DATE, 
	max_weekly_hours INTEGER NOT NULL, 
	min_rest_hours INTEGER NOT NULL, 
	weekly_off_days JSON NOT NULL, 
	preferred_off_days JSON NOT NULL, 
	preferred_shift_ids JSON NOT NULL, 
	skills JSON NOT NULL, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organization_id, employee_code), 
	CONSTRAINT ck_employee_weekly_hours CHECK (max_weekly_hours > 0 AND max_weekly_hours <= 168), 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
	FOREIGN KEY(pod_id) REFERENCES pods (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS notifications (
	id UUID NOT NULL, 
	organization_id UUID NOT NULL, 
	user_id UUID, 
	kind VARCHAR(40) NOT NULL, 
	title VARCHAR(160) NOT NULL, 
	message TEXT NOT NULL, 
	read_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES user_profiles (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS operating_calendar_rules (
	id UUID NOT NULL, 
	calendar_id UUID NOT NULL, 
	weekday INTEGER, 
	date DATE, 
	is_open BOOLEAN NOT NULL, 
	min_staff INTEGER NOT NULL, 
	max_staff INTEGER, 
	shift_id UUID, 
	approved BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(calendar_id) REFERENCES operating_calendars (id) ON DELETE CASCADE, 
	FOREIGN KEY(shift_id) REFERENCES shifts (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS rosters (
	id UUID NOT NULL, 
	organization_id UUID NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	year INTEGER NOT NULL, 
	month INTEGER NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	created_by UUID, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (organization_id, year, month, name), 
	FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES user_profiles (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS comp_off_requests (
	id UUID NOT NULL, 
	employee_id UUID NOT NULL, 
	earned_date DATE NOT NULL, 
	requested_date DATE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	valid_until DATE, 
	approver_id UUID, 
	reason TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(employee_id) REFERENCES employees (id) ON DELETE CASCADE, 
	FOREIGN KEY(approver_id) REFERENCES user_profiles (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS coverage_requirement_exceptions (
	id UUID NOT NULL, 
	brand_process_id UUID NOT NULL, 
	date DATE NOT NULL, 
	is_open BOOLEAN NOT NULL, 
	min_staff INTEGER NOT NULL, 
	shift_id UUID, 
	approved BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(brand_process_id) REFERENCES brand_processes (id) ON DELETE CASCADE, 
	FOREIGN KEY(shift_id) REFERENCES shifts (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS coverage_requirements (
	id UUID NOT NULL, 
	brand_process_id UUID NOT NULL, 
	weekday INTEGER, 
	date DATE, 
	min_staff INTEGER NOT NULL, 
	max_staff INTEGER, 
	shift_id UUID, 
	PRIMARY KEY (id), 
	FOREIGN KEY(brand_process_id) REFERENCES brand_processes (id) ON DELETE CASCADE, 
	FOREIGN KEY(shift_id) REFERENCES shifts (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS employee_assignments (
	id UUID NOT NULL, 
	employee_id UUID NOT NULL, 
	brand_process_id UUID NOT NULL, 
	role VARCHAR(80) NOT NULL, 
	allocation_percent INTEGER NOT NULL, 
	max_weekly_hours INTEGER, 
	effective_start DATE NOT NULL, 
	effective_end DATE, 
	active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (employee_id, brand_process_id, effective_start), 
	FOREIGN KEY(employee_id) REFERENCES employees (id) ON DELETE CASCADE, 
	FOREIGN KEY(brand_process_id) REFERENCES brand_processes (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS employee_availability (
	id UUID NOT NULL, 
	employee_id UUID NOT NULL, 
	date DATE NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	start_time TIME WITHOUT TIME ZONE, 
	end_time TIME WITHOUT TIME ZONE, 
	reason VARCHAR(240) NOT NULL, 
	mandatory BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(employee_id) REFERENCES employees (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS leave_requests (
	id UUID NOT NULL, 
	employee_id UUID NOT NULL, 
	leave_type VARCHAR(32) NOT NULL, 
	start_date DATE NOT NULL, 
	end_date DATE NOT NULL, 
	reason TEXT NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	approver_id UUID, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	decided_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(employee_id) REFERENCES employees (id) ON DELETE CASCADE, 
	FOREIGN KEY(approver_id) REFERENCES user_profiles (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS roster_versions (
	id UUID NOT NULL, 
	roster_id UUID NOT NULL, 
	version_number INTEGER NOT NULL, 
	solver_status VARCHAR(24) NOT NULL, 
	objective_value INTEGER, 
	generation_seconds DOUBLE PRECISION, 
	validation JSON NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (roster_id, version_number), 
	FOREIGN KEY(roster_id) REFERENCES rosters (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS roster_approvals (
	id UUID NOT NULL, 
	roster_version_id UUID NOT NULL, 
	stage VARCHAR(32) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	requested_by UUID, 
	decided_by UUID, 
	comment TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	decided_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	UNIQUE (roster_version_id, stage), 
	FOREIGN KEY(roster_version_id) REFERENCES roster_versions (id) ON DELETE CASCADE, 
	FOREIGN KEY(requested_by) REFERENCES user_profiles (id) ON DELETE SET NULL, 
	FOREIGN KEY(decided_by) REFERENCES user_profiles (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS roster_assignments (
	id UUID NOT NULL, 
	roster_version_id UUID NOT NULL, 
	employee_id UUID NOT NULL, 
	brand_process_id UUID NOT NULL, 
	date DATE NOT NULL, 
	shift_id UUID NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	source VARCHAR(24) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (roster_version_id, employee_id, brand_process_id, date, shift_id), 
	FOREIGN KEY(roster_version_id) REFERENCES roster_versions (id) ON DELETE CASCADE, 
	FOREIGN KEY(employee_id) REFERENCES employees (id) ON DELETE RESTRICT, 
	FOREIGN KEY(brand_process_id) REFERENCES brand_processes (id) ON DELETE RESTRICT, 
	FOREIGN KEY(shift_id) REFERENCES shifts (id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS ix_brands_organization_id ON brands (organization_id);

CREATE INDEX IF NOT EXISTS ix_operating_calendars_organization_id ON operating_calendars (organization_id);

ALTER TABLE pods ADD FOREIGN KEY(lead_employee_id) REFERENCES employees (id);

CREATE INDEX IF NOT EXISTS ix_pods_organization_id ON pods (organization_id);

CREATE INDEX IF NOT EXISTS ix_processes_organization_id ON processes (organization_id);

CREATE INDEX IF NOT EXISTS ix_public_holidays_organization_id ON public_holidays (organization_id);

CREATE INDEX IF NOT EXISTS ix_public_holidays_date ON public_holidays (date);

CREATE INDEX IF NOT EXISTS ix_shifts_organization_id ON shifts (organization_id);

ALTER TABLE user_profiles ADD FOREIGN KEY(employee_id) REFERENCES employees (id);

CREATE INDEX IF NOT EXISTS ix_audit_logs_organization_id ON audit_logs (organization_id);

CREATE INDEX IF NOT EXISTS ix_brand_processes_process_id ON brand_processes (process_id);

CREATE INDEX IF NOT EXISTS ix_brand_processes_brand_id ON brand_processes (brand_id);

CREATE INDEX IF NOT EXISTS ix_employees_organization_id ON employees (organization_id);

CREATE INDEX IF NOT EXISTS ix_employees_status ON employees (status);

CREATE INDEX IF NOT EXISTS ix_employees_org_status ON employees (organization_id, status);

CREATE INDEX IF NOT EXISTS ix_employees_pod_id ON employees (pod_id);

CREATE INDEX IF NOT EXISTS ix_notifications_user_id ON notifications (user_id);

CREATE INDEX IF NOT EXISTS ix_notifications_organization_id ON notifications (organization_id);

CREATE INDEX IF NOT EXISTS ix_operating_calendar_rules_calendar_id ON operating_calendar_rules (calendar_id);

CREATE INDEX IF NOT EXISTS ix_rosters_organization_id ON rosters (organization_id);

CREATE INDEX IF NOT EXISTS ix_comp_off_requests_status ON comp_off_requests (status);

CREATE INDEX IF NOT EXISTS ix_comp_off_requests_employee_id ON comp_off_requests (employee_id);

CREATE INDEX IF NOT EXISTS ix_coverage_requirement_exceptions_date ON coverage_requirement_exceptions (date);

CREATE INDEX IF NOT EXISTS ix_coverage_requirement_exceptions_brand_process_id ON coverage_requirement_exceptions (brand_process_id);

CREATE INDEX IF NOT EXISTS ix_coverage_requirements_brand_process_id ON coverage_requirements (brand_process_id);

CREATE INDEX IF NOT EXISTS ix_employee_assignments_brand_process_id ON employee_assignments (brand_process_id);

CREATE INDEX IF NOT EXISTS ix_employee_assignments_employee_id ON employee_assignments (employee_id);

CREATE INDEX IF NOT EXISTS ix_employee_availability_employee_id ON employee_availability (employee_id);

CREATE INDEX IF NOT EXISTS ix_employee_availability_date ON employee_availability (date);

CREATE INDEX IF NOT EXISTS ix_leave_requests_status ON leave_requests (status);

CREATE INDEX IF NOT EXISTS ix_leave_requests_employee_id ON leave_requests (employee_id);

CREATE INDEX IF NOT EXISTS ix_roster_versions_roster_id ON roster_versions (roster_id);

CREATE INDEX IF NOT EXISTS ix_roster_approvals_roster_version_id ON roster_approvals (roster_version_id);

CREATE INDEX IF NOT EXISTS ix_roster_assignments_version_date ON roster_assignments (roster_version_id, date);

CREATE INDEX IF NOT EXISTS ix_roster_assignments_shift_id ON roster_assignments (shift_id);

CREATE INDEX IF NOT EXISTS ix_roster_assignments_roster_version_id ON roster_assignments (roster_version_id);

CREATE INDEX IF NOT EXISTS ix_roster_assignments_date ON roster_assignments (date);

CREATE INDEX IF NOT EXISTS ix_roster_assignments_brand_process_id ON roster_assignments (brand_process_id);

CREATE INDEX IF NOT EXISTS ix_roster_assignments_employee_id ON roster_assignments (employee_id);

CREATE INDEX IF NOT EXISTS ix_audit_logs_actor_id ON audit_logs (actor_id);
CREATE INDEX IF NOT EXISTS ix_brand_processes_default_shift_id ON brand_processes (default_shift_id);
CREATE INDEX IF NOT EXISTS ix_comp_off_requests_approver_id ON comp_off_requests (approver_id);
CREATE INDEX IF NOT EXISTS ix_coverage_requirement_exceptions_shift_id ON coverage_requirement_exceptions (shift_id);
CREATE INDEX IF NOT EXISTS ix_coverage_requirements_shift_id ON coverage_requirements (shift_id);
CREATE INDEX IF NOT EXISTS ix_leave_requests_approver_id ON leave_requests (approver_id);
CREATE INDEX IF NOT EXISTS ix_operating_calendar_rules_shift_id ON operating_calendar_rules (shift_id);
CREATE INDEX IF NOT EXISTS ix_pods_lead_employee_id ON pods (lead_employee_id);
CREATE INDEX IF NOT EXISTS ix_roster_approvals_decided_by ON roster_approvals (decided_by);
CREATE INDEX IF NOT EXISTS ix_roster_approvals_requested_by ON roster_approvals (requested_by);
CREATE INDEX IF NOT EXISTS ix_rosters_created_by ON rosters (created_by);
CREATE INDEX IF NOT EXISTS ix_user_profiles_employee_id ON user_profiles (employee_id);

COMMIT;

