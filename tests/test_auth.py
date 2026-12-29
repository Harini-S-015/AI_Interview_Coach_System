from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from app import create_app
from config import TestingConfig


@pytest.fixture()
def client(tmp_path):
    class TempTestConfig(TestingConfig):
        DATABASE_PATH = str(tmp_path / "test_auth.db")

    app = create_app(TempTestConfig)
    with app.test_client() as test_client:
        yield test_client


def test_landing_and_health(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"AI Interview Coach" in resp.data

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.get_json() == {"status": "ok"}


def test_protected_routes_redirect_when_logged_out(client):
    for path in ("/dashboard", "/resume", "/interview", "/results"):
        resp = client.get(path)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    api_resp = client.get("/api/interview/questions")
    assert api_resp.status_code == 401


def test_register_login_logout_flow(client):
    # Register user
    resp = client.post(
        "/register",
        data={
            "name": "Priya Sharma",
            "email": "priya@example.com",
            "target_role": "Backend Engineer",
            "password": "securepassword",
            "confirm_password": "securepassword",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Welcome, Priya Sharma" in resp.data

    # Duplicate email fails
    client.get("/logout")
    dup_resp = client.post(
        "/register",
        data={
            "name": "Priya Duplicate",
            "email": "priya@example.com",
            "target_role": "Backend Engineer",
            "password": "securepassword",
            "confirm_password": "securepassword",
        },
        follow_redirects=True,
    )
    assert b"already exists" in dup_resp.data

    # Invalid password rejected
    bad_login = client.post(
        "/login",
        data={"email": "priya@example.com", "password": "wrongpassword"},
        follow_redirects=True,
    )
    assert b"Invalid email or password" in bad_login.data

    # Valid login succeeds
    good_login = client.post(
        "/login",
        data={"email": "priya@example.com", "password": "securepassword"},
        follow_redirects=True,
    )
    assert good_login.status_code == 200
    assert b"Welcome, Priya Sharma" in good_login.data

    # Logout redirects cleanly
    logout_resp = client.get("/logout", follow_redirects=False)
    assert logout_resp.status_code == 302
