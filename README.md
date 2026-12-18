# Twitch + TikTok JSON URL scraper

This Render app preserves Twitch live stream lookup and adds a separate TikTok scraper. It returns JSON and does not download media files.

## Endpoints
- `GET /download?url=https%3A%2F%2Fwww.twitch.tv%2FCHANNEL` — Twitch live stream quality URLs (Streamlink).
- `POST /download` with `{"url":"https://www.twitch.tv/CHANNEL"}` — Twitch JSON lookup.
- `GET /tiktok/download?url=https%3A%2F%2Fwww.tiktok.com%2F%40USER%2Fvideo%2FVIDEO_ID` — TikTok post media URLs and metadata.
- `POST /tiktok/download` with `{"url":"https://www.tiktok.com/@USER/video/VIDEO_ID"}` — TikTok JSON lookup.
- `/` — existing browser UI, now with a platform selector.

TikTok accepts public video/post URLs, `/live` channel URLs, and TikTok short share links. Public videos are not limited to live streams. Profile-only URLs and photo carousel posts may not provide playable media URLs. The scraper uses the yt-dlp TikTok extractor to inspect TikTok pages and resolve media links; it does not call a third-party extraction API or download the media. As with any page scraper, TikTok can change page behavior or block server requests. Returned media URLs are temporary and may expire.

## Deploy
Replace the project files in the connected Git repository and let Render redeploy. The Dockerfile installs Streamlink (Twitch) and yt-dlp (TikTok) from Python packages. Render deploys from Git, not directly from a ZIP.
