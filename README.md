# Twitch live stream quality API

This app uses Streamlink to inspect **live Twitch channel streams**. It has one API path, `/download`; the root URL is a small browser UI. It does not handle clips or past VODs.

- Browser UI: open the service root URL, enter `https://www.twitch.tv/channelname`, and select **Find live qualities**.
- Direct address-bar/API: `https://YOUR-SERVICE.onrender.com/download?url=https%3A%2F%2Fwww.twitch.tv%2FCHANNELNAME`
- JSON POST: `POST /download` with `{"url":"https://www.twitch.tv/channelname"}`.

The response lists quality names and temporary HLS stream URLs. Those are live stream links, not permanent files, and may require returned request headers or a compatible player. A channel must be live. Some streams or higher-quality codecs may require Twitch authentication; the current version checks publicly accessible streams.

## Deploy on Render
Render deploys from a Git repository, not a ZIP directly. Replace the project files in your GitHub repository with these updated files, commit, and wait for Render to redeploy. The included `render.yaml` uses the free plan; free services may sleep while idle.
