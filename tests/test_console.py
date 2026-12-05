import asyncio
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app as console
from roompilot_models import Product, RoomPilotError
from roompilot_core import plan_budget, review_compatibility


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(console, "VAR", tmp_path)
    monkeypatch.setattr(console, "MEDIA", tmp_path)
    monkeypatch.setenv("ROOMPILOT_ACCESS_CODE", "test-only-code")
    monkeypatch.setenv("ENABLE_PAID_CALLS", "false")
    console.TASKS.clear()
    with TestClient(console.app) as test:
        yield test


def photo():
    output = io.BytesIO()
    Image.new("RGB", (40, 30), "white").save(output, "PNG")
    return output.getvalue()


def test_home_and_setup_status_expose_no_keys(client):
    assert client.get("/").status_code == 200
    response = client.get("/api/status")
    assert response.status_code == 200
    assert response.json()["paid_calls_enabled"] is False
    assert "api_key" not in response.text.lower()
    assert client.get("/api/jobs").status_code == 403


def test_upload_validates_photo_and_access_before_work(client):
    response = client.post("/api/jobs", files={"photo": ("room.png", photo(), "image/png")})
    assert response.status_code == 403
    response = client.post("/api/jobs", files={"photo": ("bad.png", b"not an image", "image/png")}, headers={"X-RoomPilot-Code": "test-only-code"})
    assert response.status_code == 400
    assert response.json()["error"] == "invalid_image"


def test_console_end_to_end_uses_shared_stage_functions_and_preserves_state(client, monkeypatch):
    seen = []
    async def simulated_provider_work(role, job, settings, save, load_image, publish_image, *, options=None):
        seen.append(role)
        if role == "analyst":
            data, mime = await load_image(job.image_ref)
            assert data and mime == "image/jpeg"
            job.room = {"summary": "Test kitchen"}
        elif role == "scout":
            job.products = [Product(id=c, category=c, title=c + " test model", source_url="https://www.ikea.com/us/en/p/" + c,
                price_cents=20000) for c in job.brief.categories]
        elif role == "budget":
            plan_budget(job)
        elif role == "reviewer":
            review_compatibility(job)
        elif role == "visualizer":
            job.review["product_images"] = []
            job.status = "products_ready"
        save(job)
    monkeypatch.setattr(console, "run_specialist", simulated_provider_work)
    headers = {"X-RoomPilot-Code": "test-only-code"}
    result = client.post("/api/jobs", files={"photo": ("kitchen.png", photo(), "image/png")},
        data={"budget_usd": "1000", "style": "Matte black"}, headers=headers)
    assert result.status_code == 200
    job_id = result.json()["id"]
    # TestClient executes provider-free steps quickly, then stored state is polled.
    for _ in range(10):
        result = client.get("/api/jobs/" + job_id, headers=headers)
        if result.json()["status"] == "products_ready":
            break
    value = result.json()
    assert value["status"] == "products_ready"
    assert seen[:6] == list(console.PIPELINE)
    assert value["review"]["total_cents"] == 60000
    rejected = client.post(f"/api/jobs/{job_id}/action", headers=headers, json={"action": "preview", "confirmed": False})
    assert rejected.status_code == 400
    assert client.get(value["original_url"]).status_code == 200
