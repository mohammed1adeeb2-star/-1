import glob
import os
import uuid
from flask import Flask, after_this_request, jsonify, request, send_file
from flask_cors import CORS
import yt_dlp

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "downloads")
os.makedirs(OUT_DIR, exist_ok=True)

app = Flask(__name__)
CORS(app)


@app.get("/")
def home():
    return send_file(os.path.join(BASE_DIR, "index.html"))


@app.post("/convert")
def convert():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url or ("youtube.com" not in url and "youtu.be" not in url):
        return jsonify({"error": "حط رابط يوتيوب صحيح أولاً."}), 400

    job_id = uuid.uuid4().hex
    out_tpl = os.path.join(OUT_DIR, f"{job_id}.%(ext)s")

    ydl_opts = {
     "format": "bestaudio[ext=m4a]/bestaudio",
        "outtmpl": out_tpl,
        "noplaylist": True,
        "quiet": True,
        "extractor_args": {
            "youtube": {
                "player_client": ["tv", "web_safari", "mweb"],
            }
        },
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = (info.get("title") or "audio").replace("/", "_").replace("\\", "_")
    except Exception as exc:
        return jsonify({"error": f"فشل التحويل: {exc}"}), 500

    matches = glob.glob(os.path.join(OUT_DIR, f"{job_id}.*"))
    if not matches:
        return jsonify({"error": "ما انحفظ ملف الصوت."}), 500

    file_path = matches[0]
    ext = os.path.splitext(file_path)[1] or ".m4a"

    @after_this_request
    def cleanup(response):
        try:
            os.remove(file_path)
        except OSError:
            pass
        return response

    return send_file(file_path, as_attachment=True, download_name=f"{title}{ext}")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
