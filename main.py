"""
SnapDrop Backend v5 — FastAPI + yt-dlp + SSE Progress
pip install fastapi uvicorn yt-dlp httpx sse-starlette
Needs ffmpeg: set FFMPEG_LOCATION below
"""

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from sse_starlette.sse import EventSourceResponse
import yt_dlp
import asyncio, os, re, tempfile, unicodedata, shutil, json, uuid, time
from urllib.parse import unquote, quote
from threading import Thread
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="SnapDrop API", version="5.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)

# ── Set your FFmpeg path ─────────────────────────────────────────────────────
# Windows example: r"C:\ffmpeg\bin"
# Leave "" to use system PATH
FFMPEG_LOCATION = ""   # Linux server — ffmpeg is on PATH
# ────────────────────────────────────────────────────────────────────────────

# In-memory job store: {job_id: {...}}
JOBS: dict = {}


# ─────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────

def safe_filename(title: str, ext: str) -> str:
    name = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    name = re.sub(r'[\\/*?:"<>|]', "", name)
    name = re.sub(r'[\s\-–—]+', "-", name).strip("-")
    return f"{(name or 'video')[:100]}.{ext}"


def content_disposition(filename: str) -> str:
    ascii_fb = filename.encode("ascii", "ignore").decode("ascii") or "video.mp4"
    return f'attachment; filename="{ascii_fb}"; filename*=UTF-8\'\'{quote(filename, safe="")}'


MIME = {
    "mp4": "video/mp4", "webm": "video/webm", "mkv": "video/x-matroska",
    "mp3": "audio/mpeg", "m4a": "audio/mp4", "opus": "audio/ogg",
}


def get_ffmpeg() -> str | None:
    """Return ffmpeg bin folder, empty string if on PATH, or None if missing."""
    if FFMPEG_LOCATION:
        exe = os.path.join(FFMPEG_LOCATION, "ffmpeg.exe")
        if os.path.exists(exe):
            return FFMPEG_LOCATION
    if shutil.which("ffmpeg"):
        return ""
    return None


def fmt_speed(bps: float) -> str:
    if not bps: return ""
    if bps > 1_000_000: return f"{bps/1_000_000:.1f} MB/s"
    if bps > 1_000:     return f"{bps/1_000:.0f} KB/s"
    return f"{bps:.0f} B/s"


def fmt_eta(secs: int) -> str:
    if not secs: return ""
    if secs >= 3600: return f"{secs//3600}h {(secs%3600)//60}m"
    if secs >= 60:   return f"{secs//60}m {secs%60}s"
    return f"{secs}s"


def fmt_size(b: float) -> str:
    if not b: return ""
    if b > 1_000_000_000: return f"{b/1_000_000_000:.2f} GB"
    if b > 1_000_000:     return f"{b/1_000_000:.1f} MB"
    return f"{b/1_000:.0f} KB"


def _extract_info(url, opts):
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)


# ─────────────────────────────────────────────────────────────
# /health
# ─────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    ffmpeg = get_ffmpeg()
    return {
        "status":       "ok",
        "yt_dlp":       yt_dlp.version.__version__,
        "ffmpeg_found": ffmpeg is not None,
        "ffmpeg_path":  ffmpeg if ffmpeg is not None else "NOT FOUND",
    }


# ─────────────────────────────────────────────────────────────
# /debug  — show all formats for a URL
# ─────────────────────────────────────────────────────────────
@app.get("/debug")
async def debug_formats(url: str = Query(...)):
    url = unquote(url)
    opts = {"quiet": True, "no_warnings": True}
    ffmpeg = get_ffmpeg()
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg

    loop = asyncio.get_event_loop()
    try:
        info = await loop.run_in_executor(None, _extract_info, url, opts)
    except Exception as e:
        raise HTTPException(400, str(e))

    rows = []
    for f in info.get("formats", []):
        rows.append({
            "format_id": f.get("format_id"),
            "ext":       f.get("ext"),
            "height":    f.get("height"),
            "vcodec":    f.get("vcodec"),
            "acodec":    f.get("acodec"),
            "abr":       f.get("abr"),
            "note":      f.get("format_note"),
            "filesize":  f.get("filesize") or f.get("filesize_approx"),
        })

    video_only = [r for r in rows if r["vcodec"] not in (None,"none") and r["acodec"] in (None,"none")]
    audio_only = [r for r in rows if r["acodec"] not in (None,"none") and r["vcodec"] in (None,"none")]
    combined   = [r for r in rows if r["vcodec"] not in (None,"none") and r["acodec"] not in (None,"none")]

    return JSONResponse({
        "title":       info.get("title"),
        "ffmpeg_path": get_ffmpeg(),
        "video_only":  video_only,
        "audio_only":  audio_only,
        "combined_av": combined,
        "all_formats": rows,
    })


# ─────────────────────────────────────────────────────────────
# /info  — metadata + format list for frontend
# ─────────────────────────────────────────────────────────────
@app.get("/info")
async def get_info(url: str = Query(...)):
    url = unquote(url)
    opts = {"quiet": True, "no_warnings": True, "socket_timeout": 20}
    ffmpeg = get_ffmpeg()
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg

    loop = asyncio.get_event_loop()
    try:
        info = await loop.run_in_executor(None, _extract_info, url, opts)
    except yt_dlp.utils.DownloadError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, "Failed to fetch video info")

    formats = []
    for f in info.get("formats", []):
        formats.append({
            "format_id":       f.get("format_id"),
            "ext":             f.get("ext"),
            "url":             f.get("url"),
            "vcodec":          f.get("vcodec"),
            "acodec":          f.get("acodec"),
            "height":          f.get("height"),
            "width":           f.get("width"),
            "fps":             f.get("fps"),
            "abr":             f.get("abr"),
            "filesize":        f.get("filesize"),
            "filesize_approx": f.get("filesize_approx"),
            "format_note":     f.get("format_note"),
        })

    return JSONResponse({
        "title":       info.get("title"),
        "thumbnail":   info.get("thumbnail"),
        "duration":    info.get("duration"),
        "uploader":    info.get("uploader") or info.get("channel"),
        "view_count":  info.get("view_count"),
        "webpage_url": info.get("webpage_url"),
        "formats":     formats,
    })


# ─────────────────────────────────────────────────────────────
# /start-download  — kicks off background job, returns job_id
# ─────────────────────────────────────────────────────────────
@app.get("/start-download")
async def start_download(
    url:       str = Query(...),
    format_id: str = Query(...),
    title:     str = Query("video"),
    ext:       str = Query("mp4"),
    is_audio:  str = Query("false"),
):
    url        = unquote(url)
    title      = unquote(title)
    format_id  = unquote(format_id)
    ext        = unquote(ext)
    audio_only = is_audio.lower() == "true"

    ffmpeg = get_ffmpeg()
    if ffmpeg is None:
        raise HTTPException(500, "FFmpeg not found. Set FFMPEG_LOCATION in main.py")

    job_id  = str(uuid.uuid4())
    tmp_dir = tempfile.mkdtemp()

    JOBS[job_id] = {
        "status":   "starting",
        "phase":    "Initializing…",
        "percent":  0,
        "speed":    "",
        "eta":      "",
        "filesize": "",
        "filepath": None,
        "filename": None,
        "error":    None,
        "tmp_dir":  tmp_dir,
    }

    thread = Thread(
        target=_download_thread,
        args=(job_id, url, format_id, title, ext, audio_only, tmp_dir, ffmpeg),
        daemon=True,
    )
    thread.start()

    return JSONResponse({"job_id": job_id})


def _download_thread(job_id, url, format_id, title, ext, audio_only, tmp_dir, ffmpeg):
    output_tmpl = os.path.join(tmp_dir, "output.%(ext)s")

    def progress_hook(d):
        job = JOBS.get(job_id)
        if not job:
            return

        status = d.get("status")

        if status == "downloading":
            total      = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes", 0)
            percent    = int(downloaded / total * 100) if total else 0

            job["status"]   = "downloading"
            job["phase"]    = "Downloading…"
            job["percent"]  = percent
            job["speed"]    = fmt_speed(d.get("speed") or 0)
            job["eta"]      = fmt_eta(d.get("eta") or 0)
            job["filesize"] = fmt_size(total)

        elif status == "finished":
            job["status"]  = "merging"
            job["phase"]   = "Merging video + audio with FFmpeg…"
            job["percent"] = 99
            job["speed"]   = ""
            job["eta"]     = ""

    if audio_only:
        ydl_format = format_id
        postprocs  = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]
        merge_ext  = "mp3"
    else:
        ydl_format = f"{format_id}+bestaudio[ext=m4a]/bestaudio"
        postprocs  = []
        merge_ext  = "mp4"

    ydl_opts = {
        "quiet":               True,
        "no_warnings":         True,
        "format":              ydl_format,
        "outtmpl":             output_tmpl,
        "merge_output_format": merge_ext,
        "postprocessors":      postprocs,
        "progress_hooks":      [progress_hook],
        "socket_timeout":      60,
        "retries":             3,
    }
    if ffmpeg:
        ydl_opts["ffmpeg_location"] = ffmpeg

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)

        # Locate the output file
        filepath = None
        try:
            filepath = info["requested_downloads"][0]["filepath"]
        except (KeyError, IndexError, TypeError):
            pass

        if not filepath or not os.path.exists(filepath):
            files = [
                os.path.join(tmp_dir, f) for f in os.listdir(tmp_dir)
                if not f.endswith((".part", ".ytdl", ".tmp"))
            ]
            if files:
                filepath = max(files, key=os.path.getmtime)

        if not filepath or not os.path.exists(filepath):
            raise FileNotFoundError("Output file missing after download")

        actual_ext = filepath.rsplit(".", 1)[-1].lower()
        safe_name  = safe_filename(title, actual_ext)
        file_size  = os.path.getsize(filepath)

        JOBS[job_id].update({
            "status":   "ready",
            "phase":    "Done!",
            "percent":  100,
            "filepath": filepath,
            "filename": safe_name,
            "filesize": fmt_size(file_size),
            "speed":    "",
            "eta":      "",
        })

    except Exception as e:
        logger.error(f"Job {job_id} failed: {e}")
        JOBS[job_id].update({
            "status": "error",
            "phase":  "Error",
            "error":  str(e),
        })
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────
# /progress/{job_id}  — SSE stream of live progress updates
# ─────────────────────────────────────────────────────────────
@app.get("/progress/{job_id}")
async def progress_stream(job_id: str):
    async def event_generator():
        last_sent = None
        start     = time.time()
        timeout   = 600  # 10 min max

        while True:
            job = JOBS.get(job_id)
            if not job:
                yield {"data": json.dumps({"status": "error", "error": "Job not found"})}
                break

            payload = {
                "status":   job["status"],
                "phase":    job["phase"],
                "percent":  job["percent"],
                "speed":    job["speed"],
                "eta":      job["eta"],
                "filesize": job["filesize"],
                "filename": job.get("filename", ""),
                "error":    job.get("error", ""),
            }

            payload_str = json.dumps(payload)
            if payload_str != last_sent:
                yield {"data": payload_str}
                last_sent = payload_str

            if job["status"] in ("ready", "error"):
                break

            if time.time() - start > timeout:
                break

            await asyncio.sleep(0.4)

    return EventSourceResponse(event_generator())


# ─────────────────────────────────────────────────────────────
# /serve/{job_id}  — stream the finished file to browser
# ─────────────────────────────────────────────────────────────
@app.get("/serve/{job_id}")
async def serve_file(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if job["status"] != "ready":
        raise HTTPException(400, f"File not ready (status: {job['status']})")

    filepath = job["filepath"]
    filename = job["filename"]

    if not filepath or not os.path.exists(filepath):
        raise HTTPException(404, "File missing from disk")

    actual_ext   = filepath.rsplit(".", 1)[-1].lower()
    content_type = MIME.get(actual_ext, "application/octet-stream")
    file_size    = os.path.getsize(filepath)
    tmp_dir      = job.get("tmp_dir")

    def streamer():
        try:
            with open(filepath, "rb") as fh:
                while chunk := fh.read(65536):
                    yield chunk
        finally:
            try:
                JOBS.pop(job_id, None)
                os.remove(filepath)
                if tmp_dir:
                    shutil.rmtree(tmp_dir, ignore_errors=True)
            except Exception:
                pass

    return StreamingResponse(
        streamer(),
        media_type=content_type,
        headers={
            "Content-Disposition": content_disposition(filename),
            "Content-Length":      str(file_size),
            "Cache-Control":       "no-cache",
        },
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
