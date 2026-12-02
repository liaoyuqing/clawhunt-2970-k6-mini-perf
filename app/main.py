"""Mock API server for the member mini-program performance load test.

This FastAPI application serves five fictional (fixed, synthetic) JSON
responses that mirror the member mini-program's high-frequency endpoints:

  GET /api/mini/home
  GET /api/mini/resources
  GET /api/mini/resources/{id}
  GET /api/mini/demands/{id}
  GET /api/mini/activities
  GET /api/mini/profile

Every response is generated from static in-memory fixtures (no real personal
or corporate data). Response latency is controlled by the MOCK_DELAY_MS
environment variable so threshold/gating behaviour can be demonstrated.

Run:
  uvicorn app.main:app --host <loopback-host> --port 8080
  (or: python -m app.main)
"""

from __future__ import annotations

import asyncio
import os
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse

# --------------------------------------------------------------------------
# Synthetic configuration
# --------------------------------------------------------------------------

# Base artificial latency injected per request (milliseconds). Defaults to 12ms,
# a small realistic in-memory service delay. Set MOCK_DELAY_MS=0 for tests.
MOCK_DELAY_MS = int(os.environ.get("MOCK_DELAY_MS", "12"))

# Per-endpoint delay overrides: e.g. MOCK_DELAY_HOME_MS=400
def _endpoint_delay(api: str) -> int:
    key = "MOCK_DELAY_" + api.upper() + "_MS"
    raw = os.environ.get(key)
    if raw is not None and raw.strip() != "":
        try:
            return int(raw)
        except ValueError:
            return MOCK_DELAY_MS
    return MOCK_DELAY_MS


def _new_id(prefix: str, n: int) -> str:
    # Deterministic, fictional UUID-shaped identifier (not a real UUID).
    return f"{prefix}-0000-4000-8000-{n:012d}"

# --------------------------------------------------------------------------
# Static fixtures (fictional data only)
# --------------------------------------------------------------------------

ORG_ID = "org-0000-4000-8000-000000000001"
SITE_ID = "site-0000-4000-8000-000000000001"

HOME_PAYLOAD: Dict[str, Any] = {
    "code": 0,
    "message": "ok",
    "data": {
        "banners": [
            {"id": _new_id("bn", 1), "title": "Annual Member Summit", "image_url": "/static/banners/summit.png", "link": "/pages/activity/detail?id=1"},
            {"id": _new_id("bn", 2), "title": "New Resource Center", "image_url": "/static/banners/resources.png", "link": "/pages/resource/list"},
        ],
        "quick_entries": [
            {"key": "resources", "label": "Resource Hall", "icon": "icon-resource"},
            {"key": "demands", "label": "Demands", "icon": "icon-demand"},
            {"key": "activities", "label": "Activities", "icon": "icon-activity"},
            {"key": "profile", "label": "My Page", "icon": "icon-profile"},
        ],
        "stats": {"member_count": 100, "resource_count": 1280, "active_demands": 42},
        "recommended": [
            {"id": _new_id("rs", 1), "title": "Cross-border Logistics Partner", "category": "logistics"},
            {"id": _new_id("rs", 2), "title": "Industrial Park Leasing", "category": "realestate"},
        ],
    },
    "server_time": "2026-01-01T00:00:00Z",
}

RESOURCE_CATEGORIES: List[Dict[str, Any]] = [
    {"key": "all", "label": "All"},
    {"key": "logistics", "label": "Logistics"},
    {"key": "realestate", "label": "Real Estate"},
    {"key": "finance", "label": "Finance"},
    {"key": "tech", "label": "Technology"},
    {"key": "hr", "label": "Human Resources"},
]


def _make_resource(i: int) -> Dict[str, Any]:
    cats = ["logistics", "realestate", "finance", "tech", "hr"]
    return {
        "id": _new_id("res", i),
        "org_id": ORG_ID,
        "site_id": SITE_ID,
        "title": f"Fictional Resource {i}",
        "summary": f"Synthetic resource listing number {i} for load testing.",
        "category": cats[i % len(cats)],
        "region": "demo-region-" + str(i % 7),
        "price_cents": 100000 + i * 5000,
        "tags": ["demo", "synthetic"],
        "created_at": "2026-01-01T00:00:00Z",
    }

ACTIVITY_TOTAL = 137
ACTIVITY_PAGE_SIZE = 10


def _make_activity(i: int) -> Dict[str, Any]:
    return {
        "id": _new_id("act", i),
        "org_id": ORG_ID,
        "title": f"Fictional Activity {i}",
        "cover_url": f"/static/activities/{i % 5}.png",
        "start_at": "2026-01-01T09:00:00Z",
        "end_at": "2026-01-01T18:00:00Z",
        "location": "Demo Convention Center",
        "status": "upcoming",
    }

DEMAND_PAYLOAD: Dict[str, Any] = {
    "code": 0,
    "message": "ok",
    "data": {
        "id": _new_id("dmd", 1),
        "org_id": ORG_ID,
        "site_id": SITE_ID,
        "title": "Seeking cross-border e-commerce logistics partner",
        "description": "Synthetic demand record used purely for load-testing the detail endpoint.",
        "category": "logistics",
        "budget_cents": 5000000,
        "contact": {"name": "Demo Contact", "phone": "000-0000-0000"},
        "status": "open",
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-02T00:00:00Z",
        "deleted_at": None,
    },
}

PROFILE_PAYLOAD: Dict[str, Any] = {
    "code": 0,
    "message": "ok",
    "data": {
        "member": {
            "id": _new_id("mem", 1),
            "nickname": "Demo Member",
            "avatar_url": "/static/avatars/demo.png",
            "level": "gold",
            "org_name": "Demo Member Enterprise",
        },
        "counters": {"favorites": 12, "inquiries": 3, "bookings": 5},
        "menus": [
            {"key": "orders", "label": "My Orders"},
            {"key": "favorites", "label": "Favorites"},
            {"key": "settings", "label": "Settings"},
        ],
    },
}

# --------------------------------------------------------------------------
# Application
# --------------------------------------------------------------------------

app = FastAPI(title="Mini Program Mock API", version="1.0.0")


async def _delay(api: str) -> None:
    ms = _endpoint_delay(api)
    if ms > 0:
        await asyncio.sleep(ms / 1000.0)


def _auth(api: str, authorization: Optional[str]) -> str:
    # Lightweight bearer check: the k6 script sends a fictional member token.
    # We only require the header be present and shaped like "Bearer <token>".
    if not authorization or not authorization.startswith("Bearer ") or len(authorization) <= len("Bearer "):
        raise HTTPException(status_code=401, detail="missing member token")
    return authorization[len("Bearer "):]


@app.get("/health")
async def health() -> Dict[str, Any]:
    return {"status": "ok", "delay_ms": MOCK_DELAY_MS}


@app.get("/api/mini/home")
async def mini_home(authorization: Optional[str] = Header(default=None)) -> JSONResponse:
    _auth("home", authorization)
    await _delay("home")
    return JSONResponse(HOME_PAYLOAD)


@app.get("/api/mini/resources")
async def mini_resources(
    category: str = Query(default="all"),
    keyword: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    authorization: Optional[str] = Header(default=None),
) -> JSONResponse:
    _auth("resources", authorization)
    await _delay("resources")
    total = 1280
    start = (page - 1) * page_size
    items = [
        _make_resource(start + i + 1)
        for i in range(page_size)
        if start + i < total
    ]
    if category and category != "all":
        items = [it for it in items if it["category"] == category]
    if keyword:
        items = [it for it in items if keyword.lower() in it["title"].lower()]
    return JSONResponse(
        {
            "code": 0,
            "message": "ok",
            "data": {
                "items": items,
                "page": page,
                "page_size": page_size,
                "total": total,
                "categories": RESOURCE_CATEGORIES,
                "filters": {"category": category, "keyword": keyword},
            },
        }
    )


@app.get("/api/mini/resources/{resource_id}")
async def mini_resource_detail(resource_id: str, authorization: Optional[str] = Header(default=None)) -> JSONResponse:
    _auth("resources", authorization)
    await _delay("resources")
    data = _make_resource(1)
    data["id"] = resource_id
    return JSONResponse({"code": 0, "message": "ok", "data": data})


@app.get("/api/mini/demands/{demand_id}")
async def mini_demand_detail(demand_id: str, authorization: Optional[str] = Header(default=None)) -> JSONResponse:
    _auth("demand", authorization)
    await _delay("demand")
    body = dict(DEMAND_PAYLOAD)
    body["data"] = dict(DEMAND_PAYLOAD["data"])
    body["data"]["id"] = demand_id
    return JSONResponse(body)


@app.get("/api/mini/activities")
async def mini_activities(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=ACTIVITY_PAGE_SIZE, ge=1, le=50),
    authorization: Optional[str] = Header(default=None),
) -> JSONResponse:
    _auth("activity", authorization)
    await _delay("activity")
    start = (page - 1) * page_size
    items = [
        _make_activity(start + i + 1)
        for i in range(page_size)
        if start + i < ACTIVITY_TOTAL
    ]
    has_more = start + page_size < ACTIVITY_TOTAL
    cursor = str(start + page_size) if has_more else None
    return JSONResponse(
        {
            "code": 0,
            "message": "ok",
            "data": {
                "items": items,
                "page": page,
                "page_size": page_size,
                "total": ACTIVITY_TOTAL,
                "has_more": has_more,
                "next_cursor": cursor,
            },
        }
    )


@app.get("/api/mini/profile")
async def mini_profile(authorization: Optional[str] = Header(default=None)) -> JSONResponse:
    _auth("profile", authorization)
    await _delay("profile")
    return JSONResponse(PROFILE_PAYLOAD)


def main() -> None:
    import uvicorn

    host = os.environ.get("MOCK_HOST", "127.0.0.1")
    port = int(os.environ.get("MOCK_PORT", "8080"))
    uvicorn.run("app.main:app", host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
