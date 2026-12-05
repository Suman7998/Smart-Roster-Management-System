from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, get_db
from app.core.security import issue_local_token
from app.main import app
from app.models import Organization, UserProfile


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

    def override_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, token
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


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


def test_profile_route_resolves_signed_local_session(api_client):
    client, token = api_client
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == "manager@example.test"
    assert "rosters:generate" in response.json()["permissions"]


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
