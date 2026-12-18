# Automatic Twitch, Kick, and TikTok JSON scraper

A single endpoint auto-detects the platform from the submitted URL and returns JSON. No separate platform-specific API endpoints and no third-party extraction API service are used. Streamlink handles HLS live streams for Twitch and Kick; yt-dlp's TikTok extractor resolves TikTok post/live media links without downloading files.

## One endpoint
- `GET /download?url=ENCODED_URL`
- `POST /download` with `{"url":"https://..."}`

Supported sources:
- Twitch live channel URLs, e.g. `https://www.twitch.tv/channel`
- Kick live channel URLs, e.g. `https://kick.com/channel`
- TikTok post URLs (`/@user/video/...`), live channel URLs (`/@user/live`), and TikTok short share links

Twitch and Kick return available HLS quality URLs and request headers. TikTok returns available media URLs, formats, headers, and (where required) short-lived cookies. TikTok public posts are supported, not only live streams. Profile-only URLs/photo carousels may not expose playable media. URLs and access tokens can expire; downstream clients may need the returned headers/cookies.

The root `/` serves the browser UI and is not an API endpoint. The UI submits all source URLs to `/download`, and the server detects the platform automatically.

## Deploy
Use this combined folder as the project in the Git repository connected to Render. Render deploys from Git, not directly from a ZIP. The Dockerfile installs Streamlink and yt-dlp.
