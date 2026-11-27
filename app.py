import os
import requests
from flask import Flask, request, Response, jsonify, stream_with_context
from flask_cors import CORS

app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": ["https://top-notch-music-ai.onrender.com"]}})

ELEVENLABS_URL = "https://api.elevenlabs.io/v1/music"

@app.get("/health")
def health():
    return jsonify({"ok": True, "service": "top-notch-music-ai-api"})

@app.post("/api/music/generate")
def generate_music():
    api_key = os.getenv("ELEVENLABS_API_KEY")
    if not api_key:
        return jsonify({"error": "Music provider key is not configured on the server yet."}), 503

    data = request.get_json(silent=True) or {}
    prompt = str(data.get("prompt", "")).strip()
    if not prompt or len(prompt) > 4100:
        return jsonify({"error": "Enter a music prompt between 1 and 4100 characters."}), 400

    payload = {
        "model_id": "music_v2_5",
        "prompt": prompt,
        "music_length_ms": int(data.get("music_length_ms", 60000)),
        "force_instrumental": bool(data.get("force_instrumental", False))
    }
    if not 3000 <= payload["music_length_ms"] <= 600000:
        return jsonify({"error": "Song length must be between 3 seconds and 10 minutes."}), 400

    try:
        upstream = requests.post(
            ELEVENLABS_URL,
            params={"output_format": "mp3_48000_192"},
            headers={"xi-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
            stream=True,
            timeout=(15, 300)
        )
        if not upstream.ok:
            detail = upstream.text[:1500]
            upstream.close()
            return jsonify({"error": "Music provider request failed.", "detail": detail}), upstream.status_code

        song_id = upstream.headers.get("song-id", "")
        def audio_chunks():
            try:
                for chunk in upstream.iter_content(chunk_size=64 * 1024):
                    if chunk:
                        yield chunk
            finally:
                upstream.close()

        response = Response(stream_with_context(audio_chunks()), mimetype="audio/mpeg")
        response.headers["Content-Disposition"] = 'attachment; filename="top-notch-generated-song.mp3"'
        response.headers["X-Song-Id"] = song_id
        response.headers["Access-Control-Expose-Headers"] = "X-Song-Id, Content-Disposition"
        return response
    except requests.Timeout:
        return jsonify({"error": "Music generation timed out. Try a shorter track or try again."}), 504
    except requests.RequestException:
        return jsonify({"error": "Could not reach the music provider. Please try again."}), 502

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
