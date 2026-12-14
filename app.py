import json
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

import media, engine, storage, exports
from cloud_guard import permitted, Guard
from dotenv import load_dotenv
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from azure_services import Azure, ServiceError, missing
from timeline import schedule, optimized_schedule, overlap_seconds, captions

ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/".env")
JOBS=Path(os.getenv("LABCUE_DATA_DIR", str(ROOT/"data"))).resolve()
MAX_BYTES=200*1024*1024
slots=threading.BoundedSemaphore(1)
app=FastAPI(title="LabCue",docs_url="/docs",redoc_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","testserver"])


@app.middleware("http")
async def local_requests(req, call_next):
    origin=req.headers.get("origin")
    if req.method in {"POST","PUT","PATCH","DELETE"} and origin and urlparse(origin).netloc != req.headers.get("host"):
        return JSONResponse({"detail":"Open LabCue directly to submit work."},403)
    if req.method in {"POST","PUT","PATCH","DELETE"} and req.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail":"Cross-site request blocked."},403)
    response=await call_next(req)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="no-referrer"
    if req.url.path.startswith("/api") or req.url.path=="/":
        response.headers["Cache-Control"]="no-store"
    return response


@app.exception_handler(ServiceError)
async def provider_error(req, error):
    return JSONResponse({"detail":str(error)},status_code=503)


@app.exception_handler(media.MediaError)
async def invalid_video(req,error):
    return JSONResponse({"detail":str(error)},status_code=422)


def new_job():
    JOBS.mkdir(parents=True,exist_ok=True)
    folder=JOBS/uuid.uuid4().hex
    folder.mkdir()
    return folder


def find_job(job):
    if not re.fullmatch("[0-9a-f]{32}",job):
        raise HTTPException(404,"Workspace not found.")
    folder=JOBS/job
    if not (folder/"project.json").is_file():
        raise HTTPException(404,"Project not found.")
    os.utime(folder,None)
    return folder


def record(folder):
    return json.loads((folder/"project.json").read_text("utf8"))


def public(folder,data):
    return {k:v for k,v in data.items() if k!="busy"} | {"job":folder.name}


def analyze(source, folder, title, live, mode=None, stt="local", tts="local", ocr="local"):
    duration,has_audio=media.prepare(source,folder)
    source.unlink()
    wav=folder/"speech.wav"
    busy=media.audible_spans(wav,duration)
    events=engine.detect(folder,duration,limit=min(60,max(8,int(duration/3)))) if mode else media.sample_events(folder,duration)
    provenance={}
    if mode:
        if stt=='azure':
            phrases=Azure(providers=('speech',),guard=Guard(JOBS)).transcribe(wav,duration,busy) if busy else []
            provider='azure-speech' if busy else 'no-audible-audio'
        else:
            phrases,provider=engine.transcribe(wav,busy,duration)
        ocr_fn=engine.local_ocr
        if ocr=='azure':
            from vision import Vision
            ocr_fn=Vision(JOBS).read
        provenance={'stt':provider,'tts':tts,'ocr':'azure-vision' if ocr=='azure' else 'local-tesseract' if shutil.which('tesseract') else 'unavailable','description':'local evidence template'}
        cues=engine.annotate(events,phrases,folder,ocr=ocr_fn,transcript_available=not busy or bool(phrases))
    elif live:
        azure=Azure()
        phrases=azure.transcribe(wav,duration,busy) if has_audio and busy else []
        cues=azure.describe(events,phrases,folder)
    else:
        phrases=[]
        cues=[{**event,"text":""} for event in events]
    data={"title":title,"duration":duration,"mode":mode or ("azure" if live else "manual"),"phrases":phrases,
          "busy":busy,"cues":cues,"providers":provenance,"coverage":engine.coverage(cues)}
    storage.save(folder,data)
    wav.unlink(missing_ok=True)
    shutil.rmtree(folder/"thumbs",ignore_errors=True)
    return public(folder,data)


class Edit(BaseModel):
    id: int
    text: str=Field(min_length=1,max_length=240)


class Selection(BaseModel):
    cues: list[Edit]=Field(max_length=60)


def render(folder, edits):
    data=record(folder)
    known={c["id"]:c for c in data["cues"]}
    chosen={e.id:" ".join(e.text.split()) for e in edits}
    if len(chosen)!=len(edits) or not set(chosen).issubset(known) or not all(chosen.values()):
        raise HTTPException(422,"Select valid, unique cues and enter a description for each.")
    output=folder/uuid.uuid4().hex
    output.mkdir()
    try:
        measured=[]
        synth=Azure().synthesize if data["mode"]=="azure" else Azure(providers=("speech",),guard=Guard(JOBS)).synthesize if data.get("providers",{}).get("tts")=="azure" else media.local_voice
        for original in data["cues"]:
            idx=original["id"]
            if idx not in chosen:
                continue
            path=output/f"cue-{idx}.wav"
            synth(chosen[idx],path)
            measured.append({**original,"text":chosen[idx],"length":media.voice_length(path)})
        algorithm=optimized_schedule if data['mode'] in ('offline','hybrid') else schedule
        placed=algorithm(measured,data['phrases']+data['busy'],data['duration'])
        if overlap_seconds(placed,data['phrases']+data['busy']): raise media.MediaError('Narration overlaps a protected interval; export stopped.')
        data['scheduler']={'method':algorithm.__name__,'detected_speech_overlap_seconds':overlap_seconds(placed,data['phrases']+data['busy'])}
        media.mix(folder/"source.mp4",output,placed,data["duration"])
        captions(output/"captions.vtt",data["phrases"],placed)
        for cue in data['cues']:
            if cue['id'] in chosen: cue.update(text=chosen[cue['id']],review_status='approved')
            elif cue.get('review_status')=='approved': cue['review_status']='pending'
        exports.write(output,data,placed)
        data['latest_export']={'version':output.name,'cues':placed}
        data['coverage']=engine.coverage(data['cues'],placed)
        storage.save(folder,data)
        for part in output.glob("*.wav"):
            part.unlink()
        return {"version":output.name,"cues":placed}
    except BaseException:
        shutil.rmtree(output,ignore_errors=True)
        raise


@app.get("/")
def index():
    return FileResponse(ROOT/"web/index.html")


@app.get("/api/status")
def status():
    return {"configured":not missing() and permitted("foundry") and permitted("stt"),"missing":missing(),"speech_available":not any(not os.getenv(k) for k in ("AZURE_SPEECH_KEY","AZURE_SPEECH_REGION")) and permitted("stt"),"vision_available":bool(os.getenv("AZURE_VISION_KEY") and os.getenv("AZURE_VISION_ENDPOINT") and permitted("ocr")),"offline":True,"live_verified":False}


@app.post("/api/sample")
def example():
    folder=new_job()
    shutil.copytree(ROOT/"demo",folder,dirs_exist_ok=True)
    data=record(folder)
    storage.save(folder,data)
    return public(folder,data)


@app.post("/api/analyze")
async def cloud_upload(req:Request):
    return await upload(req, live=True)


@app.post("/api/review")
async def manual_upload(req:Request):
    return await upload(req, live=False)


@app.post('/api/offline')
async def offline_upload(req:Request):
    return await upload(req,False,'offline')

@app.post('/api/hybrid')
async def hybrid_upload(req:Request):
    stt=req.query_params.get('stt','local');tts=req.query_params.get('tts','local');ocr=req.query_params.get('ocr','local')
    if stt not in ('local','azure') or tts not in ('local','azure') or ocr not in ('local','azure'): raise HTTPException(422,'Invalid provider.')
    if 'azure' in (stt,tts) and (not permitted('stt') or not os.getenv('AZURE_SPEECH_KEY') or not os.getenv('AZURE_SPEECH_REGION')): raise ServiceError('Azure Speech F0 consent and settings required.')
    if ocr=='azure' and not permitted('ocr'):raise ServiceError('Azure Vision F0 consent required.')
    return await upload(req,False,'hybrid',stt,tts,ocr)

async def upload(req:Request, live, mode=None, stt='local', tts='local',ocr='local'):
    if live and (missing() or not permitted("foundry") or not permitted("stt")):
        raise ServiceError("Configure the Azure settings in .env to analyze your own video. The example is available now.")
    if not slots.acquire(blocking=False):
        raise HTTPException(429,"A media processing job is busy. Try again shortly.")
    folder=None
    try:
        folder=new_job()
        source=folder/"incoming.mov"
        size=0
        with source.open("wb") as stream:
            async for block in req.stream():
                size+=len(block)
                if size>MAX_BYTES:
                    raise HTTPException(413,"The maximum upload size is 200 MiB.")
                stream.write(block)
        if size==0:
            raise HTTPException(422,"Choose a video first.")
        title=req.query_params.get("title","My tutorial").strip()[:120] or "My tutorial"
        return await run_in_threadpool(analyze,source,folder,title,live,mode,stt,tts,ocr)
    except BaseException:
        if folder:
            shutil.rmtree(folder,ignore_errors=True)
        raise
    finally:
        slots.release()


@app.get("/api/{job}/media/{name}")
def evidence(job:str,name:str):
    folder=find_job(job)
    if name!="source.mp4" and not re.fullmatch(r"(before|after)-[1-9][0-9]?\.jpg",name):
        raise HTTPException(404)
    path=folder/name
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@app.post("/api/{job}/render")
def export(job:str,selection:Selection):
    if not slots.acquire(blocking=False):
        raise HTTPException(429,"A media processing job is busy. Try again shortly.")
    try:
        return render(find_job(job),selection.cues)
    finally:
        slots.release()


@app.get("/api/{job}/exports/{version}/{name}")
def artifact(job:str,version:str,name:str):
    folder=find_job(job)
    if not re.fullmatch("[0-9a-f]{32}",version) or name not in exports.FILES:
        raise HTTPException(404)
    path=folder/version/name
    if not (path.parent/"review.json").is_file() or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@app.get('/api/projects')
def projects(): return storage.list_projects(JOBS)

@app.get('/api/projects/{job}')
def project(job:str):
    folder=find_job(job);return public(folder,record(folder))

@app.delete('/api/projects/{job}')
def delete_project(job:str):
    if not slots.acquire(blocking=False): raise HTTPException(409,'Processing busy.')
    try:
        folder=find_job(job);shutil.rmtree(folder);storage.delete(JOBS,job);Guard(JOBS).clear_cache();return {'deleted':job}
    finally: slots.release()

class ReviewCue(BaseModel):
    id:int
    text:str=Field(max_length=240)
    review_status:str=Field(pattern='^(pending|approved|rejected)$')

class Review(BaseModel):
    cues:list[ReviewCue]=Field(max_length=60)

@app.put('/api/projects/{job}/review')
def save_review(job:str,review:Review):
    if not slots.acquire(blocking=False): raise HTTPException(409,"Processing busy.")
    try: return _save_review(job,review)
    finally: slots.release()

def _save_review(job,review):
    folder=find_job(job);data=record(folder);known={c['id']:c for c in data['cues']}
    ids=[c.id for c in review.cues]
    if len(set(ids))!=len(ids) or not set(ids)<=known.keys() or any(c.review_status=='approved' and not c.text.strip() for c in review.cues): raise HTTPException(422,'Invalid review.')
    for c in review.cues: known[c.id].update(text=c.text,review_status=c.review_status)
    data.pop('latest_export',None);data['coverage']=engine.coverage(data['cues']);storage.save(folder,data)
    return public(folder,data)

app.mount("/static",StaticFiles(directory=ROOT/"web"),name="static")
