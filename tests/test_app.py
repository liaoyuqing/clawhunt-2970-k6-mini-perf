"""pytest assertions for the five mock mini-program endpoints.

Each test asserts HTTP 200 and that the documented top-level fields are present,
so the mock contract that the k6 script exercises is verified independently.
"""

import os

# Disable artificial latency for the unit tests.
os.environ.setdefault("MOCK_DELAY_MS", "0")

import pytest
from fastapi.testclient import TestClient

from app.main import app

AUTH = {"Authorization": "Bearer demo-member-token-0001"}
client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_home_fields():
    r = client.get("/api/mini/home", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    for key in ("banners", "quick_entries", "stats", "recommended"):
        assert key in data, f"missing {key}"
    assert isinstance(data["banners"], list) and data["banners"]
    first = data["banners"][0]
    for key in ("id", "title", "image_url", "link"):
        assert key in first


def test_resources_fields_and_filters():
    r = client.get(
        "/api/mini/resources",
        params={"category": "logistics", "keyword": "", "page": 1, "page_size": 10},
        headers=AUTH,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    for key in ("items", "page", "page_size", "total", "categories", "filters"):
        assert key in data, f"missing {key}"
    assert data["page"] == 1 and data["page_size"] == 10
    assert data["total"] == 1280
    assert isinstance(data["items"], list) and data["items"]
    item = data["items"][0]
    for key in ("id", "org_id", "site_id", "title", "category", "price_cents", "created_at"):
        assert key in item, f"missing resource field {key}"
    assert all(it["category"] == "logistics" for it in data["items"])


def test_demand_detail_fields():
    demand_id = "dmd-0000-4000-8000-000000000001"
    r = client.get(f"/api/mini/demands/{demand_id}", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["id"] == demand_id
    for key in ("org_id", "site_id", "title", "description", "category", "budget_cents", "status", "created_at", "updated_at", "deleted_at"):
        assert key in data, f"missing demand field {key}"


def test_activities_pagination():
    r = client.get("/api/mini/activities", params={"page": 1, "page_size": 10}, headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    for key in ("items", "page", "page_size", "total", "has_more", "next_cursor"):
        assert key in data, f"missing {key}"
    assert data["has_more"] is True
    assert len(data["items"]) == 10
    act = data["items"][0]
    for key in ("id", "org_id", "title", "cover_url", "start_at", "end_at", "status"):
        assert key in act, f"missing activity field {key}"


def test_profile_fields():
    r = client.get("/api/mini/profile", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    for key in ("member", "counters", "menus"):
        assert key in data, f"missing {key}"
    for key in ("id", "nickname", "avatar_url", "level", "org_name"):
        assert key in data["member"]
    for key in ("favorites", "inquiries", "bookings"):
        assert key in data["counters"]


def test_missing_token_is_401():
    r = client.get("/api/mini/home")
    assert r.status_code == 401
