import hashlib
import json
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

import engine
import exports
import media
import storage
from azure_services import SUPPORTED_VOICES, Azure, ServiceError, missing
from cloud_guard import Guard, permitted
from timeline import captions, optimized_schedule, overlap_seconds, schedule

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
JOBS = Path(os.getenv("LABCUE_DATA_DIR", str(ROOT / "data"))).resolve()
MAX_BYTES = int(os.getenv("LABCUE_MAX_BYTES", str(200 * 1024 * 1024)))
slots = threading.BoundedSemaphore(1)
JOB_LOCK = threading.RLock()
JOB_STATES = {}

app = FastAPI(title="LabCue", docs_url="/docs", redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.middleware("http")
async def local_requests(req, call_next):
    origin = req.headers.get("origin")
    if req.method in {"POST", "PUT", "PATCH", "DELETE"} and origin and urlparse(origin).netloc != req.headers.get("host"):
        return JSONResponse({"detail": "Open LabCue directly to submit work."}, 403)
    if req.method in {"POST", "PUT", "PATCH", "DELETE"} and req.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail": "Cross-site request blocked."}, 403)
    response = await call_next(req)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if req.url.path.startswith("/api") or req.url.path == "/":
        response.headers["Cache-Control"] = "no-store"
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
    os.utime(folder, None)
    return folder


def record(folder):
    return json.loads((folder / "project.json").read_text("utf8"))


def public(folder, data):
    return {k: v for k, v in data.items() if k != "busy"} | {
        "job": folder.name,
        "busy": data.get("busy", []),
    }


def _set_job_state(job_id, **updates):
    with JOB_LOCK:
        state = JOB_STATES.setdefault(
            job_id,
            {
                "job_id": job_id,
                "status": "queued",
                "stage": "queued",
                "step": 0,
                "total_steps": 7,
                "message": "Queued for processing",
                "cancel_requested": False,
                "project_id": None,
                "result": None,
                "error": None,
                "updated_at": time.time(),
            },
        )
        state.update(updates, updated_at=time.time())
        snap = dict(state)
    job_dir = JOBS / "_jobs"
    job_dir.mkdir(parents=True, exist_ok=True)
    tmp = job_dir / f"{job_id}.{uuid.uuid4().hex}.tmp"
    tmp.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf8")
    os.replace(tmp, job_dir / f"{job_id}.json")
    return snap


def _get_job_state(job_id):
    if not re.fullmatch("[0-9a-f]{32}", job_id):
        raise HTTPException(404, "Job not found.")
    with JOB_LOCK:
        if job_id in JOB_STATES:
            return dict(JOB_STATES[job_id])
    path = JOBS / "_jobs" / f"{job_id}.json"
    if not path.is_file():
        raise HTTPException(404, "Job not found.")
    return json.loads(path.read_text("utf8"))


def _is_cancelled(job_id):
    if not job_id:
        return False
    with JOB_LOCK:
        return bool(JOB_STATES.get(job_id, {}).get("cancel_requested"))


def analyze(source, folder, title, live, mode=None, stt="local", tts="local", ocr="local", job_id=None):
    def progress(stage, step, message):
        if _is_cancelled(job_id):
            raise media.MediaError("Processing cancelled by user.")
        if job_id:
            _set_job_state(job_id, status="running", stage=stage, step=step, total_steps=7, message=message)

    progress("validating", 1, "Validating video container and streams")
    duration, has_audio = media.prepare(source, folder)
    if source.exists():
        source.unlink()
    progress("extracting_media", 2, "Generating waveform, poster, and timeline thumbnails")
    wav = folder / "speech.wav"
    busy = media.audible_spans(wav, duration)
    media.waveform_peaks(wav, folder / "waveform.json")
    media.generate_poster(folder / "source.mp4", folder / "poster.jpg", duration)
    media.generate_strip(folder / "source.mp4", folder, duration)

    progress("visual_analysis", 3, "Detecting persistent screen changes")
    events = (
        engine.detect(
            folder,
            duration,
            limit=min(60, max(8, int(duration / 3))),
            should_cancel=lambda: _is_cancelled(job_id),
        )
        if mode
        else media.sample_events(folder, duration)
    )
    provenance = {}
    fallback_notice = None
    if mode:
        progress("speech_analysis", 4, "Transcribing instructor speech")
        if stt == "azure":
            try:
                phrases = Azure(providers=("speech",), guard=Guard(JOBS)).transcribe(wav, duration, busy) if busy else []
                provider = "azure-speech" if busy else "no-audible-audio"
            except ServiceError as exc:
                phrases, provider = engine.transcribe(wav, busy, duration)
                provider = f"local-fallback ({provider})"
                fallback_notice = f"Azure Speech STT fallback: {exc}"
        else:
            phrases, provider = engine.transcribe(wav, busy, duration)

        progress("text_recognition", 5, "Running OCR and lexical alignment")
        ocr_fn = engine.local_ocr
        ocr_label = "local-tesseract" if shutil.which("tesseract") else "unavailable"
        if ocr == "azure":
            from vision import Vision

            vision_client = Vision(JOBS)
            ocr_fn = vision_client.read
            ocr_label = "azure-vision"

        progress("narration_generation", 6, "Generating evidence-grounded cue proposals")
        provenance = {
            "stt": provider,
            "tts": tts,
            "ocr": ocr_label,
            "description": "local evidence template",
        }
        if fallback_notice:
            provenance["fallback_notice"] = fallback_notice
        cues = engine.annotate(
            events,
            phrases,
            folder,
            ocr=ocr_fn,
            transcript_available=not busy or bool(phrases),
            should_cancel=lambda: _is_cancelled(job_id),
        )
    elif live:
        progress("speech_analysis", 4, "Transcribing speech with Azure Speech")
        azure = Azure()
        phrases = azure.transcribe(wav, duration, busy) if has_audio and busy else []
        progress("narration_generation", 6, "Generating descriptions with Microsoft Foundry")
        cues = azure.describe(events, phrases, folder)
        provenance = {"stt": "azure-speech", "tts": "azure-speech", "ocr": "foundry-multimodal", "description": "azure-foundry"}
    else:
        phrases = []
        cues = [{**event, "text": "", "review_status": "pending"} for event in events]
        provenance = {"stt": "manual", "tts": "local", "ocr": "none", "description": "manual"}

    progress("review_ready", 7, "Saving project workspace")
    data = {
        "title": title,
        "duration": duration,
        "mode": mode or ("azure" if live else "manual"),
        "phrases": phrases,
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
    cues: list[Edit] = Field(max_length=60)
    voice: str = Field(default="en-US-JennyNeural", max_length=64)
    rate: float = Field(default=1.0, ge=0.75, le=1.5)


def render(folder, edits, voice="en-US-JennyNeural", rate=1.0, job_id=None):
    data = record(folder)
    known = {c["id"]: c for c in data["cues"]}
    chosen = {e.id: " ".join(e.text.split()) for e in edits}
    if len(chosen) != len(edits) or not set(chosen).issubset(known) or not all(chosen.values()):
        raise HTTPException(422, "Select valid, unique cues and enter a description for each.")
    output = folder / uuid.uuid4().hex
    output.mkdir()
    try:
        if job_id:
            _set_job_state(job_id, status="running", stage="synthesizing", step=1, total_steps=4, message="Synthesizing approved narration clips")
        measured = []
        tts_provider = data.get("providers", {}).get("tts", "local")
        use_azure = data["mode"] == "azure" or tts_provider == "azure"
        synth_client = (
            Azure()
            if data["mode"] == "azure"
            else Azure(providers=("speech",), guard=Guard(JOBS))
            if tts_provider == "azure"
            else None
        )
        for original in data["cues"]:
            if _is_cancelled(job_id):
                raise media.MediaError("Render cancelled by user.")
            idx = original["id"]
            if idx not in chosen:
                continue
            path = output / f"cue-{idx}.wav"
            if use_azure and synth_client:
                try:
                    synth_client.synthesize(chosen[idx], path, voice=voice, rate=rate)
                except TypeError:
                    # Compatibility if a mock Azure in tests uses older 2-arg signature
                    synth_client.synthesize(chosen[idx], path)
            else:
                media.local_voice(chosen[idx], path, rate=rate)
            measured.append({**original, "text": chosen[idx], "length": media.voice_length(path)})

        if job_id:
            _set_job_state(job_id, status="running", stage="scheduling", step=2, total_steps=4, message="Scheduling narration inside protected pauses")
        algorithm = optimized_schedule if data["mode"] in ("offline", "hybrid") else schedule
        placed = algorithm(measured, data["phrases"] + data["busy"], data["duration"])
        if overlap_seconds(placed, data["phrases"] + data["busy"]):
            raise media.MediaError("Narration overlaps a protected interval; export stopped.")
        data["scheduler"] = {
            "method": algorithm.__name__,
            "detected_speech_overlap_seconds": overlap_seconds(placed, data["phrases"] + data["busy"]),
        }

        if job_id:
            _set_job_state(job_id, status="running", stage="mixing", step=3, total_steps=4, message="Mixing accessible MP4 and description audio track")
        media.mix(folder / "source.mp4", output, placed, data["duration"])
        captions(output / "captions.vtt", data["phrases"], placed)
        for cue in data["cues"]:
            if cue["id"] in chosen:
                cue.update(text=chosen[cue["id"]], review_status="approved")
            elif cue.get("review_status") == "approved":
                cue["review_status"] = "pending"

        if job_id:
            _set_job_state(job_id, status="running", stage="exporting", step=4, total_steps=4, message="Writing captions, transcript, CSV, JSON, and report")
        exports.write(output, data, placed)
        data["latest_export"] = {"version": output.name, "cues": placed, "voice": voice, "rate": rate}
        data["coverage"] = engine.coverage(data["cues"], placed)
        storage.save(folder, data)
        for part in output.glob("cue-*.wav"):
            part.unlink()
        return {"version": output.name, "cues": placed}
    except BaseException:
        shutil.rmtree(output, ignore_errors=True)
        raise


@app.get("/")
def index():
    return FileResponse(ROOT / "web/index.html")


@app.get("/favicon.svg")
def favicon():
    icon = ROOT / "web/favicon.svg"
    if not icon.is_file():
        raise HTTPException(404)
    return FileResponse(icon, media_type="image/svg+xml")


@app.get("/api/demo/media/{name}")
def demo_media(name: str):
    if name not in {
        "before-1.jpg",
        "before-2.jpg",
        "before-3.jpg",
        "after-1.jpg",
        "after-2.jpg",
        "after-3.jpg",
        "source.mp4",
        "described-example.mp4",
    }:
        raise HTTPException(404)
    path = ROOT / "demo" / name
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@app.get("/api/health")
def health():
    JOBS.mkdir(parents=True, exist_ok=True)
    writable = os.access(JOBS, os.W_OK)
    return {
        "ok": writable and bool(shutil.which("ffmpeg")) and bool(shutil.which("ffprobe")),
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "ffprobe": bool(shutil.which("ffprobe")),
        "tesseract": bool(shutil.which("tesseract")),
        "espeak_ng": bool(shutil.which("espeak-ng")),
        "whisper_model_configured": bool(os.getenv("LABCUE_WHISPER_MODEL", "").strip()),
        "data_dir_writable": writable,
        "max_bytes": MAX_BYTES,
        "max_seconds": float(os.getenv("LABCUE_MAX_SECONDS", "300")),
    }


@app.get("/api/status")
def status():
    return {
        "configured": not missing() and permitted("foundry") and permitted("stt"),
        "missing": missing(),
        "speech_available": not any(not os.getenv(k) for k in ("AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION"))
        and permitted("stt"),
        "vision_available": bool(os.getenv("AZURE_VISION_KEY") and os.getenv("AZURE_VISION_ENDPOINT") and permitted("ocr")),
        "foundry_available": not any(
            not os.getenv(k) for k in ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_DEPLOYMENT", "AZURE_OPENAI_API_KEY")
        )
        and permitted("foundry"),
        "offline": True,
        "live_verified": False,
        "voices": SUPPORTED_VOICES,
    }


@app.get("/api/azure/overview")
def azure_overview():
    summary = Guard(JOBS).summary()
    checks = summary.get("checks", {})
    consent = os.getenv("LABCUE_CLOUD_CONSENT") == "yes"
    speech_keys = bool(os.getenv("AZURE_SPEECH_KEY", "").strip() and os.getenv("AZURE_SPEECH_REGION", "").strip())
    speech_f0 = os.getenv("LABCUE_SPEECH_F0_CONFIRMED") == "yes"
    vision_keys = bool(os.getenv("AZURE_VISION_KEY", "").strip() and os.getenv("AZURE_VISION_ENDPOINT", "").strip())
    vision_f0 = os.getenv("LABCUE_VISION_F0_CONFIRMED") == "yes"
    foundry_keys = bool(
        os.getenv("AZURE_OPENAI_ENDPOINT", "").strip()
        and os.getenv("AZURE_OPENAI_DEPLOYMENT", "").strip()
        and os.getenv("AZURE_OPENAI_API_KEY", "").strip()
    )
    foundry_ok = os.getenv("LABCUE_FOUNDRY_APPROVED") == "yes"

    def service_state(name, keys_ok, opt_in_ok, check_key):
        if not keys_ok:
            return {"status": "not_configured", "message": "Credentials not set in server environment.", "checked_at": None}
        if not consent or not opt_in_ok:
            return {"status": "disabled", "message": "Credentials present, but consent / tier confirmation is disabled.", "checked_at": None}
        chk = checks.get(check_key)
        if chk:
            return chk
        return {"status": "configured_untested", "message": "Configured and consented; live verification has not been run.", "checked_at": None}

    return {
        "consent": consent,
        "speech_f0_confirmed": speech_f0,
        "vision_f0_confirmed": vision_f0,
        "foundry_approved": foundry_ok,
        "region": os.getenv("AZURE_SPEECH_REGION", "").strip() or None,
        "foundry_deployment": os.getenv("AZURE_OPENAI_DEPLOYMENT", "").strip() or None,
        "usage": summary["usage"],
        "limits": summary["limits"],
        "cache_entries": summary["cache_entries"],
        "month": summary["month"],
        "voices": SUPPORTED_VOICES,
        "services": {
            "speech_stt": service_state("speech_stt", speech_keys, speech_f0, "speech"),
            "speech_tts": service_state("speech_tts", speech_keys, speech_f0, "speech"),
            "vision": service_state("vision", vision_keys, vision_f0, "vision"),
            "foundry": service_state("foundry", foundry_keys, foundry_ok, "foundry"),
        },
    }


class AzureTestRequest(BaseModel):
    service: str = Field(pattern="^(speech|vision|foundry)$")


@app.post("/api/azure/test")
def azure_test(req: AzureTestRequest):
    guard = Guard(JOBS)
    svc = req.service
    try:
        if svc == "speech":
            info = Azure(providers=("speech",), guard=guard).verify_speech()
            msg = f"Verified Speech region {info['region']} ({info['voice_count']} voices listed)."
            guard.record_check("speech", "connected", msg, info)
            return {"service": svc, "status": "connected", "message": msg, "details": info}
        if svc == "vision":
            from vision import Vision

            if not permitted("ocr"):
                raise ServiceError("Cloud disabled: confirm consent and Vision F0 tier first.")
            v = Vision(JOBS)
            lines = v.read(ROOT / "demo/after-2.jpg")
            info = {"ocr_lines": len(lines)}
            msg = f"Verified Azure Vision Read on sample frame ({len(lines)} lines)."
            guard.record_check("vision", "connected", msg, info)
            return {"service": svc, "status": "connected", "message": msg, "details": info}
        info = Azure(providers=("foundry",), guard=guard).verify_foundry()
        msg = f"Verified Foundry deployment {info['deployment']}."
        guard.record_check("foundry", "connected", msg, info)
        return {"service": svc, "status": "connected", "message": msg, "details": info}
    except ServiceError as exc:
        text = str(exc)
        low = text.lower()
        status_code = (
            "auth_failed"
            if "authentication" in low or "401" in low or "403" in low
            else "quota_exceeded"
            if "quota" in low or "limit" in low or "429" in low
            else "disabled"
            if "disabled" in low
            else "not_configured"
            if "missing" in low or "set a valid" in low
            else "unavailable"
        )
        guard.record_check(svc, status_code, text)
        return JSONResponse({"service": svc, "status": status_code, "message": text}, status_code=200)


@app.post("/api/sample")
def example():
    folder = new_job()
    shutil.copytree(ROOT / "demo", folder, dirs_exist_ok=True)
    data = record(folder)
    if not (folder / "waveform.json").is_file() and (folder / "source.mp4").is_file():
        try:
            media.waveform_peaks(folder / "source.mp4", folder / "waveform.json")
            media.generate_poster(folder / "source.mp4", folder / "poster.jpg", data["duration"])
            media.generate_strip(folder / "source.mp4", folder, data["duration"])
        except media.MediaError:
            pass
    storage.save(folder, data)
    return public(folder, data)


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
    if stt not in ("local", "azure") or tts not in ("local", "azure") or ocr not in ("local", "azure"):
        raise HTTPException(422, "Invalid provider.")
    if "azure" in (stt, tts) and (
        not permitted("stt") or not os.getenv("AZURE_SPEECH_KEY") or not os.getenv("AZURE_SPEECH_REGION")
    ):
        raise ServiceError("Azure Speech F0 consent and settings required.")
    if ocr == "azure" and not permitted("ocr"):
        raise ServiceError("Azure Vision F0 consent required.")
    return await upload(req, False, "hybrid", stt, tts, ocr)


async def _stream_upload(req: Request, folder: Path):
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
    return source


async def upload(req: Request, live, mode=None, stt="local", tts="local", ocr="local"):
    if live and (missing() or not permitted("foundry") or not permitted("stt")):
        raise ServiceError("Configure the Azure settings in .env to analyze your own video. The example is available now.")
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "A media processing job is busy. Try again shortly.")
    folder = None
    try:
        folder = new_job()
        source = await _stream_upload(req, folder)
        title = req.query_params.get("title", "My tutorial").strip()[:120] or "My tutorial"
        return await run_in_threadpool(analyze, source, folder, title, live, mode, stt, tts, ocr)
    except BaseException:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        slots.release()


@app.post("/api/jobs/analyze")
async def start_async_analyze(req: Request):
    mode = req.query_params.get("mode", "offline")
    stt = req.query_params.get("stt", "local")
    tts = req.query_params.get("tts", "local")
    ocr = req.query_params.get("ocr", "local")
    if mode not in ("offline", "hybrid", "azure", "manual"):
        raise HTTPException(422, "Invalid processing mode.")
    if stt not in ("local", "azure") or tts not in ("local", "azure") or ocr not in ("local", "azure"):
        raise HTTPException(422, "Invalid provider.")
    live = mode == "azure"
    if live and (missing() or not permitted("foundry") or not permitted("stt")):
        raise ServiceError("Configure the Azure settings in .env to analyze your own video.")
    if mode == "hybrid" and "azure" in (stt, tts) and (
        not permitted("stt") or not os.getenv("AZURE_SPEECH_KEY") or not os.getenv("AZURE_SPEECH_REGION")
    ):
        raise ServiceError("Azure Speech F0 consent and settings required.")
    if mode == "hybrid" and ocr == "azure" and not permitted("ocr"):
        raise ServiceError("Azure Vision F0 consent required.")
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "A media processing job is busy. Try again shortly.")
    folder = None
    try:
        folder = new_job()
        source = await _stream_upload(req, folder)
    except BaseException:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
        slots.release()
        raise

    title = req.query_params.get("title", "My tutorial").strip()[:120] or "My tutorial"
    job_id = uuid.uuid4().hex
    _set_job_state(job_id, status="queued", stage="queued", step=0, total_steps=7, message="Upload complete; starting analysis", project_id=folder.name)

    def worker():
        try:
            eff_mode = None if mode == "manual" else ("offline" if mode == "offline" else "hybrid" if mode == "hybrid" else None)
            result = analyze(source, folder, title, live, eff_mode, stt, tts, ocr, job_id=job_id)
            _set_job_state(job_id, status="completed", stage="ready", step=7, total_steps=7, message="Analysis complete", project_id=folder.name, result=result)
        except BaseException as exc:
            cancelled = _is_cancelled(job_id)
            shutil.rmtree(folder, ignore_errors=True)
            _set_job_state(
                job_id,
                status="cancelled" if cancelled else "failed",
                stage="cancelled" if cancelled else "failed",
                message="Processing cancelled." if cancelled else str(exc),
                error=str(exc),
            )
        finally:
            slots.release()

    threading.Thread(target=worker, daemon=True).start()
    return {"job_id": job_id, "project_id": folder.name, "status": "queued"}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    return _get_job_state(job_id)


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    _get_job_state(job_id)
    return _set_job_state(job_id, cancel_requested=True, message="Cancellation requested")


@app.get("/api/{job}/media/{name}")
def evidence(job: str, name: str):
    folder = find_job(job)
    allowed = (
        name in ("source.mp4", "poster.jpg")
        or bool(re.fullmatch(r"(before|after)-[1-9][0-9]*\.jpg", name))
        or bool(re.fullmatch(r"strip-[0-9]{2}\.jpg", name))
    )
    if not allowed:
        raise HTTPException(404)
    path = folder / name
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@app.get("/api/projects/{job}/waveform")
def project_waveform(job: str):
    folder = find_job(job)
    data = record(folder)
    wf = folder / "waveform.json"
    if not wf.is_file():
        if not (folder / "source.mp4").is_file():
            raise HTTPException(404, "Source video missing.")
        media.waveform_peaks(folder / "source.mp4", wf)
    media.generate_strip(folder / "source.mp4", folder, data["duration"])
    strips = [f"/api/{job}/media/{p.name}" for p in sorted(folder.glob("strip-*.jpg"))]
    payload = json.loads(wf.read_text("utf8"))
    payload["strips"] = strips
    return payload


@app.post("/api/{job}/render")
def export(job: str, selection: Selection):
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "A media processing job is busy. Try again shortly.")
    try:
        return render(find_job(job), selection.cues, voice=selection.voice, rate=selection.rate)
    finally:
        slots.release()


@app.post("/api/{job}/render-async")
def export_async(job: str, selection: Selection):
    folder = find_job(job)
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "A media processing job is busy. Try again shortly.")
    job_id = uuid.uuid4().hex
    _set_job_state(job_id, status="queued", stage="queued", step=0, total_steps=4, message="Queued for rendering", project_id=folder.name)

    def worker():
        try:
            res = render(folder, selection.cues, voice=selection.voice, rate=selection.rate, job_id=job_id)
            _set_job_state(job_id, status="completed", stage="ready", step=4, total_steps=4, message="Export ready", project_id=folder.name, result=res)
        except BaseException as exc:
            cancelled = _is_cancelled(job_id)
            _set_job_state(
                job_id,
                status="cancelled" if cancelled else "failed",
                stage="cancelled" if cancelled else "failed",
                message="Render cancelled." if cancelled else str(exc),
                error=str(exc),
            )
        finally:
            slots.release()

    threading.Thread(target=worker, daemon=True).start()
    return {"job_id": job_id, "project_id": folder.name, "status": "queued"}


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


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


@app.patch("/api/projects/{job}")
def rename_project(job: str, body: RenameRequest):
    find_job(job)
    clean = body.title.strip()
    if not clean:
        raise HTTPException(422, "Title cannot be empty.")
    data = storage.rename(JOBS, job, clean)
    return public(JOBS / job, data)


@app.post("/api/projects/{job}/duplicate")
def duplicate_project(job: str):
    src = find_job(job)
    dst = new_job()
    shutil.copytree(src, dst, dirs_exist_ok=True)
    data = record(dst)
    data["title"] = (data.get("title", "Project") + " (Copy)")[:120]
    storage.save(dst, data)
    return public(dst, data)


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


class ReviewCue(BaseModel):
    id: int
    text: str = Field(max_length=240)
    review_status: str = Field(pattern="^(pending|approved|rejected)$")
    at: float | None = Field(default=None, ge=0.0)


class Review(BaseModel):
    cues: list[ReviewCue] = Field(max_length=60)


@app.put("/api/projects/{job}/review")
def save_review(job: str, review: Review):
    if not slots.acquire(blocking=False):
        raise HTTPException(409, "Processing busy.")
    try:
        return _save_review(job, review)
    finally:
        slots.release()


def _save_review(job, review):
    folder = find_job(job)
    data = record(folder)
    known = {c["id"]: c for c in data["cues"]}
    ids = [c.id for c in review.cues]
    if (
        len(set(ids)) != len(ids)
        or not set(ids) <= known.keys()
        or any(c.review_status == "approved" and not c.text.strip() for c in review.cues)
    ):
        raise HTTPException(422, "Invalid review.")
    for c in review.cues:
        target = known[c.id]
        if target.get("text") != c.text:
            target["human_edited"] = True
        updates = {"text": c.text, "review_status": c.review_status}
        if c.at is not None and c.at <= data["duration"]:
            updates["at"] = round(float(c.at), 3)
        target.update(updates)
    data.pop("latest_export", None)
    data["coverage"] = engine.coverage(data["cues"])
    storage.save(folder, data)
    return public(folder, data)


class CreateCueRequest(BaseModel):
    at: float = Field(ge=0.0)
    text: str = Field(default="", max_length=240)


@app.post("/api/projects/{job}/cues")
def create_cue(job: str, body: CreateCueRequest):
    folder = find_job(job)
    data = record(folder)
    if len(data["cues"]) >= 60:
        raise HTTPException(422, "Maximum of 60 cues per project reached.")
    at = min(float(body.at), max(0.0, float(data["duration"]) - 0.1))
    next_id = max((c["id"] for c in data["cues"]), default=0) + 1
    frames = media.capture_cue_frames(folder / "source.mp4", folder, next_id, at, data["duration"])
    cue = {
        "id": next_id,
        "at": round(at, 3),
        "before": frames["before"],
        "after": frames["after"],
        "importance": 2,
        "user_created": True,
        "human_edited": bool(body.text.strip()),
    }
    engine.annotate_single(cue, data.get("phrases", []), folder, transcript_available=bool(data.get("phrases")))
    if body.text.strip():
        cue["text"] = " ".join(body.text.split())
        cue["provider"] = "human-author"
        cue["evidence_summary"] = ["User-created cue at " + f"{cue['at']:.1f}s"]
    data["cues"].append(cue)
    data["cues"].sort(key=lambda c: (c["at"], c["id"]))
    data.pop("latest_export", None)
    data["coverage"] = engine.coverage(data["cues"])
    storage.save(folder, data)
    return public(folder, data)


@app.delete("/api/projects/{job}/cues/{cue_id}")
def delete_cue(job: str, cue_id: int):
    folder = find_job(job)
    data = record(folder)
    before_len = len(data["cues"])
    data["cues"] = [c for c in data["cues"] if c["id"] != cue_id]
    if len(data["cues"]) == before_len:
        raise HTTPException(404, "Cue not found.")
    data.pop("latest_export", None)
    data["coverage"] = engine.coverage(data["cues"])
    storage.save(folder, data)
    return public(folder, data)


class RegenerateRequest(BaseModel):
    provider: str = Field(default="local", pattern="^(local|foundry)$")
    force_overwrite: bool = False


@app.post("/api/projects/{job}/cues/{cue_id}/regenerate")
def regenerate_cue(job: str, cue_id: int, body: RegenerateRequest):
    folder = find_job(job)
    data = record(folder)
    cue = next((c for c in data["cues"] if c["id"] == cue_id), None)
    if not cue:
        raise HTTPException(404, "Cue not found.")
    copy_cue = dict(cue)
    if body.provider == "foundry":
        if not permitted("foundry"):
            raise ServiceError("Foundry is disabled or unapproved.")
        out = Azure(providers=("foundry",), guard=Guard(JOBS)).describe([copy_cue], data.get("phrases", []), folder)
        proposed_text = out[0]["text"] if out else copy_cue.get("text", "")
        provider = "azure-foundry"
    else:
        engine.annotate_single(copy_cue, data.get("phrases", []), folder, transcript_available=bool(data.get("phrases")))
        proposed_text = copy_cue["text"]
        provider = "local evidence template"

    was_human_edited = bool(cue.get("human_edited")) or cue.get("review_status") == "approved"
    if was_human_edited and not body.force_overwrite:
        return {
            "applied": False,
            "human_protected": True,
            "proposed_text": proposed_text,
            "provider": provider,
            "project": public(folder, data),
        }
    cue.update(
        {
            "text": proposed_text,
            "provider": provider,
            "human_edited": False,
            "review_status": "pending",
        }
    )
    data.pop("latest_export", None)
    data["coverage"] = engine.coverage(data["cues"])
    storage.save(folder, data)
    return {
        "applied": True,
        "human_protected": False,
        "proposed_text": proposed_text,
        "provider": provider,
        "project": public(folder, data),
    }


class ReanalyzeRequest(BaseModel):
    mode: str = Field(default="offline", pattern="^(offline|hybrid)$")
    stt: str = Field(default="local", pattern="^(local|azure)$")
    tts: str = Field(default="local", pattern="^(local|azure)$")
    ocr: str = Field(default="local", pattern="^(local|azure)$")


@app.post("/api/projects/{job}/reanalyze")
def reanalyze_project(job: str, body: ReanalyzeRequest):
    if "azure" in (body.stt, body.tts) and (
        not permitted("stt") or not os.getenv("AZURE_SPEECH_KEY") or not os.getenv("AZURE_SPEECH_REGION")
    ):
        raise ServiceError("Azure Speech F0 consent and settings required.")
    if body.ocr == "azure" and not permitted("ocr"):
        raise ServiceError("Azure Vision F0 consent required.")
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "A media processing job is busy. Try again shortly.")
    try:
        folder = find_job(job)
        data = record(folder)
        src = folder / "source.mp4"
        if not src.is_file():
            raise HTTPException(404, "Source video missing.")
        duration = float(data["duration"])
        wav = folder / "speech.wav"
        media.ff("-i", src, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav)
        busy = media.audible_spans(wav, duration)
        media.waveform_peaks(wav, folder / "waveform.json")
        events = engine.detect(folder, duration, limit=min(60, max(8, int(duration / 3))))
        if body.stt == "azure":
            phrases = Azure(providers=("speech",), guard=Guard(JOBS)).transcribe(wav, duration, busy) if busy else []
            stt_provider = "azure-speech" if busy else "no-audible-audio"
        else:
            phrases, stt_provider = engine.transcribe(wav, busy, duration)
        ocr_fn = engine.local_ocr
        ocr_label = "local-tesseract" if shutil.which("tesseract") else "unavailable"
        if body.ocr == "azure":
            from vision import Vision

            ocr_fn = Vision(JOBS).read
            ocr_label = "azure-vision"
        new_cues = engine.annotate(events, phrases, folder, ocr=ocr_fn, transcript_available=not busy or bool(phrases))
        preserved = [c for c in data.get("cues", []) if c.get("human_edited") or c.get("review_status") == "approved"]
        merged = list(preserved)
        next_id = max((c["id"] for c in merged), default=0) + 1
        for nc in new_cues:
            if any(abs(nc["at"] - pc["at"]) < 1.0 for pc in preserved):
                continue
            nc["id"] = next_id
            next_id += 1
            merged.append(nc)
        merged.sort(key=lambda c: (c["at"], c["id"]))
        data.update(
            {
                "mode": body.mode,
                "phrases": phrases,
                "busy": busy,
                "cues": merged,
                "providers": {
                    "stt": stt_provider,
                    "tts": body.tts,
                    "ocr": ocr_label,
                    "description": "local evidence template",
                },
                "coverage": engine.coverage(merged),
            }
        )
        data.pop("latest_export", None)
        storage.save(folder, data)
        wav.unlink(missing_ok=True)
        return public(folder, data)
    finally:
        slots.release()


class PreviewRequest(BaseModel):
    text: str = Field(min_length=1, max_length=240)
    tts: str = Field(default="local", pattern="^(local|azure)$")
    voice: str = Field(default="en-US-JennyNeural", max_length=64)
    rate: float = Field(default=1.0, ge=0.75, le=1.5)


@app.post("/api/{job}/cues/{cue_id}/preview")
def preview_cue(job: str, cue_id: int, body: PreviewRequest):
    folder = find_job(job)
    data = record(folder)
    if not any(c["id"] == cue_id for c in data["cues"]):
        raise HTTPException(404, "Cue not found.")
    clean = " ".join(body.text.split())
    if not clean:
        raise HTTPException(422, "Enter description text before previewing.")
    previews = folder / "previews"
    previews.mkdir(exist_ok=True)
    digest = hashlib.sha256(f"{body.tts}|{body.voice}|{body.rate:.2f}|{clean}".encode()).hexdigest()[:16]
    wav_name = f"cue-{cue_id}-{digest}.wav"
    wav_path = previews / wav_name
    provider_used = "local"
    if not wav_path.is_file():
        if body.tts == "azure":
            if not permitted("stt") or not os.getenv("AZURE_SPEECH_KEY") or not os.getenv("AZURE_SPEECH_REGION"):
                raise ServiceError("Azure Speech F0 consent and settings required.")
            Azure(providers=("speech",), guard=Guard(JOBS)).synthesize(clean, wav_path, voice=body.voice, rate=body.rate)
            provider_used = f"azure-speech ({body.voice})"
        else:
            media.local_voice(clean, wav_path, rate=body.rate)
            provider_used = "local-tts"
    elif body.tts == "azure":
        provider_used = f"azure-speech ({body.voice}, cached)"
    else:
        provider_used = "local-tts (cached)"
    duration = round(media.voice_length(wav_path), 3)
    return {"url": f"/api/{job}/previews/{wav_name}", "duration": duration, "provider": provider_used}


@app.get("/api/{job}/previews/{name}")
def get_preview(job: str, name: str):
    folder = find_job(job)
    if not re.fullmatch(r"cue-[0-9]+-[0-9a-f]{16}\.wav", name):
        raise HTTPException(404)
    path = folder / "previews" / name
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="audio/wav")


@app.get("/api/evaluation")
def evaluation():
    candidates = [JOBS / "benchmark_results.json", ROOT / "benchmark/results.json"]
    bench = None
    for p in candidates:
        if p.is_file():
            try:
                bench = json.loads(p.read_text("utf8"))
                break
            except (OSError, ValueError):
                pass
    projects_list = storage.list_projects(JOBS)
    return {
        "benchmark": bench,
        "workspace_projects": len(projects_list),
        "workspace_exported": sum(1 for p in projects_list if p.get("has_export")),
    }


if (ROOT / "web/assets").is_dir():
    app.mount("/assets", StaticFiles(directory=ROOT / "web/assets"), name="assets")
app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")
