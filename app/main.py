"""CropGuard web API.  Run:  uvicorn app.main:app --reload"""
import os
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool



def _load_env_file(path: Path) -> None:
    """Read KEY=value lines from a local .env file into the environment.

    Lets the app find GEMINI_API_KEY and GEMINI_MODEL however it is started
    (any terminal, or VS Code's Run button). Values already set in the
    terminal win. The .env file is listed in .gitignore, so it is never pushed.
    Skipped while the automated tests run, so they always start in demo mode.
    """
    if "pytest" in sys.modules or not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_env_file(Path(__file__).resolve().parent.parent / ".env")

from . import ask as askmod
from . import i18n, pipeline, translate

app = FastAPI(title="CropGuard", docs_url=None, redoc_url=None)
KB = pipeline.load_kb()
LIB = askmod.Library()

RATE_LIMIT = int(os.environ.get("CROPGUARD_RATE_PER_MIN", "12"))
_hits = defaultdict(deque)


def _lang(request: Request) -> str:
    return i18n.norm(request.headers.get("x-lang"))


def _err(request: Request, status: int, msg: str):
    return HTTPException(status, i18n.tr(msg, _lang(request)))


def _rate_ok(ip: str) -> bool:
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        return False
    q.append(now)
    return True


@app.get("/api/health")
def health():
    live = pipeline.live_mode()
    return {"status": "ok", "mode": "live" if live else "demo",
            "model": pipeline.model_name() if live else None}


@app.get("/api/kb")
def kb_public(request: Request):
    """Library content for the browser (works offline once cached)."""
    return {
        "version": KB["version"],
        "crops": KB["crops"],
        "conditions": [
            {**{k: c[k] for k in ("id", "crop", "type", "name", "look_hint", "status", "treatments", "sources")},
             "name_sw": c.get("name_sw")}
            for c in KB["conditions"]
        ],
        "disclaimer": i18n.tr(pipeline.DISCLAIMER, _lang(request)),
        "caution": i18n.tr(pipeline.SHORT_CAUTION, _lang(request)),
    }


@app.post("/api/identify")
async def identify(request: Request, crop: str = Form(...), image: UploadFile = File(...)):
    ip = request.client.host if request.client else "unknown"
    if not _rate_ok(ip):
        raise _err(request, 429, "Too many requests. Please wait a minute and try again.")
    if crop not in KB["crops"]:
        raise _err(request, 400, "Unsupported crop.")
    raw = await image.read(pipeline.MAX_BYTES + 1)
    if len(raw) > pipeline.MAX_BYTES:
        raise _err(request, 413, "The image is too large (limit 6 MB).")
    try:
        jpeg = pipeline.prepare_image(raw)
        runs = int(os.environ.get("CROPGUARD_RUNS", "1"))
        return await run_in_threadpool(pipeline.identify, jpeg, crop, KB, runs, None, _lang(request))
    except pipeline.ImageError as e:
        raise _err(request, 400, str(e))
    except pipeline.ServiceError as e:
        raise _err(request, 503, str(e))


class AskBody(BaseModel):
    question: str


@app.post("/api/ask")
async def ask_question(request: Request, body: AskBody):
    ip = request.client.host if request.client else "unknown"
    if not _rate_ok(ip):
        raise _err(request, 429, "Too many requests. Please wait a minute and try again.")
    try:
        return await run_in_threadpool(askmod.ask, body.question, LIB, _lang(request))
    except ValueError as e:
        raise _err(request, 400, str(e))
    except pipeline.ServiceError as e:
        raise _err(request, 503, str(e))


class TranslateBody(BaseModel):
    texts: list[str]


@app.post("/api/translate")
async def translate_texts(request: Request, body: TranslateBody):
    """AI translation of advice text into Kiswahili. Returns the English unchanged if any number is lost."""
    ip = request.client.host if request.client else "unknown"
    if not _rate_ok(ip):
        raise _err(request, 429, "Too many requests. Please wait a minute and try again.")
    if len(body.texts) > translate.MAX_ITEMS:
        raise _err(request, 400, "Too many items to translate.")
    texts, ok = await run_in_threadpool(translate.translate_texts, body.texts, _lang(request))
    return {"texts": texts, "translated": ok}


@app.get("/api/sources")
def sources():
    """The documents the Ask feature may use (shown on the About page)."""
    return {"count": len(LIB.docs),
            "documents": [{k: d[k] for k in ("title", "publisher", "year", "kind", "region", "url")}
                          for d in LIB.docs.values()]}


# Static front-end last, so /api/* routes win.
app.mount("/", StaticFiles(directory=Path(__file__).parent.parent / "static", html=True), name="static")
