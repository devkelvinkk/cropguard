"""AI translation helpers (English -> Kiswahili) with a safety check.

Treatment advice contains numbers (doses, percentages, days). A translation is
accepted ONLY if every number in each source text is still present in the
translated text; otherwise the original English is returned unchanged.
"""
import re

from . import i18n, pipeline

MAX_ITEMS = 20
MAX_CHARS = 1500
_NUM = re.compile(r"\d+(?:[.,]\d+)?")

TR_SYSTEM = (
    "You are a careful translator for a farming advice app. Translate faithfully into the requested language. "
    "Keep every number, unit, percentage, product name, brand name and scientific name exactly as written. "
    "Do not add, remove or change any advice, warning or condition."
)
TR_SCHEMA = {"type": "OBJECT",
             "properties": {"translations": {"type": "ARRAY", "items": {"type": "STRING"}}},
             "required": ["translations"]}


def _numbers(s):
    return sorted(n.replace(",", ".") for n in _NUM.findall(s))


def numbers_preserved(src: str, out: str) -> bool:
    have = _numbers(out)
    for n in _numbers(src):
        if n in have:
            have.remove(n)
        else:
            return False
    return True


def translate_texts(texts, lang):
    """Returns (texts, translated: bool). Never raises for bad AI output."""
    texts = [str(t)[:MAX_CHARS] for t in texts][:MAX_ITEMS]
    if i18n.norm(lang) != "sw" or not texts or not pipeline.live_mode():
        return texts, False
    prompt = ("Translate each of these English texts into Kiswahili. Return the translations in the same order, "
              "one per input.\n" + "\n".join(f"{i + 1}. {t}" for i, t in enumerate(texts)))
    try:
        out = pipeline.gemini_json([{"text": prompt}], TR_SCHEMA, TR_SYSTEM)
    except pipeline.ServiceError:
        return texts, False
    tr = (out or {}).get("translations")
    if not isinstance(tr, list) or len(tr) != len(texts) or not all(isinstance(x, str) and x.strip() for x in tr):
        return texts, False
    if not all(numbers_preserved(s, t) for s, t in zip(texts, tr)):
        return texts, False
    return [t.strip() for t in tr], True


def question_to_english(question: str) -> str:
    """Used only to search the English library with a Kiswahili question."""
    if not pipeline.live_mode():
        return question
    schema = {"type": "OBJECT", "properties": {"english": {"type": "STRING"}}, "required": ["english"]}
    try:
        out = pipeline.gemini_json([{"text": "Translate this farmer's question into plain English. "
                                              "Return only the translation.\n" + question}], schema,
                                   "You translate farmers' questions into English. Do not answer them.")
    except pipeline.ServiceError:
        return question
    en = str((out or {}).get("english", "")).strip()
    return en[:500] if en else question
