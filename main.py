import json
import subprocess
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, HttpUrl

# One API path: /download. The root URL is a small browser UI for that endpoint.
app = FastAPI(title="Twitch Live Stream API", version="2.0.0", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Content-Type"])
ALLOWED_HOSTS = {"twitch.tv", "www.twitch.tv", "m.twitch.tv"}


class LookupRequest(BaseModel):
    url: HttpUrl


def validate_twitch_url(url: str) -> None:
    parsed = urlparse(url)
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in ALLOWED_HOSTS or len(parts) != 1:
        raise HTTPException(400, "Enter a Twitch live channel URL, for example https://www.twitch.tv/channelname")


def get_streams(url: str) -> dict:
    validate_twitch_url(url)
    command = [
        "streamlink", "--json",
        "--twitch-supported-codecs=h264,h265,av1",
        url,
    ]
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=45)
        payload = json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Twitch stream lookup timed out")
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "Streamlink could not find an available live stream")[-1200:]
        raise HTTPException(502, detail)
    except json.JSONDecodeError as exc:
        raise HTTPException(502, "Streamlink returned invalid JSON") from exc

    streams = payload.get("streams") or {}
    if not streams:
        raise HTTPException(404, "No live stream is currently available for this channel")
    qualities = []
    for name, stream in streams.items():
        qualities.append({
            "quality": name,
            "type": stream.get("type"),
            "url": stream.get("url"),
            "headers": stream.get("headers") or {},
        })
    return {
        "platform": "twitch",
        "channel": (payload.get("metadata") or {}).get("author"),
        "title": (payload.get("metadata") or {}).get("title"),
        "category": (payload.get("metadata") or {}).get("category"),
        "qualities": qualities,
        "note": "These are temporary live HLS stream URLs; they expire and may require the returned request headers or a compatible player.",
    }


@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE


@app.get("/download")
def download_get(url: HttpUrl):
    return get_streams(str(url))


@app.post("/download")
def download_post(body: LookupRequest):
    return get_streams(str(body.url))


PAGE = r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Twitch live stream qualities</title><style>
*{box-sizing:border-box}body{margin:0;background:#0b1020;color:#f5f7ff;font:15px/1.5 system-ui,sans-serif}.wrap{max-width:900px;margin:auto;padding:38px 18px}h1{font-size:clamp(30px,5vw,46px);margin:8px 0}.muted{color:#a8b3ca}.card{background:#121a2d;border:1px solid #293650;border-radius:16px;padding:20px;margin:18px 0}label{display:block;font-weight:700;margin:12px 0 6px}input{width:100%;padding:12px;border:1px solid #35435f;border-radius:9px;background:#0b1223;color:white;font:inherit}button{border:0;border-radius:9px;padding:12px 18px;background:#a970ff;color:#10081c;font-weight:800;cursor:pointer}button:disabled{opacity:.5}.status{white-space:pre-wrap;color:#70dfd1;margin-top:12px}.warn{font-size:13px;color:#efd5a4}.scroll{overflow:auto;border:1px solid #293650;border-radius:10px}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:11px;border-bottom:1px solid #293650}th{color:#a8b3ca}a{color:#c6a5ff}.small{font-size:12px;color:#a8b3ca}[hidden]{display:none!important}
</style></head><body><main class="wrap"><div class="muted">ONE API ENDPOINT: /download</div><h1>Twitch live stream qualities</h1><p class="muted">Enter a live Twitch channel URL to inspect its available stream qualities.</p><section class="card"><form id="form"><label for="url">Twitch channel URL</label><input id="url" type="url" placeholder="https://www.twitch.tv/channelname" required><button id="go">Find live qualities</button><div class="status" id="status"></div></form></section><section class="card" id="results" hidden><h2 id="title"></h2><div id="category" class="small"></div><div id="table"></div><p class="warn" id="note"></p></section></main><script>
const $=s=>document.querySelector(s);function esc(x){return String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}$('#form').addEventListener('submit',async e=>{e.preventDefault();$('#go').disabled=true;$('#status').textContent='Checking live stream…';$('#results').hidden=true;try{const r=await fetch('/download?url='+encodeURIComponent($('#url').value));const d=await r.json();if(!r.ok)throw Error(d.detail||'Lookup failed');$('#title').textContent=d.title||d.channel||'Live stream';$('#category').textContent=[d.channel,d.category].filter(Boolean).join(' · ');let html='<div class="scroll"><table><thead><tr><th>Quality</th><th>Type</th><th>Stream link</th></tr></thead><tbody>';for(const q of d.qualities||[])html+='<tr><td>'+esc(q.quality)+'</td><td>'+esc(q.type||'HLS')+'</td><td>'+(q.url?'<a href="'+esc(q.url)+'" target="_blank" rel="noopener">Open stream</a>':'—')+'</td></tr>';$('#table').innerHTML=html+'</tbody></table></div>';$('#note').textContent=d.note||'';$('#results').hidden=false;$('#status').textContent='Live qualities found.'}catch(err){$('#status').textContent='Error: '+err.message}finally{$('#go').disabled=false}});
</script></body></html>'''
