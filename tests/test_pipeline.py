import io
import sys
from pathlib import Path

import httpx
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import pipeline  # noqa: E402

KB = pipeline.load_kb()


def png_bytes(size=(64, 64), color=(30, 120, 40)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "PNG")
    return b.getvalue()


def answer(label, conf="high", subject="plant_leaf", alts=None):
    return {"subject": subject, "label_id": label, "confidence": conf,
            "visible_symptoms": ["ragged holes"], "alternative_label_ids": alts or []}


# ------------------------------------------------------------ images
def test_prepare_image_strips_exif_and_resizes():
    img = Image.new("RGB", (3000, 2000), (10, 200, 10))
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMaker"          # a tag that must not survive
    b = io.BytesIO(); img.save(b, "JPEG", exif=exif)
    out = pipeline.prepare_image(b.getvalue())
    res = Image.open(io.BytesIO(out))
    assert max(res.size) <= pipeline.MAX_SIDE
    assert len(res.getexif()) == 0


def test_prepare_image_rejects_non_image_and_empty_and_huge():
    with pytest.raises(pipeline.ImageError):
        pipeline.prepare_image(b"not an image at all")
    with pytest.raises(pipeline.ImageError):
        pipeline.prepare_image(b"")
    with pytest.raises(pipeline.ImageError):
        pipeline.prepare_image(b"0" * (pipeline.MAX_BYTES + 1))


# ------------------------------------------------------------ normalise / decide
def test_normalise_forces_allowed_values():
    n = pipeline.normalise({"subject": "banana", "label_id": "tomato_early_blight",
                            "confidence": "certain", "visible_symptoms": ["x" * 500] + [""] * 3 + list("abcdefgh"),
                            "alternative_label_ids": ["maize_common_rust", "nonsense"]}, KB, "maize")
    assert n["subject"] == "other"                  # unknown subject
    assert n["label_id"] == "none"                  # label from the wrong crop
    assert n["confidence"] == "low"                 # unknown confidence word
    assert len(n["visible_symptoms"]) <= 6 and len(n["visible_symptoms"][0]) <= 160
    assert n["alternative_label_ids"] == ["maize_common_rust"]


@pytest.mark.parametrize("norm,agree,min_conf,expected", [
    ({"subject": "plant_leaf", "label_id": "maize_common_rust", "confidence": "high"}, True, "high", "identified"),
    ({"subject": "plant_leaf", "label_id": "maize_common_rust", "confidence": "medium"}, True, "high", "possible_verify"),
    ({"subject": "plant_leaf", "label_id": "maize_common_rust", "confidence": "medium"}, True, "medium", "identified"),
    ({"subject": "plant_leaf", "label_id": "maize_common_rust", "confidence": "high"}, False, "high", "possible_verify"),
    ({"subject": "other", "label_id": "maize_common_rust", "confidence": "high"}, True, "high", "not_identified"),
    ({"subject": "plant_leaf", "label_id": "none", "confidence": "high"}, True, "high", "not_identified"),
])
def test_decide(norm, agree, min_conf, expected):
    assert pipeline.decide(norm, agree, min_conf)[0] == expected


# ------------------------------------------------------------ identify (Gemini faked)
@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("CROPGUARD_MIN_CONFIDENCE", "high")


def fake(monkeypatch, *answers):
    seq = list(answers)
    monkeypatch.setattr(pipeline, "call_gemini", lambda img, prompt: seq.pop(0))


def test_confident_sourced_condition_returns_kb_advice(live, monkeypatch):
    fake(monkeypatch, answer("tomato_tuta_absoluta"))
    r = pipeline.identify(b"img", "tomato", KB)
    assert r["outcome"] == "identified" and r["demo"] is False
    assert r["advice_status"] == "sourced"
    assert any("neem" in t.lower() for t in r["advice"]["botanical"])
    assert r["sources"] and r["disclaimer"]


def test_identified_but_unsourced_has_no_advice(live, monkeypatch):
    fake(monkeypatch, answer("tomato_early_blight"))
    r = pipeline.identify(b"img", "tomato", KB)
    assert r["outcome"] == "identified"
    assert r["advice"] is None and r["advice_status"] == "pending_sourcing"


def test_uncertain_result_never_shows_advice(live, monkeypatch):
    fake(monkeypatch, answer("tomato_tuta_absoluta", conf="medium", alts=["tomato_early_blight"]))
    r = pipeline.identify(b"img", "tomato", KB)
    assert r["outcome"] == "possible_verify"
    assert r["advice"] is None
    assert [a["id"] for a in r["alternatives"]] == ["tomato_early_blight"]


def test_label_from_wrong_crop_is_not_identified(live, monkeypatch):
    fake(monkeypatch, answer("maize_common_rust"))
    r = pipeline.identify(b"img", "tomato", KB)
    assert r["outcome"] == "not_identified" and r["condition"] is None


def test_disagreeing_runs_downgrade_to_possible_verify(live, monkeypatch):
    fake(monkeypatch, answer("maize_common_rust"), answer("maize_common_rust"), answer("maize_gray_leaf_spot"))
    r = pipeline.identify(b"img", "maize", KB, runs=3)
    assert r["outcome"] == "possible_verify"
    assert r["condition"]["id"] == "maize_common_rust"


def test_agreeing_runs_use_lowest_confidence(live, monkeypatch):
    fake(monkeypatch, answer("maize_common_rust", "high"), answer("maize_common_rust", "medium"))
    r = pipeline.identify(b"img", "maize", KB, runs=2)
    assert r["confidence"] == "medium" and r["outcome"] == "possible_verify"


def test_demo_mode_is_flagged_and_never_identified(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = pipeline.identify(b"x" * 100, "maize", KB)
    assert r["demo"] is True and r["model"] == "demo"
    assert r["outcome"] == "possible_verify" and r["advice"] is None


# ------------------------------------------------------------ call_gemini (HTTP faked)
def _resp(status, payload=None):
    return httpx.Response(status, json=payload, request=httpx.Request("POST", "http://x"))


def test_call_gemini_builds_request_and_parses(live, monkeypatch):
    seen = {}

    def post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, json=json, headers=headers)
        text = '{"subject":"plant_leaf","label_id":"maize_common_rust","confidence":"high","visible_symptoms":["pustules"]}'
        return _resp(200, {"candidates": [{"content": {"parts": [{"text": text}]}}]})

    monkeypatch.setattr(httpx, "post", post)
    out = pipeline.call_gemini(b"jpegbytes", "PROMPT")
    assert out["label_id"] == "maize_common_rust"
    assert seen["headers"]["x-goog-api-key"] == "test-key"
    assert "test-key" not in seen["url"]                       # key goes in a header, not the URL
    parts = seen["json"]["contents"][0]["parts"]
    assert parts[0]["text"] == "PROMPT" and parts[1]["inlineData"]["mimeType"] == "image/jpeg"
    assert seen["json"]["generationConfig"]["temperature"] == 0


@pytest.mark.parametrize("status", [429, 400, 403, 500])
def test_call_gemini_http_errors_become_service_errors(live, monkeypatch, status):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _resp(status, {"error": "test-key leaked?"}))
    with pytest.raises(pipeline.ServiceError) as e:
        pipeline.call_gemini(b"x", "p")
    assert "test-key" not in str(e.value)


def test_call_gemini_timeout_and_garbage(live, monkeypatch):
    def boom(*a, **k): raise httpx.ReadTimeout("slow")
    monkeypatch.setattr(httpx, "post", boom)
    with pytest.raises(pipeline.ServiceError):
        pipeline.call_gemini(b"x", "p")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _resp(200, {"candidates": [{"content": {"parts": [{"text": "not json"}]}}]}))
    with pytest.raises(pipeline.ServiceError):
        pipeline.call_gemini(b"x", "p")


def test_call_gemini_blocked_prompt_is_not_identified(live, monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _resp(200, {"promptFeedback": {"blockReason": "SAFETY"}}))
    out = pipeline.call_gemini(b"x", "p")
    assert out["label_id"] == "none"


def test_prompt_lists_only_the_chosen_crops_labels():
    p = pipeline.build_prompt(KB, "tomato")
    assert "tomato_early_blight" in p and "maize_common_rust" not in p
    assert "Do not give treatment advice" in p
