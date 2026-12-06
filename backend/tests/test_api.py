from collections.abc import Generator
from datetime import date, time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, get_db
from app.core.security import issue_local_token
from app.main import _claim_scheduling_job, _execute_scheduling_job, _mark_interrupted_jobs_failed, app
from app.models import (
    Brand,
    BrandProcess,
    CoverageRequirement,
    Employee,
    EmployeeAssignment,
    Organization,
    Pod,
    Process,
    PublicHoliday,
    Roster,
    RosterAssignment,
    RosterVersion,
    SchedulingJob,
    Shift,
    UserProfile,
)


@pytest.fixture
def api_client() -> Generator[tuple[TestClient, str], None, None]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with session_factory() as session:
        org = Organization(name="API test organization")
        session.add(org)
        session.flush()
        user = UserProfile(organization_id=org.id, email="manager@example.test", full_name="Demo Manager", role="operations_manager", active=True)
        session.add(user)
        session.commit()
        token = issue_local_token(user)
    app.state.test_session_factory = session_factory
    app.state.disable_scheduling_worker = True

    def override_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, token
    app.dependency_overrides.clear()
    del app.state.test_session_factory
    del app.state.disable_scheduling_worker
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_health_reports_render_source_revision(api_client, monkeypatch):
    client, _ = api_client
    monkeypatch.setenv("RENDER_GIT_COMMIT", "ec78402d971c965b3bc0265eb68383dc202aecce")

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "connected",
        "environment": "development",
        "revision": "ec78402d971c",
    }


def test_health_and_authenticated_dashboard(api_client):
    client, token = api_client
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["database"] == "connected"
    assert client.get("/api/dashboard").status_code == 401
    response = client.get("/api/dashboard", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["employees"] == 0
    assert response.json()["brands"] == 0


def test_coverage_report_returns_per_process_daily_heatmap(api_client):
    client, token = api_client
    with app.state.test_session_factory() as db:
        org = db.query(Organization).one()
        employee = Employee(organization_id=org.id, employee_code="HEAT-1", full_name="Heatmap Employee", email="heatmap@example.test", weekly_off_days=[])
        brand = Brand(organization_id=org.id, code="HEAT-B", name="Heatmap Brand", calendar_days=list(range(7)), holiday_policy="closed")
        process = Process(organization_id=org.id, code="HEAT-P", name="Heatmap Process")
        shift = Shift(organization_id=org.id, code="HEAT-S", name="Heatmap Day", start_time=time(9), end_time=time(17))
        db.add_all([employee, brand, process, shift])
        db.flush()
        relation = BrandProcess(brand_id=brand.id, process_id=process.id, default_shift_id=shift.id, calendar_days=list(range(7)), holiday_policy="closed")
        roster = Roster(organization_id=org.id, name="Heatmap roster", year=2026, month=12, status="draft")
        db.add_all([relation, roster])
        db.flush()
        version = RosterVersion(roster_id=roster.id, version_number=1, solver_status="FEASIBLE", validation={"valid": True, "critical_count": 0})
        requirement = CoverageRequirement(brand_process_id=relation.id, min_staff=1)
        holiday = PublicHoliday(organization_id=org.id, name="Demo holiday", date=date(2026, 12, 25), region="Fictional", applies_to=["organization"])
        db.add_all([version, requirement, holiday])
        db.flush()
        db.add(RosterAssignment(roster_version_id=version.id, employee_id=employee.id, brand_process_id=relation.id, date=date(2026, 12, 1), shift_id=shift.id))
        db.commit()

    response = client.get(
        "/api/reports/coverage",
        params={"year": 2026, "month": 12},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["days_in_month"] == 31
    assert body["roster"]["solver_status"] == "FEASIBLE"
    assert len(body["rows"]) == 1
    assert body["rows"][0]["brand_name"] == "Heatmap Brand"
    cells = {cell["day"]: cell for cell in body["rows"][0]["cells"]}
    assert cells[1] == {"day": 1, "required": 1, "maximum": None, "assigned": 1, "status": "covered"}
    assert cells[2] == {"day": 2, "required": 1, "maximum": None, "assigned": 0, "status": "gap"}
    assert cells[25] == {"day": 25, "required": 0, "maximum": None, "assigned": 0, "status": "closed"}


def test_profile_route_resolves_signed_local_session(api_client):
    client, token = api_client
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == "manager@example.test"
    assert "rosters:generate" in response.json()["permissions"]


def test_create_pod_validates_employee_lead_and_duplicate_code(api_client):
    client, token = api_client
    with app.state.test_session_factory() as db:
        org = db.query(Organization).one()
        lead = Employee(organization_id=org.id, employee_code="POD-LEAD", full_name="Pod Lead", email="pod-lead@example.test")
        db.add(lead)
        db.commit()
        lead_id = lead.id

    headers = {"Authorization": f"Bearer {token}"}
    created = client.post("/api/pods", headers=headers, json={"code": "POD-SUPPORT", "name": "Support", "lead_employee_id": lead_id})
    assert created.status_code == 200, created.text
    assert created.json()["lead_employee_id"] == lead_id

    invalid_update = client.patch(f"/api/pods/{created.json()['id']}", headers=headers, json={"values": {"lead_employee_id": "POD-LEAD"}})
    assert invalid_update.status_code == 422
    assert invalid_update.json()["detail"] == "Choose the pod lead from the employee list"

    cleared_lead = client.patch(f"/api/pods/{created.json()['id']}", headers=headers, json={"values": {"lead_employee_id": ""}})
    assert cleared_lead.status_code == 200, cleared_lead.text
    assert cleared_lead.json()["lead_employee_id"] is None

    invalid_lead = client.post("/api/pods", headers=headers, json={"code": "POD-INVALID", "name": "Invalid lead", "lead_employee_id": "POD-LEAD"})
    assert invalid_lead.status_code == 422
    assert invalid_lead.json()["detail"] == "Choose the pod lead from the employee list"

    duplicate = client.post("/api/pods", headers=headers, json={"code": "pod-support", "name": "Duplicate"})
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "A pod with this code already exists in your organization"


def test_roster_detail_includes_employee_pod_scope(api_client):
    client, token = api_client
    with app.state.test_session_factory() as db:
        org = db.query(Organization).one()
        pod = Pod(organization_id=org.id, code="POD-API", name="API Pod")
        db.add(pod)
        db.flush()
        employee = Employee(organization_id=org.id, employee_code="API-POD-1", full_name="Roster Employee", email="roster@example.test", pod_id=pod.id)
        brand = Brand(organization_id=org.id, code="API-B", name="API Brand")
        process = Process(organization_id=org.id, code="API-P", name="API Process")
        shift = Shift(organization_id=org.id, code="API-S", name="API Shift", start_time=time(9), end_time=time(17))
        db.add_all([employee, brand, process, shift])
        db.flush()
        relation = BrandProcess(brand_id=brand.id, process_id=process.id, default_shift_id=shift.id)
        db.add(relation)
        db.flush()
        link = EmployeeAssignment(employee_id=employee.id, brand_process_id=relation.id, effective_start=date(2026, 1, 1), allocation_percent=100)
        roster = Roster(organization_id=org.id, name="API roster", year=2026, month=12, status="draft")
        db.add_all([link, roster])
        db.flush()
        version = RosterVersion(roster_id=roster.id, version_number=1, solver_status="FEASIBLE", validation={"valid": True})
        replacement_shift = Shift(organization_id=org.id, code="API-S2", name="API Shift 2", start_time=time(12), end_time=time(20))
        next_version = RosterVersion(roster_id=roster.id, version_number=2, solver_status="MANUAL", validation={"valid": True})
        db.add_all([version, replacement_shift, next_version])
        db.flush()
        db.add(RosterAssignment(roster_version_id=version.id, employee_id=employee.id, brand_process_id=relation.id, date=date(2026, 12, 1), shift_id=shift.id))
        db.add(RosterAssignment(roster_version_id=next_version.id, employee_id=employee.id, brand_process_id=relation.id, date=date(2026, 12, 1), shift_id=replacement_shift.id))
        db.flush()
        latest_assignment = db.query(RosterAssignment).filter_by(roster_version_id=next_version.id).one()
        latest_assignment_id = latest_assignment.id
        roster_id, version_id, next_version_id = roster.id, version.id, next_version.id
        employee_id, relation_id, original_shift_id = employee.id, relation.id, shift.id
        db.commit()

    response = client.get(
        f"/api/rosters/{roster_id}?version_id={version_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["assignments"][0]["pod"]["name"] == "API Pod"

    versions = client.get(f"/api/rosters/{roster_id}/versions", headers={"Authorization": f"Bearer {token}"})
    assert versions.status_code == 200
    assert [row["version_number"] for row in versions.json()] == [2, 1]
    compared = client.get(
        f"/api/rosters/{roster_id}/compare",
        params={"left_version_id": version_id, "right_version_id": next_version_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert compared.status_code == 200
    assert compared.json()["summary"] == {"added": 0, "removed": 0, "modified": 1}
    assert compared.json()["modified"][0]["before"]["shift"] == "API Shift"
    assert compared.json()["modified"][0]["after"]["shift"] == "API Shift 2"

    changed = client.post(
        f"/api/rosters/{roster_id}/edit",
        headers={"Authorization": f"Bearer {token}"},
        json={"employee_id": employee_id, "brand_process_id": relation_id, "shift_id": original_shift_id, "date": "2026-12-01", "action": "update", "assignment_id": latest_assignment_id},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["version_number"] == 3
    updated_comparison = client.get(
        f"/api/rosters/{roster_id}/compare",
        params={"left_version_id": next_version_id, "right_version_id": changed.json()["version_id"]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert updated_comparison.json()["summary"] == {"added": 0, "removed": 0, "modified": 1}
    assert updated_comparison.json()["modified"][0]["after"]["shift"] == "API Shift"


def test_reoptimization_scopes_the_date_window_and_exposes_fallback(api_client, monkeypatch):
    client, token = api_client
    with app.state.test_session_factory() as db:
        org = db.query(Organization).one()
        roster = Roster(organization_id=org.id, name="Incremental roster", year=2026, month=12, status="draft")
        db.add(roster)
        db.flush()
        base = RosterVersion(roster_id=roster.id, version_number=1, solver_status="FEASIBLE")
        base.scope = {"brand_ids": ["selected-brand"], "pod_ids": ["selected-pod"]}
        db.add(base)
        db.commit()
        roster_id, base_id = roster.id, base.id

    invoked = {}

    def fake_generate_month(database, organization_id, request, actor_id, **kwargs):
        invoked.update(kwargs)
        invoked["organization_id"] = organization_id
        invoked["year"] = request.year
        invoked["month"] = request.month
        invoked["brand_ids"] = request.brand_ids
        invoked["pod_ids"] = request.pod_ids
        return {"version_id": "new-version", "version_number": 2, "solver_status": "INFEASIBLE", "preserved_assignment_count": 12}

    monkeypatch.setattr("app.main.generate_month", fake_generate_month)
    response = client.post(
        f"/api/rosters/{roster_id}/reoptimize",
        json={"base_version_id": base_id, "start_date": "2026-12-03", "end_date": "2026-12-05"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert _claim_scheduling_job() == job_id
    _execute_scheduling_job(job_id)
    completed = client.get(f"/api/scheduling-jobs/{job_id}", headers={"Authorization": f"Bearer {token}"}).json()
    assert completed and completed["status"] == "succeeded"
    assert invoked["baseline_version_id"] == base_id
    assert invoked["affected_start"] == date(2026, 12, 3)
    assert invoked["affected_end"] == date(2026, 12, 5)
    assert invoked["brand_ids"] == ["selected-brand"]
    assert invoked["pod_ids"] == ["selected-pod"]
    assert completed["result"]["full_month_fallback_available"] is True
    assert completed["result"]["reoptimization"]["preserved_assignment_count"] == 12
    listed = client.get("/api/scheduling-jobs", headers={"Authorization": f"Bearer {token}"})
    assert listed.status_code == 200
    assert listed.json()[0]["job_id"] == job_id


def test_scheduling_jobs_are_private_to_the_requesting_manager(api_client):
    client, token = api_client
    with app.state.test_session_factory() as db:
        org = db.query(Organization).one()
        owner = db.query(UserProfile).filter_by(email="manager@example.test").one()
        job = SchedulingJob(
            organization_id=org.id,
            requested_by=owner.id,
            kind="generate",
            status="queued",
            payload={"request": {"year": 2026, "month": 12}},
        )
        other_org = Organization(name="Other API test organization")
        db.add_all([job, other_org])
        db.flush()
        other_manager = UserProfile(
            organization_id=other_org.id,
            email="other-manager@example.test",
            full_name="Other Manager",
            role="operations_manager",
            active=True,
        )
        db.add(other_manager)
        db.commit()
        other_token = issue_local_token(other_manager)
        job_id = job.id

    assert client.get(f"/api/scheduling-jobs/{job_id}", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert client.get(f"/api/scheduling-jobs/{job_id}", headers={"Authorization": f"Bearer {other_token}"}).status_code == 404


def test_worker_marks_interrupted_scheduling_jobs_failed(api_client):
    with app.state.test_session_factory() as db:
        org = db.query(Organization).one()
        manager = db.query(UserProfile).filter_by(email="manager@example.test").one()
        job = SchedulingJob(
            organization_id=org.id,
            requested_by=manager.id,
            kind="generate",
            status="running",
            stage="optimizing",
            payload={"request": {"year": 2026, "month": 12}},
        )
        db.add(job)
        db.commit()
        job_id = job.id

    _mark_interrupted_jobs_failed()

    with app.state.test_session_factory() as db:
        job = db.get(SchedulingJob, job_id)
        assert job.status == "failed"
        assert "worker restarted" in job.error


def test_employee_can_only_read_their_published_roster(api_client):
    client, token = api_client
    headers = {"Authorization": f"Bearer {token}"}
    with app.state.test_session_factory() as db:
        org = db.query(Organization).one()
        own = Employee(organization_id=org.id, employee_code="SELF-1", full_name="Self Employee", email="self@example.test")
        other = Employee(organization_id=org.id, employee_code="OTHER-1", full_name="Other Employee", email="other@example.test")
        brand = Brand(organization_id=org.id, code="SELF-B", name="Self Brand")
        process = Process(organization_id=org.id, code="SELF-P", name="Self Process")
        shift = Shift(organization_id=org.id, code="SELF-S", name="Self Shift", start_time=time(9), end_time=time(17))
        db.add_all([own, other, brand, process, shift])
        db.flush()
        relation = BrandProcess(brand_id=brand.id, process_id=process.id, default_shift_id=shift.id)
        published = Roster(organization_id=org.id, name="Published", year=2026, month=12, status="published")
        draft = Roster(organization_id=org.id, name="Draft", year=2027, month=1, status="draft")
        db.add_all([relation, published, draft])
        db.flush()
        published_version = RosterVersion(roster_id=published.id, version_number=1, solver_status="FEASIBLE", validation={"valid": True})
        draft_version = RosterVersion(roster_id=draft.id, version_number=1, solver_status="FEASIBLE", validation={"valid": True})
        profile = UserProfile(organization_id=org.id, email="self@example.test", full_name="Self Employee", role="employee", employee_id=own.id, active=True)
        db.add_all([published_version, draft_version, profile])
        db.flush()
        db.add_all([
            RosterAssignment(roster_version_id=published_version.id, employee_id=own.id, brand_process_id=relation.id, date=date(2026, 12, 1), shift_id=shift.id),
            RosterAssignment(roster_version_id=published_version.id, employee_id=other.id, brand_process_id=relation.id, date=date(2026, 12, 1), shift_id=shift.id),
            RosterAssignment(roster_version_id=draft_version.id, employee_id=own.id, brand_process_id=relation.id, date=date(2027, 1, 1), shift_id=shift.id),
        ])
        db.commit()
        profile_id, own_id, other_id, published_id = profile.id, own.id, other.id, published.id
        employee_token = issue_local_token(profile)

    employee_headers = {"Authorization": f"Bearer {employee_token}"}
    employees = client.get("/api/employees", headers=employee_headers)
    assert [row["id"] for row in employees.json()["items"]] == [own_id]
    assert client.get(f"/api/employees/{other_id}", headers=employee_headers).status_code == 404
    rosters = client.get("/api/rosters", headers=employee_headers)
    assert [row["id"] for row in rosters.json()] == [published_id]
    detail = client.get(f"/api/rosters/{published_id}", headers=employee_headers)
    assert detail.status_code == 200
    assert [row["employee_id"] for row in detail.json()["assignments"]] == [own_id]


def test_pod_lead_can_only_read_their_pod_assignments(api_client):
    client, _ = api_client
    with app.state.test_session_factory() as db:
        org = db.query(Organization).one()
        lead = Employee(organization_id=org.id, employee_code="LEAD-1", full_name="Pod Lead", email="lead@example.test")
        other_lead = Employee(organization_id=org.id, employee_code="LEAD-2", full_name="Other Lead", email="other-lead@example.test")
        db.add_all([lead, other_lead])
        db.flush()
        pod = Pod(organization_id=org.id, code="LEAD-POD", name="Lead Pod", lead_employee_id=lead.id)
        other_pod = Pod(organization_id=org.id, code="OTHER-POD", name="Other Pod", lead_employee_id=other_lead.id)
        db.add_all([pod, other_pod])
        db.flush()
        member = Employee(organization_id=org.id, employee_code="MEMBER-1", full_name="Pod Member", email="member@example.test", pod_id=pod.id)
        outsider = Employee(organization_id=org.id, employee_code="MEMBER-2", full_name="Other Member", email="outsider@example.test", pod_id=other_pod.id)
        brand = Brand(organization_id=org.id, code="LEAD-B", name="Lead Brand")
        process = Process(organization_id=org.id, code="LEAD-P", name="Lead Process")
        shift = Shift(organization_id=org.id, code="LEAD-S", name="Lead Shift", start_time=time(9), end_time=time(17))
        db.add_all([member, outsider, brand, process, shift])
        db.flush()
        relation = BrandProcess(brand_id=brand.id, process_id=process.id, default_shift_id=shift.id)
        roster = Roster(organization_id=org.id, name="Pod Review", year=2026, month=12, status="pending_approval")
        profile = UserProfile(organization_id=org.id, email="lead@example.test", full_name="Pod Lead", role="pod_lead", employee_id=lead.id, active=True)
        db.add_all([relation, roster, profile])
        db.flush()
        version = RosterVersion(roster_id=roster.id, version_number=1, solver_status="FEASIBLE", validation={"valid": True})
        db.add(version)
        db.flush()
        db.add_all([
            RosterAssignment(roster_version_id=version.id, employee_id=member.id, brand_process_id=relation.id, date=date(2026, 12, 1), shift_id=shift.id),
            RosterAssignment(roster_version_id=version.id, employee_id=outsider.id, brand_process_id=relation.id, date=date(2026, 12, 1), shift_id=shift.id),
        ])
        db.commit()
        roster_id, member_id, outsider_id = roster.id, member.id, outsider.id
        lead_token = issue_local_token(profile)

    lead_headers = {"Authorization": f"Bearer {lead_token}"}
    employees = client.get("/api/employees", headers=lead_headers)
    assert [row["id"] for row in employees.json()["items"]] == [member_id]
    detail = client.get(f"/api/rosters/{roster_id}", headers=lead_headers)
    assert detail.status_code == 200
    assert [row["employee_id"] for row in detail.json()["assignments"]] == [member_id]
    assert client.get(f"/api/employees/{outsider_id}", headers=lead_headers).status_code == 404


def test_manager_can_configure_shift_coverage_and_calendar_exceptions(api_client):
    client, token = api_client
    headers = {"Authorization": f"Bearer {token}"}
    brand = client.post("/api/brands", headers=headers, json={"code": "CFG-B", "name": "Config Brand", "calendar_days": [0, 1, 2, 3, 4]}).json()
    process = client.post("/api/processes", headers=headers, json={"code": "CFG-P", "name": "Config Process", "required_skills": ["support"]}).json()
    shift_response = client.post("/api/shifts", headers=headers, json={"code": "CFG-S", "name": "Config Shift", "start_time": "09:00", "end_time": "17:00", "break_minutes": 60})
    assert shift_response.status_code == 200
    shift = shift_response.json()
    assert shift["duration_hours"] == 7
    relation_response = client.post("/api/brand-processes", headers=headers, json={"brand_id": brand["id"], "process_id": process["id"], "calendar_days": [0, 1, 2, 3, 4], "default_shift_id": shift["id"]})
    assert relation_response.status_code == 200
    relation = relation_response.json()

    coverage = client.post("/api/coverage-requirements", headers=headers, json={"brand_process_id": relation["id"], "weekday": 0, "min_staff": 2, "max_staff": 4, "shift_id": shift["id"]})
    assert coverage.status_code == 200
    assert coverage.json()["min_staff"] == 2
    updated = client.patch(f"/api/coverage-requirements/{coverage.json()['id']}", headers=headers, json={"values": {"min_staff": 3}})
    assert updated.status_code == 200
    assert updated.json()["min_staff"] == 3

    default_coverage = client.post("/api/coverage-requirements", headers=headers, json={"brand_process_id": relation["id"], "weekday": None, "date": None, "min_staff": 1, "max_staff": 2, "shift_id": shift["id"]})
    assert default_coverage.status_code == 200
    assert default_coverage.json()["weekday"] is None and default_coverage.json()["date"] is None

    exception = client.post("/api/calendar-exceptions", headers=headers, json={"values": {"brand_process_id": relation["id"], "date": "2026-12-25", "is_open": True, "min_staff": 1, "shift_id": shift["id"], "approved": True}})
    assert exception.status_code == 200
    exceptions = client.get("/api/calendar-exceptions", headers=headers)
    assert any(row["date"] == "2026-12-25" and row["approved"] for row in exceptions.json())

    updated_shift = client.patch(f"/api/shifts/{shift['id']}", headers=headers, json={"values": {"start_time": "10:00", "break_minutes": 30}})
    assert updated_shift.status_code == 200
    assert updated_shift.json()["duration_hours"] == 6.5
    assert client.patch(f"/api/shifts/{shift['id']}", headers=headers, json={"values": {"break_minutes": 500}}).status_code == 422


def test_read_only_viewer_can_read_published_rosters_but_not_staff_directory(api_client):
    client, _ = api_client
    with app.state.test_session_factory() as db:
        org = db.query(Organization).one()
        employee = Employee(organization_id=org.id, employee_code="VIEW-1", full_name="Rostered Employee", email="viewed@example.test")
        brand = Brand(organization_id=org.id, code="VIEW-B", name="Viewer Brand")
        process = Process(organization_id=org.id, code="VIEW-P", name="Viewer Process")
        shift = Shift(organization_id=org.id, code="VIEW-S", name="Viewer Shift", start_time=time(9), end_time=time(17))
        db.add_all([employee, brand, process, shift])
        db.flush()
        relation = BrandProcess(brand_id=brand.id, process_id=process.id, default_shift_id=shift.id)
        published = Roster(organization_id=org.id, name="Published for viewer", year=2026, month=12, status="published")
        draft = Roster(organization_id=org.id, name="Draft hidden from viewer", year=2027, month=1, status="draft")
        db.add_all([relation, published, draft])
        db.flush()
        published_version = RosterVersion(roster_id=published.id, version_number=1, solver_status="FEASIBLE", validation={"valid": True})
        draft_version = RosterVersion(roster_id=draft.id, version_number=1, solver_status="FEASIBLE", validation={"valid": True})
        profile = UserProfile(organization_id=org.id, email="viewer@example.test", full_name="Read Only", role="read_only_viewer", active=True)
        db.add_all([published_version, draft_version, profile])
        db.flush()
        db.add_all([
            RosterAssignment(roster_version_id=published_version.id, employee_id=employee.id, brand_process_id=relation.id, date=date(2026, 12, 1), shift_id=shift.id),
            RosterAssignment(roster_version_id=draft_version.id, employee_id=employee.id, brand_process_id=relation.id, date=date(2027, 1, 1), shift_id=shift.id),
        ])
        db.commit()
        published_id, employee_id = published.id, employee.id
        viewer_token = issue_local_token(profile)

    headers = {"Authorization": f"Bearer {viewer_token}"}
    assert client.get("/api/employees", headers=headers).json()["items"] == []
    rosters = client.get("/api/rosters", headers=headers)
    assert [row["id"] for row in rosters.json()] == [published_id]
    detail = client.get(f"/api/rosters/{published_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["assignments"][0]["employee_id"] == employee_id


def test_leave_and_comp_off_approval_update_availability(api_client):
    client, token = api_client
    headers = {"Authorization": f"Bearer {token}"}
    employee = client.post("/api/employees", headers=headers, json={
        "employee_code": "API-001",
        "full_name": "API Employee",
        "email": "api-employee@example.test",
    }).json()

    leave = client.post("/api/leaves", headers=headers, json={
        "employee_id": employee["id"],
        "leave_type": "planned",
        "start_date": "2026-12-20",
        "end_date": "2026-12-20",
        "reason": "Test leave",
    }).json()
    approved_leave = client.post(f"/api/leaves/{leave['id']}/decision", headers=headers, json={"values": {"status": "approved"}})
    assert approved_leave.status_code == 200
    assert approved_leave.json()["status"] == "approved"

    comp_off = client.post("/api/comp-offs", headers=headers, json={"values": {
        "employee_id": employee["id"],
        "earned_date": "2026-12-01",
        "requested_date": "2026-12-21",
        "reason": "Test comp-off",
    }})
    assert comp_off.status_code == 200
    decision = client.post(f"/api/comp-offs/{comp_off.json()['id']}/decision", headers=headers, json={"values": {"status": "approved"}})
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
    availability = client.get(f"/api/availability?employee_id={employee['id']}", headers=headers)
    assert availability.status_code == 200
    assert any(x["date"] == "2026-12-21" and x["status"] == "comp_off" for x in availability.json())
