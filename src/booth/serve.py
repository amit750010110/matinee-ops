"""Answer requests about churn and posters. Every answer says which version gave it.

python -m src.booth.serve night 2027-06          score a month tonight, to be looked up tomorrow
python -m uvicorn src.booth.serve:app --port 8000    answer requests as they come
"""
import base64
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import asynccontextmanager
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from src.booth import router, watch
from src.booth.features import NUM, model_columns
from src.booth.registry import fingerprint, live, predict, record, same_features

MAX_BYTES = 10_000       # a poster is about 4,100 bytes as text
GENRES = ["thriller", "kids", "romance", "documentary"]
pool = ThreadPoolExecutor(max_workers=4)


class Viewer(BaseModel):
    """Every column must be sent. A blank is null, and "3" is not 3."""
    model_config = ConfigDict(strict=True, extra="forbid")
    fee: float | None = Field(ge=0)
    profiles: int | None = Field(ge=0)
    age: int | None = Field(ge=0, le=120)
    hours_watched: float | None = Field(ge=0, le=744)    # a month has 744 hours at most
    days_since_visit: int | None = Field(ge=0)
    support_tickets: int | None = Field(ge=0)
    payment_failures: int | None = Field(ge=0)
    plan: str | None
    city: str | None
    device: str | None


class Poster(BaseModel):
    pixels: str          # base64 of 32 x 32 x 3 bytes, pixel by pixel


def poster_planes(images):
    """(posters, 32, 32, 3) bytes to (posters, 3, 32, 32) from 0 to 1, as the tagger was trained."""
    return images.astype("float32").transpose(0, 3, 1, 2) / 255


def open_onnx(path):
    import onnxruntime           # only the tagger needs it
    return onnxruntime.InferenceSession(path, providers=["CPUExecutionProvider"])


class Loaded:
    """One model in memory. Loaded once, and again only when the live pointer moves."""

    def __init__(self, name, load, wanted=None):
        self.name, self.load, self.wanted = name, load, wanted or (lambda: live(name))
        self.version, self.model, self.problem = None, None, "nothing is live"

    def get(self):
        wanted = self.wanted()
        if wanted is not None and wanted != self.version:
            try:
                (path, mark), = record(self.name, wanted)["files"].items()
                if fingerprint(path) != mark:
                    raise ValueError(f"{path} has changed since it was registered")
                if self.name == "churn":
                    same_features(wanted)
                self.model, self.version, self.problem = self.load(path), wanted, None
            except Exception as error:               # keep what works, and say what did not
                self.problem = f"version {wanted}: {error}"
        elif wanted == self.version and self.model is not None:
            self.problem = None
        return self.model, self.version

    def state(self):
        self.get()
        return {"live": self.wanted(), "loaded": self.version, "problem": self.problem}


CHURN, TAGGER = Loaded("churn", joblib.load), Loaded("tagger", open_onnx)
CHALLENGER = Loaded("churn", joblib.load, lambda: router.state()["challenger"])


def pick(viewer):
    """The challenger for its share of viewers, if it loads. The live version for everyone else."""
    now = router.state()
    if viewer and now["challenger"] and router.bucket(viewer) < now["share"]:
        model, version = CHALLENGER.get()
        if version == now["challenger"]:
            return model, version
    return CHURN.get()


@asynccontextmanager
async def lifespan(app):
    CHURN.get(), TAGGER.get()        # load before the first request, not during it
    yield


app = FastAPI(lifespan=lifespan)


@app.middleware("http")
async def small_bodies(request: Request, call_next):
    size = request.headers.get("content-length")
    if request.method == "POST" and (not (size or "").isdigit() or int(size) > MAX_BYTES):
        watch.note(status=413)
        return JSONResponse({"detail": f"send at most {MAX_BYTES} bytes, with their length"}, 413)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def refused(request: Request, error: RequestValidationError):
    wrong = {str(e["loc"][-1]) for e in error.errors()}     # a caller's own key could be private: keep ours only
    watch.note(status=422, wrong=sorted({w if w in Viewer.model_fields else "unknown" for w in wrong}))
    return await request_validation_exception_handler(request, error)


@app.get("/health")
def health():
    return {"alive": True}


@app.get("/ready")
def ready():
    state = {"churn": CHURN.state(), "tagger": TAGGER.state()}
    churn = state["churn"]
    return JSONResponse(state, 200 if churn["loaded"] and not churn["problem"] else 503)


def night_table():
    """The newest table made by `night`: rows by viewer, and the month."""
    files = sorted(Path("reports/predictions").glob("*.csv"))
    return (pd.read_csv(files[-1]).set_index("viewer"), files[-1].stem) if files else (None, None)


def offer(chance, version):
    version = int(version)              # read back from the table it arrives as 1.0, and there is no 1.0.json
    threshold = record("churn", version)["settings"]["threshold"]
    return {"chance": round(float(chance), 3), "offer": bool(chance > threshold), "version": version}


def from_table(viewer):
    table, month = night_table()
    if table is None or viewer not in table.index:
        return None
    row = table.loc[viewer]
    return offer(row.chance, row.version) | {"source": "night table", "month": month}


@app.get("/churn/{viewer}")
def churn_lookup(viewer: str):
    if router.mode() != "model":
        raise HTTPException(503, f"the switch is on {router.mode()}: send the columns to POST /churn")
    if night_table()[0] is None:
        raise HTTPException(503, "no night table yet")
    found = from_table(viewer)
    if found is None:
        raise HTTPException(404, f"{viewer} is not in last night's table: send the columns to POST /churn")
    return found


def model_chance(model, viewer):
    time.sleep(float(os.environ.get("BOOTH_SLOW_MS", 0)) / 1000)     # for drills: pretend to be slow
    rows = pd.DataFrame([viewer.model_dump()]).astype({column: float for column in NUM})
    return model.predict_proba(model_columns(rows))[0, 1]


def answer_churn(viewer: Viewer, id: str):
    """The model if it answers in time, then last night's table, then the rule. Always says which."""
    how = router.mode()                  # the kill switch comes before any model
    away = viewer.days_since_visit is not None and viewer.days_since_visit >= router.AWAY
    if how != "model":
        return {"chance": None, "offer": how == "rule" and away, "version": None, "source": how,
                "why": f"the switch is on {how}"}
    model, version = pick(id)
    limit = float(os.environ.get("BOOTH_LIMIT_MS", 200))
    why = CHURN.problem
    if model is not None:
        job = pool.submit(model_chance, model, viewer)
        try:
            return offer(job.result(timeout=limit / 1000), version) | {"source": "model"}
        except TimeoutError:
            job.cancel()          # if it is still waiting in line, drop it; a started job runs on
            why = f"the model took more than {limit:.0f} ms"
        except Exception as error:
            why = f"the model failed: {type(error).__name__}"
    try:
        stored = from_table(id)
    except (OSError, ValueError, KeyError):      # a damaged table must not take the rule down with it
        stored = None
    if stored:
        return stored | {"why": why}
    return {"chance": None, "offer": away, "version": None, "source": "rule", "why": why}


@app.post("/churn")
def churn_now(viewer: Viewer, id: str = ""):
    """Answer, then write down what was said. Never the columns themselves."""
    start = time.perf_counter()
    said = answer_churn(viewer, id)
    watch.note(viewer=id, ms=round(1000 * (time.perf_counter() - start), 1), mb=watch.memory_mb(),
               blank=[name for name, value in viewer.model_dump().items() if value is None],
               **{key: said[key] for key in ("version", "source", "chance", "offer")})
    return said


@app.post("/poster")
def poster(body: Poster):
    model, version = TAGGER.get()
    if model is None:
        raise HTTPException(503, TAGGER.problem)
    try:
        pixels = base64.b64decode(body.pixels, validate=True)
    except ValueError:
        pixels = b""
    if len(pixels) != 32 * 32 * 3:
        watch.note(status=422, wrong=["pixels"])
        raise HTTPException(422, f"need 3072 bytes of pixels, got {len(pixels)}")
    image = np.frombuffer(pixels, dtype=np.uint8).reshape(1, 32, 32, 3)
    scores = model.run(None, {"posters": poster_planes(image)})[0][0]
    scores = np.exp(scores - scores.max())
    scores /= scores.sum()
    return {"genre": GENRES[int(scores.argmax())], "score": round(float(scores.max()), 2), "version": version}


@app.post("/usher")
def usher():
    raise HTTPException(503, f"usher is not live: {record('usher', 1)['blocked']}")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "night":
        sys.exit(__doc__)
    try:
        print(f"{sys.argv[2]}: table made, {predict(sys.argv[2])} offers")
    except (ValueError, FileNotFoundError) as error:
        sys.exit(f"refused: {error}")
