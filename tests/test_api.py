import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import main, pipeline  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)     # demo mode
    main._hits.clear()
    return TestClient(main.app)


def png():
    b = io.BytesIO(); Image.new("RGB", (80, 80), (20, 140, 30)).save(b, "PNG"); return b.getvalue()


def test_health_reports_demo_mode(client):
    assert client.get("/api/health").json() == {"status": "ok", "mode": "demo", "model": None}


def test_kb_endpoint_lists_conditions(client):
    kb = client.get("/api/kb").json()
    assert set(kb["crops"]) == {"maize", "tomato", "beans", "potato", "kale", "cabbage", "cassava", "sorghum", "banana"} and kb["disclaimer"]
    assert any(c["id"] == "tomato_tuta_absoluta" for c in kb["conditions"])


def test_every_crop_has_conditions_and_unsourced_entries_carry_no_advice(client):
    kb = client.get("/api/kb").json()
    for crop in kb["crops"]:
        conds = [c for c in kb["conditions"] if c["crop"] == crop]
        assert any(c["type"] == "healthy" for c in conds) and len(conds) >= 3
    for c in kb["conditions"]:
        if c["status"] == "pending_sourcing":
            assert not any(c["treatments"].values()), c["id"]


def test_identify_demo_works_for_new_crops(client):
    for crop in ("beans", "potato", "kale", "cabbage", "cassava", "sorghum", "banana"):
        r = client.post("/api/identify", data={"crop": crop}, files={"image": ("leaf.png", png(), "image/png")})
        assert r.status_code == 200 and r.json()["crop"] == crop


def test_identify_demo_ok(client):
    r = client.post("/api/identify", data={"crop": "maize"}, files={"image": ("leaf.png", png(), "image/png")})
    assert r.status_code == 200
    j = r.json()
    assert j["demo"] is True and j["outcome"] in ("possible_verify", "identified", "not_identified")
    assert j["advice"] is None


def test_identify_rejects_bad_input(client):
    ok = {"image": ("leaf.png", png(), "image/png")}
    assert client.post("/api/identify", data={"crop": "wheat"}, files=ok).status_code == 400
    assert client.post("/api/identify", files=ok).status_code == 422                       # crop missing
    assert client.post("/api/identify", data={"crop": "maize"}).status_code == 422         # image missing
    bad = client.post("/api/identify", data={"crop": "maize"}, files={"image": ("a.png", b"hello", "image/png")})
    assert bad.status_code == 400 and "valid image" in bad.json()["detail"]
    big = client.post("/api/identify", data={"crop": "maize"},
                      files={"image": ("big.jpg", b"0" * (pipeline.MAX_BYTES + 10), "image/jpeg")})
    assert big.status_code == 413


def test_service_error_becomes_503(client, monkeypatch):
    def boom(*a, **k): raise pipeline.ServiceError("The AI service is busy right now. Please try again in a minute.")
    monkeypatch.setattr(pipeline, "identify", boom)
    r = client.post("/api/identify", data={"crop": "maize"}, files={"image": ("l.png", png(), "image/png")})
    assert r.status_code == 503 and "busy" in r.json()["detail"]


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 2)
    f = lambda: client.post("/api/identify", data={"crop": "maize"}, files={"image": ("l.png", png(), "image/png")})
    assert f().status_code == 200 and f().status_code == 200
    assert f().status_code == 429


def test_static_page_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "CropGuard" in r.text
