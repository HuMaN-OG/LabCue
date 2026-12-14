import json
import os
import re
import shutil
import tempfile
import threading
import uuid
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

import engine
import exports
import media
import storage
from azure_services import Azure, ServiceError, availability, missing
from cloud_guard import Guard
from review import Review, check_revision, clean, update
from timeline import captions, optimized_schedule, overlap_seconds, schedule

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
JOBS = Path(os.getenv("LABCUE_DATA_DIR", str(ROOT / "data"))).resolve()
MAX_BYTES = 200 * 1024 * 1024
slots = threading.BoundedSemaphore(1)
app = FastAPI(title="LabCue", docs_url="/docs", redoc_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def local_requests(req, call_next):
    origin = req.headers.get("origin")
    if req.method in {"POST", "PUT", "PATCH", "DELETE"} and req.url.path not in {
        "/api/offline",
        "/api/hybrid",
        "/api/review",
        "/api/analyze",
    }:
        size = req.headers.get("content-length")
        if not size and req.headers.get("transfer-encoding"):
            return JSONResponse(
                {"detail": "A content length is required for edits."}, 411
            )
        if size and (
            not size.isdecimal() or len(size) > 9 or int(size) > 2 * 1024 * 1024
        ):
            return JSONResponse({"detail": "The edit is too large."}, 413)
    if (
        req.method in {"POST", "PUT", "PATCH", "DELETE"}
        and origin
        and origin.rstrip("/") != f"{req.url.scheme}://{req.headers.get('host')}"
    ):
        return JSONResponse({"detail": "Open LabCue directly to submit work."}, 403)
    if (
        req.method in {"POST", "PUT", "PATCH", "DELETE"}
        and req.headers.get("sec-fetch-site") == "cross-site"
    ):
        return JSONResponse({"detail": "Cross-site request blocked."}, 403)
    response = await call_next(req)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if req.url.path.startswith("/api") or req.url.path == "/":
        response.headers["Cache-Control"] = "no-store"
    if req.url.path != "/docs":
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; media-src 'self' blob:; form-action 'self'"
        )
    return response


@app.exception_handler(ServiceError)
async def provider_error(req, error):
    return JSONResponse({"detail": str(error)}, status_code=503)


@app.exception_handler(media.MediaError)
async def invalid_video(req, error):
    return JSONResponse({"detail": str(error)}, status_code=422)


def new_job():
    JOBS.mkdir(parents=True, exist_ok=True)
    folder = JOBS / uuid.uuid4().hex
    folder.mkdir()
    return folder


def find_job(job):
    if not re.fullmatch("[0-9a-f]{32}", job):
        raise HTTPException(404, "Workspace not found.")
    folder = JOBS / job
    if not (folder / "project.json").is_file():
        raise HTTPException(404, "Project not found.")
    return folder


def record(folder):
    return json.loads((folder / "project.json").read_text("utf8"))


def public(folder, data):
    return {k: v for k, v in data.items() if k != "busy"} | {
        "job": folder.name,
        "revision": data.get("revision", 0),
    }


def analyze(
    source, folder, title, live, mode=None, stt="local", tts="local", ocr="local"
):
    duration, has_audio = media.prepare(source, folder)
    source.unlink()
    wav = folder / "speech.wav"
    busy = media.audible_spans(wav, duration)
    events = (
        engine.detect(folder, duration, limit=min(60, max(8, int(duration / 3))))
        if mode
        else media.sample_events(folder, duration)
    )
    provenance = {}
    if mode:
        if stt == "azure":
            phrases = (
                Azure(providers=("speech",), guard=Guard(JOBS)).transcribe(
                    wav, duration, busy
                )
                if busy
                else []
            )
            provider = "azure-speech" if busy else "no-audible-audio"
        else:
            phrases, provider = engine.transcribe(wav, busy, duration)
        ocr_fn = engine.local_ocr
        if ocr == "azure":
            from vision import Vision

            ocr_fn = Vision(JOBS).read
        provenance = {
            "stt": provider,
            "tts": tts,
            "ocr": "azure-vision"
            if ocr == "azure"
            else "local-tesseract"
            if shutil.which("tesseract")
            else "unavailable",
            "description": "local evidence template",
        }
        cues = engine.annotate(
            events,
            phrases,
            folder,
            ocr=ocr_fn,
            transcript_available=not busy or bool(phrases),
        )
        errors = sum("ocr_error" in c for c in cues)
        if not cues:
            provenance["ocr"] = "no frames to read"
        elif errors:
            provenance["ocr"] = (
                "unavailable" if errors == len(cues) else "partial: local-tesseract"
            )
    elif live:
        azure = Azure()
        phrases = azure.transcribe(wav, duration, busy) if has_audio and busy else []
        cues = azure.describe(events, phrases, folder)
        provenance = {
            "stt": "azure-speech" if busy else "no-audible-audio",
            "tts": "azure",
            "description": "Foundry" if events else "no frames to describe",
        }
    else:
        phrases = []
        cues = [{**event, "text": ""} for event in events]
        provenance = {"stt": "manual mode", "tts": "local", "description": "reviewer"}
    data = {
        "title": title,
        "duration": duration,
        "mode": mode or ("azure" if live else "manual"),
        "phrases": phrases,
        "peaks": media.peaks(wav),
        "busy": busy,
        "cues": cues,
        "providers": provenance,
        "coverage": engine.coverage(cues),
    }
    storage.save(folder, data)
    wav.unlink(missing_ok=True)
    shutil.rmtree(folder / "thumbs", ignore_errors=True)
    return public(folder, data)


class Edit(BaseModel):
    id: int
    text: str = Field(min_length=1, max_length=240)


class Selection(BaseModel):
    revision: int | None = Field(default=None, ge=0)
    cues: list[Edit] = Field(max_length=60)


def render(folder, edits, revision=None):
    data = record(folder)
    check_revision(data, revision)
    known = {c["id"]: c for c in data["cues"]}
    chosen = {e.id: clean(e.text) for e in edits}
    if (
        len(chosen) != len(edits)
        or not set(chosen).issubset(known)
        or not all(chosen.values())
    ):
        raise HTTPException(
            422, "Select valid, unique cues and enter a description for each."
        )
    if revision is not None and chosen != {
        c["id"]: c["text"]
        for c in known.values()
        if c.get("review_status") == "approved"
    }:
        raise HTTPException(409, "Save your approval decisions before exporting.")
    output = folder / uuid.uuid4().hex
    output.mkdir()
    try:
        measured = []
        synth = (
            Azure().synthesize
            if data["mode"] == "azure"
            else Azure(providers=("speech",), guard=Guard(JOBS)).synthesize
            if data.get("providers", {}).get("tts") == "azure"
            else media.local_voice
        )
        for original in data["cues"]:
            idx = original["id"]
            if idx not in chosen:
                continue
            path = output / f"cue-{idx}.wav"
            synth(chosen[idx], path)
            measured.append(
                {
                    **original,
                    "review_status": "approved",
                    "text": chosen[idx],
                    "length": media.voice_length(path),
                }
            )
        algorithm = (
            optimized_schedule if data["mode"] in ("offline", "hybrid") else schedule
        )
        placed = algorithm(measured, data["phrases"] + data["busy"], data["duration"])
        if overlap_seconds(placed, data["phrases"] + data["busy"]):
            raise media.MediaError(
                "Narration overlaps a protected interval; export stopped."
            )
        data["scheduler"] = {
            "method": algorithm.__name__,
            "detected_speech_overlap_seconds": overlap_seconds(
                placed, data["phrases"] + data["busy"]
            ),
        }
        media.mix(folder / "source.mp4", output, placed, data["duration"])
        captions(output / "captions.vtt", data["phrases"], placed)
        for cue in data["cues"]:
            if cue["id"] in chosen:
                cue.update(text=chosen[cue["id"]], review_status="approved")
            elif cue.get("review_status") == "approved":
                cue["review_status"] = "pending"
        data.pop("latest_export", None)
        exports.write(output, data, placed)
        data["latest_export"] = {"version": output.name, "cues": placed}
        data["coverage"] = engine.coverage(data["cues"], placed)
        for part in output.glob("*.wav"):
            part.unlink()
        storage.save(folder, data)
        return {"version": output.name, "cues": placed, "revision": data["revision"]}
    except BaseException:
        shutil.rmtree(output, ignore_errors=True)
        raise


@app.get("/")
def index():
    return FileResponse(ROOT / "web/index.html")


@app.get("/api/status")
def status():
    return {
        **availability(),
        "missing": missing(),
        "offline": True,
        "live_verified": False,
        "max_seconds": media.max_duration(),
        "max_bytes": MAX_BYTES,
    }


@lru_cache(maxsize=1)
def example_peaks():
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "audio.wav"
        media.ff("-i", ROOT / "demo/source.mp4", "-vn", "-ac", "1", "-ar", "16000", wav)
        return media.peaks(wav)


def example_data():
    data = record(ROOT / "demo")
    data.update(
        coverage=engine.coverage(data["cues"]),
        peaks=example_peaks(),
        providers={
            "stt": "authored transcript",
            "description": "authored example",
            "tts": "local",
        },
    )
    return data


@app.get("/api/example")
def example_preview():
    return public(Path("example"), example_data())


@app.post("/api/sample")
def example():
    data = example_data()
    folder = new_job()
    try:
        for pattern in ("source.mp4", "before-*.jpg", "after-*.jpg"):
            for source in (ROOT / "demo").glob(pattern):
                shutil.copyfile(source, folder / source.name)
        storage.save(folder, data)
        return public(folder, data)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


class Preview(BaseModel):
    text: str = Field(min_length=1, max_length=240)


@app.post("/api/preview")
def preview(edit: Preview):
    line = clean(edit.text)
    if not line:
        raise HTTPException(422, "Enter a description first.")
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "A media processing job is busy. Try again shortly.")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preview.wav"
            media.local_voice(line, path)
            return Response(
                content=path.read_bytes(),
                media_type="audio/wav",
                headers={"X-Voice-Seconds": f"{media.voice_length(path):.3f}"},
            )
    finally:
        slots.release()


@app.post("/api/analyze")
async def cloud_upload(req: Request):
    return await upload(req, live=True)


@app.post("/api/review")
async def manual_upload(req: Request):
    return await upload(req, live=False)


@app.post("/api/offline")
async def offline_upload(req: Request):
    return await upload(req, False, "offline")


@app.post("/api/hybrid")
async def hybrid_upload(req: Request):
    stt = req.query_params.get("stt", "local")
    tts = req.query_params.get("tts", "local")
    ocr = req.query_params.get("ocr", "local")
    if (
        stt not in ("local", "azure")
        or tts not in ("local", "azure")
        or ocr not in ("local", "azure")
    ):
        raise HTTPException(422, "Invalid provider.")
    if "azure" in (stt, tts) and (not availability()["speech_available"]):
        raise ServiceError("Azure Speech F0 consent and settings required.")
    if ocr == "azure" and not availability()["vision_available"]:
        raise ServiceError("Azure Vision requires valid settings and F0 consent.")
    return await upload(req, False, "hybrid", stt, tts, ocr)


async def upload(req: Request, live, mode=None, stt="local", tts="local", ocr="local"):
    if live and not availability()["configured"]:
        raise ServiceError(
            "Configure the Azure settings in .env to analyze your own video. The example is available now."
        )
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "A media processing job is busy. Try again shortly.")
    folder = None
    try:
        folder = new_job()
        source = folder / "incoming.mov"
        size = 0
        with source.open("wb") as stream:
            async for block in req.stream():
                size += len(block)
                if size > MAX_BYTES:
                    raise HTTPException(413, "The maximum upload size is 200 MiB.")
                stream.write(block)
        if size == 0:
            raise HTTPException(422, "Choose a video first.")
        title = (
            req.query_params.get("title", "My tutorial").strip()[:120] or "My tutorial"
        )
        return await run_in_threadpool(
            analyze, source, folder, title, live, mode, stt, tts, ocr
        )
    except BaseException:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        slots.release()


@app.get("/api/{job}/media/{name}")
def evidence(job: str, name: str):
    folder = ROOT / "demo" if job == "example" else find_job(job)
    if name != "source.mp4" and not re.fullmatch(
        r"(before|after)-[1-9][0-9]?\.jpg", name
    ):
        raise HTTPException(404)
    path = folder / name
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@app.post("/api/{job}/render")
def export(job: str, selection: Selection):
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "A media processing job is busy. Try again shortly.")
    try:
        return render(find_job(job), selection.cues, selection.revision)
    finally:
        slots.release()


@app.get("/api/{job}/exports/{version}/{name}")
def artifact(job: str, version: str, name: str):
    folder = find_job(job)
    if not re.fullmatch("[0-9a-f]{32}", version) or name not in exports.FILES:
        raise HTTPException(404)
    path = folder / version / name
    if not (path.parent / "review.json").is_file() or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@app.get("/api/projects")
def projects():
    return storage.list_projects(JOBS)


@app.get("/api/projects/{job}")
def project(job: str):
    folder = find_job(job)
    return public(folder, record(folder))


@app.delete("/api/projects/{job}")
def delete_project(job: str):
    if not slots.acquire(blocking=False):
        raise HTTPException(409, "Processing busy.")
    try:
        folder = find_job(job)
        shutil.rmtree(folder)
        storage.delete(JOBS, job)
        Guard(JOBS).clear_cache()
        return {"deleted": job}
    finally:
        slots.release()


@app.put("/api/projects/{job}/review")
def save_review(job: str, review: Review):
    if not slots.acquire(blocking=False):
        raise HTTPException(409, "Processing busy.")
    try:
        folder = find_job(job)
        return public(folder, update(folder, record(folder), review))
    finally:
        slots.release()


app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")
