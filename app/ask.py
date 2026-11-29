"""CropGuard 'Ask' feature: general farming questions answered ONLY from the
source library in app/library/.

Flow:  question -> keyword search (BM25) over the library passages
       -> if nothing relevant: say so (no AI call, no guessing)
       -> else Gemini writes a short answer using only the retrieved passages,
          cites them, and states what the sources do NOT say.
"""
import math
import os
import re
from collections import Counter
from pathlib import Path

from . import i18n, pipeline, translate

LIB_DIR = Path(__file__).with_name("library")
TOP_K = 4
MAX_QUESTION = 500

STOP = set("""a an and are as at be but by can do does for from has have how i if in into is it its me my of on or
our so than that the their them then there these they this to up us was we what when where which who why will with
would you your should could may much many get got make use using need needs best way ways""".split())

# Small, transparent synonym groups so a farmer's wording still finds the right passage.
GROUPS = [
    {"rot", "rotting", "rotten", "spoil", "spoilage", "mould", "mold", "fungus", "fungal", "aflatoxin", "mycotoxin"},
    {"dry", "drying", "dried", "moisture"},
    {"grain", "grains", "maize", "cereal", "kernel", "corn"},
    {"yellow", "yellowing", "pale", "chlorosis", "discolour", "discoloration"},
    {"leaf", "leave", "foliage"},
    {"earth", "earthing", "ridge", "ridging", "hilling"},
    {"fertilizer", "fertiliser", "urea", "dap", "nutrient", "deficiency", "nitrogen"},
    {"variety", "varieties", "cultivar", "seed"},
    {"fast", "faster", "fastest", "early", "quick", "maturing", "matures", "maturity"},
    {"store", "storage", "stored", "storing", "crib", "granary"},
]
CANON = {}
for g in GROUPS:
    rep = sorted(g)[0]
    for w in g:
        CANON[w] = rep


def _stem(w):
    for suf in ("ies", "ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def tokens(text):
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in STOP:
            continue
        w = CANON.get(w, CANON.get(_stem(w), _stem(w)))
        out.append(w)
    return out


# ------------------------------------------------------------------ library
def _parse(path: Path):
    raw = path.read_text(encoding="utf-8")
    _, front, body = raw.split("---", 2)
    meta = {}
    for line in front.strip().splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    meta["id"] = path.stem
    passages = [p.strip() for p in body.strip().split("\n\n") if p.strip()]
    return meta, passages


class Library:
    def __init__(self, directory=LIB_DIR):
        self.docs = {}
        self.chunks = []                      # {doc, idx, text, tf, len}
        for f in sorted(Path(directory).glob("*.md")):
            meta, passages = _parse(f)
            self.docs[meta["id"]] = meta
            for i, text in enumerate(passages):
                toks = tokens(meta["title"] + " " + text)
                self.chunks.append({"doc": meta["id"], "idx": i, "text": text,
                                    "tf": Counter(toks), "len": len(toks)})
        n = len(self.chunks) or 1
        self.avg = sum(c["len"] for c in self.chunks) / n
        df = Counter()
        for c in self.chunks:
            df.update(c["tf"].keys())
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def search(self, question, k=TOP_K, k1=1.5, b=0.75):
        q = list(dict.fromkeys(tokens(question)))
        scored = []
        for c in self.chunks:
            score, hit = 0.0, 0
            for t in q:
                f = c["tf"].get(t, 0)
                if not f:
                    continue
                hit += 1
                score += self.idf.get(t, 0) * f * (k1 + 1) / (f + k1 * (1 - b + b * c["len"] / self.avg))
            if hit:
                scored.append((score, hit, c))
        scored.sort(key=lambda x: -x[0])
        return [{"score": s, "hits": h, "chunk": c} for s, h, c in scored[:k]], len(q)

    def passage_view(self, chunk, sid):
        d = self.docs[chunk["doc"]]
        return {"sid": sid, "text": chunk["text"], "doc_id": d["id"], "title": d["title"],
                "publisher": d["publisher"], "year": d["year"], "kind": d["kind"],
                "region": d["region"], "url": d["url"]}


# ------------------------------------------------------------------ answering
MIN_SCORE = float(os.environ.get("CROPGUARD_ASK_MIN_SCORE", "3.0"))
MIN_HITS = int(os.environ.get("CROPGUARD_ASK_MIN_HITS", "2"))

NO_INFO = ("CropGuard has no verified information on that question yet. Please ask an extension officer, "
           "a crop pathologist or your agrovet.")
DEMO_PASSAGES = "Demo mode: no AI answer was written. These are the most relevant passages from the library."
DEMO_NO_AI = "Demo mode: the library has nothing on this question, and answers from AI knowledge need an API key."
NOT_FARMING = ("CropGuard can only help with farming questions. Try asking about crops, pests, diseases, soil, "
               "harvesting or storage.")

ASK_SYSTEM = (
    "You answer farmers' questions for a Kenyan crop advisory app. Use ONLY the numbered source passages "
    "provided. Never add facts, numbers, doses, product names, dates or varieties that are not in the passages. "
    "If the passages do not answer the question, set answerable to false."
)

ASK_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "answerable": {"type": "BOOLEAN"},
        "answer": {"type": "STRING"},
        "gaps": {"type": "STRING"},
        "source_ids": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["answerable", "answer", "source_ids"],
}

AI_SYSTEM = (
    "You are a careful agricultural advisor for smallholder farmers in Kenya. Answer from your general knowledge "
    "in plain, practical language. You are NOT quoting verified sources, so be honest about uncertainty."
)

AI_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "farming_question": {"type": "BOOLEAN"},
        "answer": {"type": "STRING"},
        "certainty": {"type": "STRING", "enum": ["low", "medium", "high"]},
        "uncertainty_note": {"type": "STRING"},
    },
    "required": ["farming_question", "answer", "certainty"],
}


def build_ask_prompt(question, passages, lang="en"):
    lines = []
    for p in passages:
        lines.append(f"[{p['sid']}] ({p['kind']}; {p['publisher']}; {p['year']}; region: {p['region']})\n{p['text']}")
    return (
        "Farmer's question: " + question.strip() + "\n\nSource passages:\n" + "\n\n".join(lines) + "\n\n"
        "Rules:\n"
        "1. Write a short, plain-language answer (under 150 words) using only the passages. Simple steps are fine.\n"
        "2. Put the ids of the passages you used in source_ids, for example [\"S1\",\"S3\"].\n"
        "3. In gaps, state plainly anything the question asks that the passages do NOT say (for example a month, "
        "a season, a country, a dose or a variety). If the sources come from another country or region, say so. "
        "Leave gaps empty only if nothing is missing.\n"
        "4. If the passages do not answer the question, set answerable to false and leave answer empty.\n"
        "5. Do not recommend pesticides or doses unless a passage does. Do not claim certainty the sources do not give.\n"
        f"6. Write answer and gaps in {i18n.language_name(lang)}. Keep all numbers, units and names exactly as in the passages."
    )


def build_ai_prompt(question, lang="en"):
    return (
        "Farmer's question: " + question.strip() + "\n\n"
        "Rules:\n"
        "1. Only farming questions (crops, soil, pests, diseases, harvest, storage, livestock husbandry, farm practice). "
        "For anything else set farming_question to false and leave answer empty.\n"
        "2. Answer in under 170 words, with practical steps where useful.\n"
        "3. Do NOT give pesticide, herbicide or fungicide product names, mixing rates or doses. Say instead that the "
        "right registered product and dose must be confirmed with an agrovet or extension officer. Non-chemical "
        "practices and general approaches are fine.\n"
        "4. Do not invent specific variety names, dates, figures or statistics. If you are not sure, say so and set "
        "certainty to low. Best practice in Kenya changes with altitude, rainfall and soil, so say so where relevant.\n"
        "5. uncertainty_note: one sentence on what the farmer should confirm locally before acting.\n"
        f"6. Write answer and uncertainty_note in {i18n.language_name(lang)}."
    )


def no_info(reason, demo, lang="en", passages=None):
    return {
        "outcome": "no_verified_info", "demo": demo, "answer": None, "gaps": None,
        "message": i18n.tr(reason, lang), "sources": [], "passages": passages or [],
        "caution": i18n.tr(pipeline.SHORT_CAUTION, lang), "disclaimer": i18n.tr(pipeline.DISCLAIMER, lang),
    }


def ask(question: str, lib: Library, lang: str = "en") -> dict:
    question = (question or "").strip()
    if len(question) < 3:
        raise ValueError("Please type your question.")
    if len(question) > MAX_QUESTION:
        raise ValueError(f"Please keep your question under {MAX_QUESTION} characters.")
    lang = i18n.norm(lang)
    demo = not pipeline.live_mode()

    # A Kiswahili question is turned into English only to search the English library.
    search_q = translate.question_to_english(question) if (lang == "sw" and not demo) else question
    hits, nq = lib.search(search_q)
    relevant = [h for h in hits if h["score"] >= MIN_SCORE and h["hits"] >= min(MIN_HITS, max(nq, 1))]
    passages = [lib.passage_view(h["chunk"], f"S{i + 1}") for i, h in enumerate(relevant)]

    if passages and demo:
        r = no_info(DEMO_PASSAGES, True, lang, passages)
        r["outcome"] = "passages_only"
        r["sources"] = _sources(passages)
        return r

    if passages:                                   # 1) try to answer from the cited sources
        out = pipeline.gemini_json([{"text": build_ask_prompt(question, passages, lang)}], ASK_SCHEMA, ASK_SYSTEM)
        valid = {p["sid"] for p in passages}
        used = [s for s in (out or {}).get("source_ids", []) if s in valid]
        answer = str((out or {}).get("answer", "")).strip()
        if out and out.get("answerable") and answer and used:
            used_passages = [p for p in passages if p["sid"] in used]
            return {
                "outcome": "answered", "demo": False, "answer": answer[:1500],
                "gaps": (str(out.get("gaps") or "").strip()[:600] or None),
                "message": None, "sources": _sources(used_passages), "passages": used_passages,
                "caution": i18n.tr(pipeline.SHORT_CAUTION, lang), "disclaimer": i18n.tr(pipeline.DISCLAIMER, lang),
                "model": pipeline.model_name(),
            }

    if demo:                                       # 2) AI general knowledge needs a key
        return no_info(DEMO_NO_AI, True, lang)

    out = pipeline.gemini_json([{"text": build_ai_prompt(question, lang)}], AI_SCHEMA, AI_SYSTEM)
    fq = (out or {}).get("farming_question")
    answer = str((out or {}).get("answer", "")).strip()
    if out is None or fq not in (True, False):
        return no_info(NO_INFO, False, lang, passages)
    if fq is False:
        r = no_info(NOT_FARMING, False, lang)
        r["outcome"] = "not_farming"
        return r
    if not answer:
        return no_info(NO_INFO, False, lang, passages)
    return {
        "outcome": "ai_knowledge", "demo": False, "answer": answer[:1500],
        "certainty": out.get("certainty") if out.get("certainty") in ("low", "medium", "high") else "low",
        "gaps": (str(out.get("uncertainty_note") or "").strip()[:400] or None),
        "message": None, "sources": [], "passages": [], "sources_checked": True,
        "caution": i18n.tr(pipeline.SHORT_CAUTION, lang), "disclaimer": i18n.tr(pipeline.DISCLAIMER, lang),
        "model": pipeline.model_name(),
    }


def _sources(passages):
    seen, out = set(), []
    for p in passages:
        if p["doc_id"] in seen:
            continue
        seen.add(p["doc_id"])
        out.append({k: p[k] for k in ("title", "publisher", "year", "kind", "region", "url")})
    return out
