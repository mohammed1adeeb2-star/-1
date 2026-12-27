import glob
import os
import uuid
from urllib.parse import urlparse

from flask import Flask, after_this_request, jsonify, request, send_file
from flask_cors import CORS
import yt_dlp

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "downloads")
os.makedirs(OUT_DIR, exist_ok=True)

# المواقع المسموحة
ALLOWED = ("youtube.com", "youtu.be", "tiktok.com", "instagram.com", "facebook.com", "fb.watch")

app = Flask(__name__)
CORS(app)


def is_allowed(url):
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    return any(host == d or host.endswith("." + d) for d in ALLOWED)


@app.get("/")
def home():
    return send_file(os.path.join(BASE_DIR, "index.html"))


# ملفات التطبيق
@app.get("/<any('manifest.json', 'icon-192.png', 'icon-512.png'):name>")
def app_files(name):
    return send_file(os.path.join(BASE_DIR, name))


@app.post("/convert")
def convert():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not is_allowed(url):
        return jsonify({"error": "الصق رابط فيديو صحيح."}), 400

    is_video = data.get("mode") == "video"
    ext = "mp4" if is_video else "m4a"

    job_id = uuid.uuid4().hex
    ydl_opts = {
        "outtmpl": os.path.join(OUT_DIR, f"{job_id}.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
    }
    if is_video:
        # جودة لحد 720 عشان السيرفر المجاني
        ydl_opts["format"] = "bv*+ba/b"
        ydl_opts["format_sort"] = ["res:720", "vcodec:h264", "acodec:aac"]
        ydl_opts["merge_output_format"] = "mp4"
        ydl_opts["postprocessors"] = [
            {"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}
        ]
    else:
        ydl_opts["format"] = "bestaudio/best"
        ydl_opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}
        ]

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except Exception as exc:
        return jsonify({"error": f"فشل التحميل: {exc}"}), 500

    file_path = os.path.join(OUT_DIR, f"{job_id}.{ext}")
    if not os.path.exists(file_path):
        return jsonify({"error": "ما انحفظ الملف."}), 500

    title = (info.get("title") or "audio")[:80].replace("/", "_").replace("\\", "_")

    @after_this_request
    def cleanup(response):
        for path in glob.glob(os.path.join(OUT_DIR, f"{job_id}.*")):
            try:
                os.remove(path)
            except OSError:
                pass
        return response

    return send_file(file_path, as_attachment=True, download_name=f"{title}.{ext}")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
