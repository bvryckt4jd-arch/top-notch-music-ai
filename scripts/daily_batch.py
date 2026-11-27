import json, os, re, time
from datetime import datetime, timezone
from pathlib import Path
import requests

API_URL = os.getenv("MUSIC_API_URL", "https://top-notch-music-ai-api.onrender.com/api/music/generate")
OUT = Path("daily-output")
OUT.mkdir(exist_ok=True)
IDEAS = [
("Afrobeats","Sunrise in Lagos","Joyful celebration of ambition, friendship and a new beginning, warm percussion and an original hook."),
("Amapiano","Golden Hour Drive","Instrumental with deep log drums, bright keys and a smooth late-afternoon groove."),
("Pop","Brighter Than Yesterday","Hopeful modern pop about overcoming setbacks with a memorable original chorus."),
("Hip-hop / Rap","Built From Nothing","Motivational hip-hop about discipline, patience and building a future."),
("R&B / Soul","When the City Sleeps","Emotional contemporary R&B about missing someone, intimate vocals and warm bass."),
("Gospel","Grace Found Me","Uplifting original gospel song about gratitude, faith and finding strength."),
("Dance / Electronic","Neon Skyline","Energetic electronic dance track with euphoric build and festival-ready rhythm."),
("Jazz","Blue Window","Relaxed jazz instrumental with piano, upright bass, brushed drums and saxophone."),
("Rock","Run Into the Light","Melodic rock anthem about courage and refusing to give up."),
("Lo-fi","Quiet Pages","Peaceful lo-fi instrumental for focus, mellow keys and soft drums."),
]
def safe_name(s):
    return re.sub(r"[^a-zA-Z0-9_-]+","-",s).strip("-").lower()
def main():
    manifest={"created_at":datetime.now(timezone.utc).isoformat(),"tracks":[]}
    for i,(genre,title,concept) in enumerate(IDEAS,1):
        prompt=f"Create a fully original {genre} song titled '{title}'. {concept} Do not imitate any existing artist, recording, melody or lyrics. Use original composition and lyrics."
        print(f"[{i}/10] Generating {title}",flush=True)
        try:
            r=requests.post(API_URL,json={"prompt":prompt,"music_length_ms":60000,"force_instrumental":genre in ("Amapiano","Jazz","Lo-fi","Dance / Electronic")},timeout=(30,360))
            if not r.ok:
                detail=r.text[:1200]
                manifest["tracks"].append({"title":title,"genre":genre,"status":"failed","http_status":r.status_code,"detail":detail})
                print(f"FAILED {title}: HTTP {r.status_code} {detail}",flush=True)
                continue
            audio=r.content
            if not audio: raise RuntimeError("Empty audio response")
            filename=f"{i:02d}-{safe_name(title)}.mp3"
            (OUT/filename).write_bytes(audio)
            manifest["tracks"].append({"title":title,"genre":genre,"status":"generated","file":filename,"bytes":len(audio),"provider_song_id":r.headers.get("X-Song-Id",""),"prompt":prompt})
            print(f"Saved {filename} ({len(audio)} bytes)",flush=True)
        except Exception as exc:
            manifest["tracks"].append({"title":title,"genre":genre,"status":"failed","detail":str(exc)[:1200]})
            print(f"FAILED {title}: {exc}",flush=True)
        time.sleep(2)
    (OUT/"manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf-8")
    count=sum(t["status"]=="generated" for t in manifest["tracks"])
    print(f"Batch finished: {count}/10 tracks generated.",flush=True)
    if count==0: raise SystemExit("No tracks generated; check API service and provider quota.")
if __name__=="__main__": main()
