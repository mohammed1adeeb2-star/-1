import os
import re
import glob
import uuid
import threading
import time
from urllib.parse import urlparse

from flask import Flask, jsonify, request, send_file, after_this_request
from flask_cors import CORS
import yt_dlp

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "downloads")
os.makedirs(OUT_DIR, exist_ok=True)

IS_ANDROID = "ANDROID_ARGUMENT" in os.environ
if IS_ANDROID:
    from jnius import autoclass, detach
    PythonActivity = autoclass("org.kivy.android.PythonActivity")
    ContentValues = autoclass("android.content.ContentValues")
    Downloads = autoclass("android.provider.MediaStore$Downloads")


def save_to_phone(path, name):
    # يحفظ الملف في التنزيلات/Wamdah على الموبايل
    values = ContentValues()
    values.put("_display_name", name)
    values.put("relative_path", "Download/Wamdah")
    resolver = PythonActivity.mActivity.getContentResolver()
    uri = resolver.insert(Downloads.EXTERNAL_CONTENT_URI, values)
    stream = resolver.openOutputStream(uri)
    try:
        with open(path, "rb") as f:
            while chunk := f.read(65536):
                stream.write(chunk)
    finally:
        stream.close()


ALLOWED = (
    "youtube.com", "youtu.be", "tiktok.com",
    "instagram.com", "facebook.com", "fb.watch"
)

app = Flask(__name__)
CORS(app)

# In-memory job status. Jobs are kept while this server process is running.
JOBS = {}
LOCK = threading.Lock()


def is_allowed(url):
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return False

    if parsed.scheme not in ("http", "https"):
        return False

    return any(host == domain or host.endswith("." + domain) for domain in ALLOWED)


def safe_title(value):
    value = re.sub(r'[\\/:*?"<>|]+', "_", value or "download")
    return value.strip(" ._")[:80] or "download"


def update_job(job_id, **values):
    with LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(values)


def run_download(job_id, url, mode):
    is_video = mode == "video"
    ext = "mp4" if is_video else "m4a"
    output_template = os.path.join(OUT_DIR, f"{job_id}.%(ext)s")

    def progress_hook(data):
        status = data.get("status")
        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            downloaded = data.get("downloaded_bytes") or 0
            percent = round(downloaded * 100 / total) if total else 0
            update_job(job_id, state="downloading", percent=max(0, min(percent, 99)))
        elif status == "finished":
            update_job(job_id, state="processing", percent=99)

    options = {
        "outtmpl": output_template,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [progress_hook],
        "socket_timeout": 30,
        "retries": 3,
    }

    if is_video:
        options.update({
            "format": "best[height<=720][ext=mp4]/best[height<=720]/best",
            "merge_output_format": "mp4",
        })
    else:
        options.update({
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "m4a",
                "preferredquality": "192",
            }],
        })

    if IS_ANDROID:
        options.pop("postprocessors", None)
        options.pop("merge_output_format", None)
        options["format"] = (
            "best[height<=720][ext=mp4]/best[ext=mp4]/best" if is_video
            else "bestaudio[ext=m4a]/bestaudio/best[ext=mp4]/best"
        )

    try:
        update_job(job_id, state="downloading", percent=0)
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)

        expected_path = os.path.join(OUT_DIR, f"{job_id}.{ext}")
        if not os.path.isfile(expected_path):
            # Some extractors/container combinations may leave a different extension.
            matches = glob.glob(os.path.join(OUT_DIR, f"{job_id}.*"))
            if matches:
                expected_path = matches[0]
            else:
                raise RuntimeError("اكتمل التحميل لكن لم يتم العثور على الملف الناتج.")

        if IS_ANDROID:
            ext_found = os.path.splitext(expected_path)[1]
            save_to_phone(expected_path, safe_title(info.get("title")) + ext_found)

        update_job(
            job_id,
            state="done",
            percent=100,
            path=expected_path,
            filename=f"{safe_title(info.get('title'))}.{os.path.splitext(expected_path)[1].lstrip('.')}",
        )
    except Exception as exc:
        update_job(job_id, state="error", error=f"فشل التحميل: {str(exc)[:400]}")
    finally:
        if IS_ANDROID:
            detach()


@app.get("/")
def home():
    return send_file(os.path.join(BASE_DIR, "index.html"))


@app.get("/<any('manifest.json', 'icon-192.png', 'icon-512.png'):name>")
def app_files(name):
    return send_file(os.path.join(BASE_DIR, name))


@app.post("/start")
def start_download():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    mode = data.get("mode", "audio")

    if not is_allowed(url):
        return jsonify({"error": "الصق رابط فيديو صحيح من موقع مدعوم."}), 400
    if mode not in ("audio", "video"):
        return jsonify({"error": "نوع التحميل غير صحيح."}), 400

    job_id = uuid.uuid4().hex
    with LOCK:
        JOBS[job_id] = {
            "state": "queued",
            "percent": 0,
            "created": time.time(),
        }

    thread = threading.Thread(
        target=run_download,
        args=(job_id, url, mode),
        daemon=True,
    )
    thread.start()
    return jsonify({"id": job_id}), 202


@app.get("/progress/<job_id>")
def download_progress(job_id):
    with LOCK:
        job = JOBS.get(job_id)
        if not job:
            return jsonify({"error": "عملية التحميل غير موجودة أو انتهت صلاحيتها."}), 404
        response = {
            "state": job.get("state", "queued"),
            "percent": job.get("percent", 0),
        }
        if job.get("error"):
            response["error"] = job["error"]
    return jsonify(response)


@app.get("/file/<job_id>")
def get_downloaded_file(job_id):
    with LOCK:
        job = JOBS.get(job_id)
        if not job or job.get("state") != "done":
            return jsonify({"error": "الملف لم يصبح جاهزاً بعد."}), 404
        path = job.get("path")
        filename = job.get("filename", "download")

    if not path or not os.path.isfile(path):
        return jsonify({"error": "ملف التحميل غير موجود على السيرفر."}), 404

    @after_this_request
    def cleanup(response):
        try:
            if os.path.isfile(path):
                os.remove(path)
        except OSError:
            pass
        with LOCK:
            JOBS.pop(job_id, None)
        return response

    return send_file(path, as_attachment=True, download_name=filename)


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port, threaded=True)
