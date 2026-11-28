import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import ask, main, pipeline  # noqa: E402

LIB = ask.Library()

EXAMPLES = {   # farmer's own wording -> a document that must be among the top results
    "How do I dry my grains safely to prevent rotting": {"fao-natural-drying", "fao-grain-drying-storage-africa"},
    "How do I fix pale yellow leaves on my crops": {"standard-maize-deficiency", "farmpedia-leaf-colour"},
    "How do I earth up my turmeric in October": {"kau-turmeric-aftercultivation"},
    "Which local beans varieties grow fastest during short rains": {"organicfarmer-bean-varieties", "aiccra-nyota-beans"},
}
OFF_TOPIC = ["What is the capital of France", "How do I treat mastitis in my dairy cow",
             "How do I register a company", "How much does a tractor cost", "How do I keep my chicken from getting sick"]


def test_library_is_well_formed():
    assert len(LIB.docs) >= 9
    for d in LIB.docs.values():
        for k in ("title", "publisher", "year", "kind", "region", "url"):
            assert d[k], (d["id"], k)
        assert d["url"].startswith("https://")
    assert all(c["text"] and c["len"] > 5 for c in LIB.chunks)


@pytest.mark.parametrize("question,expected", EXAMPLES.items())
def test_example_questions_find_the_right_sources(question, expected):
    hits, nq = LIB.search(question)
    relevant = [h for h in hits if h["score"] >= ask.MIN_SCORE and h["hits"] >= min(ask.MIN_HITS, nq)]
    assert relevant, "should be answerable from the library"
    assert expected & {h["chunk"]["doc"] for h in relevant}


@pytest.mark.parametrize("question", OFF_TOPIC)
def test_off_topic_goes_to_ai_which_declines_non_farming(question, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    calls = []

    def f(parts, schema, system=None):
        calls.append(system)
        return {"farming_question": False, "answer": "", "certainty": "low"}
    monkeypatch.setattr(pipeline, "gemini_json", f)
    r = ask.ask(question, LIB)
    assert r["outcome"] == "not_farming" and r["answer"] is None and r["caution"]
    assert len(calls) == 1 and "agricultural advisor" in calls[0]       # library had nothing, so only the AI-knowledge call


@pytest.mark.parametrize("question", OFF_TOPIC)
def test_off_topic_in_demo_mode_needs_a_key(question, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = ask.ask(question, LIB)
    assert r["outcome"] == "no_verified_info" and "API key" in r["message"]


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")


def fake_ai(monkeypatch, *outs):
    seen = {"calls": []}
    seq = list(outs)

    def f(parts, schema, system=None):
        seen.update(parts=parts, schema=schema, system=system)
        seen["calls"].append((parts[0]["text"], system))
        return seq.pop(0) if len(seq) > 1 else seq[0]
    monkeypatch.setattr(pipeline, "gemini_json", f)
    return seen


def test_answered_with_valid_sources_and_gaps(live, monkeypatch):
    seen = fake_ai(monkeypatch, {"answerable": True, "answer": "Earth up after 60 days.", "gaps": "No month given; source is from Kerala, India.",
                                 "source_ids": ["S1", "S99"]})
    r = ask.ask("How do I earth up my turmeric in October", LIB)
    assert r["outcome"] == "answered" and r["answer"].startswith("Earth up")
    assert "Kerala" in r["gaps"]
    assert [p["sid"] for p in r["passages"]] == ["S1"]                  # invented id S99 is dropped
    assert r["sources"][0]["url"].startswith("https://celkau.in")
    assert r["caution"] and "agrovet" in r["caution"]
    prompt = seen["parts"][0]["text"]
    assert "[S1]" in prompt and "ONLY" in seen["system"] and "do NOT say" in prompt


@pytest.mark.parametrize("out", [
    None,                                                                      # blocked by safety filter
    {"answerable": False, "answer": "", "source_ids": []},
    {"answerable": True, "answer": "Sure!", "source_ids": []},                 # answer without a cited source
    {"answerable": True, "answer": "Sure!", "source_ids": ["S42"]},            # cites a source that was not provided
    {"answerable": True, "answer": "   ", "source_ids": ["S1"]},
])
def test_unsupported_answers_become_no_verified_info(live, monkeypatch, out):
    fake_ai(monkeypatch, out)
    r = ask.ask("How do I dry my grains safely to prevent rotting", LIB)
    assert r["outcome"] == "no_verified_info" and r["answer"] is None and r["passages"]


def test_demo_mode_returns_passages_only(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = ask.ask("How do I dry my grains safely to prevent rotting", LIB)
    assert r["outcome"] == "passages_only" and r["demo"] and r["answer"] is None
    assert r["passages"] and r["sources"]


def test_question_validation():
    with pytest.raises(ValueError):
        ask.ask("  ", LIB)
    with pytest.raises(ValueError):
        ask.ask("x" * (ask.MAX_QUESTION + 1), LIB)


# ---------------------------------------------------------------- API
@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    main._hits.clear()
    return TestClient(main.app)


def test_api_ask_and_sources(client):
    r = client.post("/api/ask", json={"question": "How do I dry my grains safely to prevent rotting"})
    assert r.status_code == 200 and r.json()["outcome"] == "passages_only"
    assert client.post("/api/ask", json={"question": "What is the capital of France"}).json()["outcome"] == "no_verified_info"
    assert client.post("/api/ask", json={"question": ""}).status_code == 400
    assert client.post("/api/ask", json={"question": "x" * 501}).status_code == 400
    assert client.post("/api/ask", json={}).status_code == 422
    s = client.get("/api/sources").json()
    assert s["count"] >= 9 and all(d["url"] for d in s["documents"])


def test_api_ask_service_error_is_503(client, monkeypatch):
    def boom(*a, **k): raise pipeline.ServiceError("The AI service is busy right now. Please try again in a minute.")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(pipeline, "gemini_json", boom)
    r = client.post("/api/ask", json={"question": "How do I dry my grains safely to prevent rotting"})
    assert r.status_code == 503 and "busy" in r.json()["detail"]


def test_caution_text_everywhere():
    assert "AI can make mistakes" in pipeline.DISCLAIMER and "AI can make mistakes" in pipeline.SHORT_CAUTION
    for words in ("crop pathologist", "agriculturalist", "agrovet"):
        assert words in pipeline.DISCLAIMER and words in pipeline.SHORT_CAUTION


# ---------------------------------------------------------------- AI-knowledge fallback
AI_OK = {"farming_question": True, "answer": "Mulch the soil and water in the morning.", "certainty": "medium",
         "uncertainty_note": "Confirm timing for your altitude with an extension officer."}


def test_ai_knowledge_answer_is_labelled_and_has_no_sources(live, monkeypatch):
    seen = fake_ai(monkeypatch, AI_OK)
    r = ask.ask("How do I keep soil moisture in my vegetable garden", LIB)
    assert r["outcome"] == "ai_knowledge" and r["sources"] == [] and r["passages"] == []
    assert r["certainty"] == "medium" and "extension officer" in r["gaps"]
    text, system = seen["calls"][-1]
    assert "Do NOT give pesticide" in text and "English" in text and "agricultural advisor" in system
    assert "agrovet" in r["caution"]


def test_unanswered_by_sources_falls_back_to_ai_knowledge(live, monkeypatch):
    seen = fake_ai(monkeypatch, {"answerable": False, "answer": "", "source_ids": []}, AI_OK)
    r = ask.ask("How do I dry my grains safely to prevent rotting", LIB)
    assert r["outcome"] == "ai_knowledge" and len(seen["calls"]) == 2
    assert "ONLY" in seen["calls"][0][1] and "agricultural advisor" in seen["calls"][1][1]


def test_sourced_answer_is_preferred_over_ai_knowledge(live, monkeypatch):
    seen = fake_ai(monkeypatch, {"answerable": True, "answer": "Dry it.", "gaps": "", "source_ids": ["S1"]})
    r = ask.ask("How do I dry my grains safely to prevent rotting", LIB)
    assert r["outcome"] == "answered" and len(seen["calls"]) == 1


@pytest.mark.parametrize("out", [None, {"answer": "x"}, {"farming_question": True, "answer": "", "certainty": "low"}])
def test_bad_ai_knowledge_output_is_no_verified_info(live, monkeypatch, out):
    fake_ai(monkeypatch, out)
    assert ask.ask("How do I keep soil moisture in my vegetable garden", LIB)["outcome"] == "no_verified_info"


# ---------------------------------------------------------------- Kiswahili
def test_swahili_question_is_translated_for_search_and_answered_in_swahili(live, monkeypatch):
    from app import translate
    monkeypatch.setattr(translate, "question_to_english", lambda q: "How do I dry my grains safely to prevent rotting")
    seen = fake_ai(monkeypatch, {"answerable": True, "answer": "Kausha nafaka juu ya turubai.", "gaps": "", "source_ids": ["S1"]})
    r = ask.ask("Nawezaje kukausha nafaka ili zisioze?", LIB, "sw")
    assert r["outcome"] == "answered" and "Kiswahili" in seen["calls"][0][0]
    assert r["caution"].startswith("AI inaweza kukosea")


def test_swahili_messages_for_no_info_and_not_farming(live, monkeypatch):
    from app import translate
    monkeypatch.setattr(translate, "question_to_english", lambda q: q)
    fake_ai(monkeypatch, {"farming_question": False, "answer": "", "certainty": "low"})
    r = ask.ask("Mji mkuu wa Ufaransa ni upi?", LIB, "sw")
    assert r["outcome"] == "not_farming" and "kilimo" in r["message"]


def test_translate_number_guard():
    from app import translate
    assert translate.numbers_preserved("Use 40 ml per 20 L, 23.4%", "Tumia 40 ml kwa lita 20 L, 23,4%")
    assert not translate.numbers_preserved("Use 40 ml per 20 L", "Tumia 4 ml kwa 20 L")
    assert not translate.numbers_preserved("Weed at 60, 120 and 150 days", "Palilia siku 60 na 120")


def test_translate_texts_accepts_good_and_rejects_bad(live, monkeypatch):
    from app import translate
    src = ["Earth up after 60 days.", "Use 40 ml per 20 L."]
    monkeypatch.setattr(pipeline, "gemini_json", lambda *a, **k: {"translations": ["Pandishia udongo baada ya siku 60.", "Tumia ml 40 kwa L 20."]})
    out, ok = translate.translate_texts(src, "sw")
    assert ok and out[0].startswith("Pandishia")
    monkeypatch.setattr(pipeline, "gemini_json", lambda *a, **k: {"translations": ["Pandishia udongo baada ya siku 60.", "Tumia ml 4 kwa L 20."]})
    assert translate.translate_texts(src, "sw") == (src, False)                    # a number changed -> English kept
    monkeypatch.setattr(pipeline, "gemini_json", lambda *a, **k: {"translations": ["moja"]})
    assert translate.translate_texts(src, "sw") == (src, False)                    # wrong length
    monkeypatch.setattr(pipeline, "gemini_json", lambda *a, **k: None)
    assert translate.translate_texts(src, "sw") == (src, False)                    # blocked
    assert translate.translate_texts(src, "en") == (src, False)                    # not Kiswahili


def test_translate_texts_demo_mode_returns_original(monkeypatch):
    from app import translate
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert translate.translate_texts(["a 1"], "sw") == (["a 1"], False)


# ---------------------------------------------------------------- API with language header
def test_api_language_header(client):
    sw = {"x-lang": "sw"}
    kb = client.get("/api/kb", headers=sw).json()
    assert kb["caution"].startswith("AI inaweza kukosea") and kb["disclaimer"].startswith("AI inaweza kukosea")
    assert next(c for c in kb["conditions"] if c["id"] == "maize_fall_armyworm")["name_sw"] == "Viwavi jeshi vamizi"
    assert client.get("/api/kb").json()["caution"].startswith("AI can make mistakes")
    r = client.post("/api/ask", json={"question": ""}, headers=sw)
    assert r.status_code == 400 and "swali" in r.json()["detail"]
    r = client.post("/api/ask", json={"question": "How do I dry my grains safely to prevent rotting"}, headers=sw)
    assert r.json()["caution"].startswith("AI inaweza kukosea") and "Hali ya majaribio" in r.json()["message"]


def test_api_identify_in_swahili_and_translate_endpoint(client):
    import io
    from PIL import Image
    b = io.BytesIO(); Image.new("RGB", (60, 60), (10, 120, 10)).save(b, "PNG")
    r = client.post("/api/identify", data={"crop": "maize"}, files={"image": ("l.png", b.getvalue(), "image/png")}, headers={"x-lang": "sw"})
    j = r.json()
    assert r.status_code == 200 and j["reason"].startswith("Mfanano") and j["caution"].startswith("AI inaweza")
    bad = client.post("/api/identify", data={"crop": "maize"}, files={"image": ("a.png", b"hello", "image/png")}, headers={"x-lang": "sw"})
    assert bad.status_code == 400 and "picha halali" in bad.json()["detail"]
    t = client.post("/api/translate", json={"texts": ["Earth up after 60 days."]}, headers={"x-lang": "sw"}).json()
    assert t == {"texts": ["Earth up after 60 days."], "translated": False}        # demo mode: unchanged
    assert client.post("/api/translate", json={"texts": ["x"] * 21}).status_code == 400
