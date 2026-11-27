import os
import requests
import json
from flask import Flask, request, Response, jsonify, stream_with_context, session, redirect
from flask_cors import CORS
from cryptography.fernet import Fernet, InvalidToken
import psycopg
from google_auth_oauthlib.flow import Flow

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "development-only-change-me")
app.config.update(SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
CORS(app, resources={r"/api/*": {"origins": ["https://top-notch-music-ai.onrender.com"]}})

ELEVENLABS_URL = "https://api.elevenlabs.io/v1/music"
YOUTUBE_REDIRECT_URI = "https://top-notch-music-ai-api.onrender.com/oauth/youtube/callback"
YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def youtube_configured():
    return all(os.getenv(k) for k in ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "DATABASE_URL", "TOKEN_ENCRYPTION_KEY", "FLASK_SECRET_KEY"])

def db_connection():
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10)

def ensure_youtube_table():
    with db_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS youtube_oauth_tokens (
                account_key TEXT PRIMARY KEY,
                encrypted_credentials TEXT NOT NULL,
                connected_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

def token_cipher():
    return Fernet(os.environ["TOKEN_ENCRYPTION_KEY"].encode("utf-8"))

def make_youtube_flow(state=None):
    client_config = {
        "web": {
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [YOUTUBE_REDIRECT_URI]
        }
    }
    flow = Flow.from_client_config(client_config, scopes=YOUTUBE_SCOPES, state=state)
    flow.redirect_uri = YOUTUBE_REDIRECT_URI
    return flow

@app.get("/health")
def health():
    return jsonify({"ok": True, "service": "top-notch-music-ai-api"})

@app.get("/api/youtube/status")
def youtube_status():
    if not youtube_configured():
        return jsonify({"connected": False, "status": "setup_required"})
    try:
        ensure_youtube_table()
        with db_connection() as conn:
            row = conn.execute("SELECT connected_at FROM youtube_oauth_tokens WHERE account_key = %s", ("owner",)).fetchone()
        return jsonify({"connected": bool(row), "connected_at": row[0].isoformat() if row else None})
    except Exception:
        app.logger.exception("YouTube status check failed")
        return jsonify({"connected": False, "status": "temporarily_unavailable"}), 503

@app.get("/oauth/youtube/start")
def youtube_oauth_start():
    if not youtube_configured():
        return "YouTube connection is not ready. Secure database and server environment settings are required first.", 503
    try:
        ensure_youtube_table()
        flow = make_youtube_flow()
        authorization_url, state = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent"
        )
        session["youtube_oauth_state"] = state
        return redirect(authorization_url)
    except Exception:
        app.logger.exception("Could not start YouTube OAuth")
        return "Could not start YouTube authorization. Please try again later.", 503

@app.get("/oauth/youtube/callback")
def youtube_oauth_callback():
    if not youtube_configured():
        return "YouTube connection cannot be completed until secure database settings are configured.", 503
    expected_state = session.pop("youtube_oauth_state", None)
    returned_state = request.args.get("state")
    if not expected_state or not returned_state or returned_state != expected_state:
        return "Authorization state check failed. Return to TOP NOTCH MUSIC and try connecting again.", 400
    if request.args.get("error"):
        return redirect("https://top-notch-music-ai.onrender.com/?youtube=cancelled")
    try:
        flow = make_youtube_flow(state=expected_state)
        flow.fetch_token(authorization_response=request.url)
        credentials = flow.credentials
        if not credentials.refresh_token:
            return "Google did not return a refresh token. Reconnect and approve access again.", 400
        encrypted = token_cipher().encrypt(credentials.to_json().encode("utf-8")).decode("ascii")
        ensure_youtube_table()
        with db_connection() as conn:
            conn.execute("""
                INSERT INTO youtube_oauth_tokens (account_key, encrypted_credentials)
                VALUES (%s, %s)
                ON CONFLICT (account_key) DO UPDATE
                SET encrypted_credentials = EXCLUDED.encrypted_credentials,
                    connected_at = NOW()
            """, ("owner", encrypted))
        return redirect("https://top-notch-music-ai.onrender.com/?youtube=connected")
    except (InvalidToken, Exception):
        app.logger.exception("YouTube OAuth callback failed")
        return "YouTube authorization could not be saved securely. Please try again later.", 500

@app.post("/api/music/generate")
def generate_music():
    api_key = os.getenv("ELEVENLABS_API_KEY")
    if not api_key:
        return jsonify({"error": "Music provider key is not configured on the server yet."}), 503

    data = request.get_json(silent=True) or {}
    prompt = str(data.get("prompt", "")).strip()
    if not prompt or len(prompt) > 4100:
        return jsonify({"error": "Enter a music prompt between 1 and 4100 characters."}), 400

    try:
        length_ms = int(data.get("music_length_ms", 60000))
    except (TypeError, ValueError):
        return jsonify({"error": "Song length must be a valid number of milliseconds."}), 400

    payload = {
        "model_id": "music_v2_5",
        "prompt": prompt,
        "music_length_ms": length_ms,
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
