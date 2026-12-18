import json
import subprocess
from urllib.parse import urlparse

import yt_dlp
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, HttpUrl

# Twitch and TikTok have separate JSON endpoints. The root is a browser UI only.
app = FastAPI(title="Twitch and TikTok URL Scraper", version="3.0.0", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Content-Type"])
TWITCH_HOSTS = {"twitch.tv", "www.twitch.tv", "m.twitch.tv"}
KICK_HOSTS = {"kick.com", "www.kick.com"}
TIKTOK_HOSTS = {"tiktok.com", "www.tiktok.com", "m.tiktok.com", "vm.tiktok.com", "vt.tiktok.com"}


class LookupRequest(BaseModel):
    url: HttpUrl


def validate_twitch_url(url: str) -> None:
    parsed = urlparse(url)
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in TWITCH_HOSTS or len(parts) != 1:
        raise HTTPException(400, "Enter a Twitch live channel URL, for example https://www.twitch.tv/channelname")


def get_live_streams(url: str, platform: str) -> dict:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.scheme != "https":
        raise HTTPException(400, "Use an https:// platform URL")
    if platform == "twitch":
        if host not in TWITCH_HOSTS or len(parts) != 1:
            raise HTTPException(400, "Enter a Twitch live channel URL")
    elif platform == "kick":
        if host not in KICK_HOSTS or not parts or parts[0] in {"video", "categories", "directory"}:
            raise HTTPException(400, "Enter a Kick live channel URL, for example https://kick.com/channel")
    command = ["streamlink", "--json", "--stream-types=hls"]
    if platform == "twitch":
        command.append("--twitch-supported-codecs=h264,h265,av1")
    command.append(url)
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=45)
        payload = json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, f"{platform.title()} stream lookup timed out")
    except subprocess.CalledProcessError as exc:
        raise HTTPException(502, (exc.stderr or f"Streamlink could not find an available {platform.title()} live stream")[-1200:])
    except json.JSONDecodeError as exc:
        raise HTTPException(502, "Streamlink returned invalid JSON") from exc
    streams = payload.get("streams") or {}
    if not streams:
        raise HTTPException(404, f"No live HLS stream is currently available for this {platform.title()} channel")
    return {
        "platform": platform,
        "channel": (payload.get("metadata") or {}).get("author"),
        "title": (payload.get("metadata") or {}).get("title"),
        "category": (payload.get("metadata") or {}).get("category"),
        "qualities": [{"quality": name, "type": stream.get("type"), "url": stream.get("url"), "headers": stream.get("headers") or {}} for name, stream in streams.items()],
        "note": "Temporary HLS live stream URLs; they expire and may require the included request headers.",
    }


def validate_tiktok_url(url: str) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in TIKTOK_HOSTS:
        raise HTTPException(400, "Enter a TikTok video, live, or share URL")
    # Reject profile pages: require a video/live route, except short-share URLs which redirect to one.
    if host not in {"vm.tiktok.com", "vt.tiktok.com"} and not any(x in parsed.path for x in ("/video/", "/live")):
        raise HTTPException(400, "Use a TikTok post URL (/video/...) or live channel URL (/live)")


def get_tiktok_data(url: str) -> dict:
    validate_tiktok_url(url)
    # Extract only; no media is downloaded and no third-party extraction API is called.
    options = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True, "socket_timeout": 25}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        message = str(exc).strip() or "TikTok extraction failed"
        raise HTTPException(502, message[-1200:])
    if not info:
        raise HTTPException(404, "No TikTok media was returned")
    formats = info.get("formats") or []
    media = []
    seen = set()
    for item in formats:
        media_url = item.get("url")
        if not media_url or media_url in seen:
            continue
        seen.add(media_url)
        media.append({
            "format_id": item.get("format_id"),
            "quality": item.get("format_note") or item.get("resolution") or item.get("format_id"),
            "ext": item.get("ext"),
            "width": item.get("width"),
            "height": item.get("height"),
            "protocol": item.get("protocol"),
            "vcodec": item.get("vcodec"),
            "acodec": item.get("acodec"),
            "url": media_url,
            "headers": item.get("http_headers") or info.get("http_headers") or {},
            # TikTok video formats may require the short-lived cookies captured during page extraction.
            "cookies": item.get("cookies") or info.get("cookies"),
        })
    if not media and info.get("url"):
        media.append({"format_id": info.get("format_id"), "ext": info.get("ext"), "url": info["url"], "headers": info.get("http_headers") or {}})
    if not media:
        raise HTTPException(404, "No playable media URLs were found. The post may be a photo carousel, private, unavailable, or blocked.")
    return {
        "platform": "tiktok",
        "id": info.get("id"),
        "title": info.get("title"),
        "uploader": info.get("uploader") or info.get("channel"),
        "uploader_url": info.get("uploader_url"),
        "duration": info.get("duration"),
        "thumbnail": info.get("thumbnail"),
        "live_status": info.get("live_status"),
        "media": media,
        "note": "Media URLs are temporary and may expire. Results depend on public availability and TikTok access from the server.",
    }


@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE


def scrape_url(url: str) -> dict:
    host = (urlparse(url).hostname or "").lower()
    if host in TWITCH_HOSTS:
        return get_live_streams(url, "twitch")
    if host in KICK_HOSTS:
        return get_live_streams(url, "kick")
    if host in TIKTOK_HOSTS:
        return get_tiktok_data(url)
    raise HTTPException(400, "Supported platforms: Twitch, Kick, and TikTok")


@app.get("/download")
def download_get(url: HttpUrl):
    return scrape_url(str(url))


@app.post("/download")
def download_post(body: LookupRequest):
    return scrape_url(str(body.url))


PAGE = r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Stream URL scraper</title><style>
*{box-sizing:border-box}body{margin:0;background:#0b1020;color:#f5f7ff;font:15px/1.5 system-ui,sans-serif}.wrap{max-width:900px;margin:auto;padding:38px 18px}h1{font-size:clamp(30px,5vw,46px);margin:8px 0}.muted{color:#a8b3ca}.card{background:#121a2d;border:1px solid #293650;border-radius:16px;padding:20px;margin:18px 0}label{display:block;font-weight:700;margin:12px 0 6px}input{width:100%;padding:12px;border:1px solid #35435f;border-radius:9px;background:#0b1223;color:white;font:inherit}button{border:0;border-radius:9px;padding:12px 18px;background:#a970ff;color:#10081c;font-weight:800;cursor:pointer}button:disabled{opacity:.5}.status{white-space:pre-wrap;color:#70dfd1;margin-top:12px}.warn{font-size:13px;color:#efd5a4}.scroll{overflow:auto;border:1px solid #293650;border-radius:10px}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:11px;border-bottom:1px solid #293650}th{color:#a8b3ca}a{color:#c6a5ff}.small{font-size:12px;color:#a8b3ca}[hidden]{display:none!important}
</style></head><body><main class="wrap"><div class="muted">ONE JSON ENDPOINT: /download</div><h1>Video URL scraper</h1><p class="muted">Paste a Twitch, Kick, or TikTok URL. The server detects the platform automatically.</p><section class="card"><form id="form"><label for="url">Video or channel URL</label><input id="url" type="url" placeholder="https://kick.com/channel or a TikTok post URL" required><p><button id="go">Find media URLs</button></p><div class="status" id="status"></div></form></section><section class="card" id="results" hidden><h2 id="title"></h2><div id="details" class="small"></div><div id="table"></div><p class="warn" id="note"></p></section></main><script>
const $=s=>document.querySelector(s);function esc(x){return String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}$('#form').addEventListener('submit',async e=>{e.preventDefault();$('#go').disabled=true;$('#status').textContent='Detecting platform and scraping…';$('#results').hidden=true;try{const r=await fetch('/download?url='+encodeURIComponent($('#url').value));const d=await r.json();if(!r.ok)throw Error(d.detail||'Lookup failed');$('#title').textContent=d.title||d.channel||d.uploader||'Media';$('#details').textContent=[d.platform,d.category,d.duration?`${d.duration}s`:null].filter(Boolean).join(' · ');const items=d.platform==='tiktok'?(d.media||[]):(d.qualities||[]);let html='<div class="scroll"><table><thead><tr><th>Quality</th><th>Format</th><th>URL</th></tr></thead><tbody>';for(const x of items){const quality=x.quality||x.resolution||x.format_id||'stream';html+='<tr><td>'+esc(quality)+'</td><td>'+esc(x.ext||x.type||x.protocol||'')+'</td><td>'+(x.url?'<a href="'+esc(x.url)+'" target="_blank" rel="noopener">Open link</a>':'—')+'</td></tr>'}$('#table').innerHTML=html+'</tbody></table></div>';$('#note').textContent=d.note||'';$('#results').hidden=false;$('#status').textContent='URLs found.'}catch(err){$('#status').textContent='Error: '+err.message}finally{$('#go').disabled=false}});
</script></body></html>'''
