# Shorts Pipeline

Fully automated faceless YouTube Shorts generator: trending topic -> AI script -> AI voiceover + images -> rendered 9:16 video -> (optional) YouTube upload.

> **Want this run for you instead?** I build and operate these channels end to end — niche and
> format selection, install, publishing, and a monthly review. Done-for-you setup and managed
> service at [tstech.nz](https://tstech.nz).

## Stack
- **Content:** Cloudflare Workers AI (`llama-3.3-70b` for scripts, `melotts` TTS, `flux-1-schnell` images) — free tier, no extra API keys.
- **Render:** FFmpeg (local) — 1080x1920, blur-fill AI images + Ken Burns zoom + word-timed burned captions.
- **Trends:** Google Trends daily RSS (filtered) with evergreen fallback.
- **Upload:** YouTube Data API v3 via OAuth 2.0.

## Requirements
- Python 3.10+, `requests` (`pip install -r requirements.txt`)
- FFmpeg on PATH (or auto-detected from WinGet)
- Cloudflare account logged in via `wrangler` (already done — token auto-refreshes)

## Usage

```powershell
cd shorts-pipeline

# Generate + render one short from a trending topic (no upload)
python pipeline.py

# Generate for a specific topic
python pipeline.py --topic "How does GPS work without internet"

# Generate + upload to YouTube (requires --authorize first)
python pipeline.py --upload

# One-time YouTube authorization (opens browser)
python pipeline.py --authorize
```

Output goes to `output/<timestamp>-<slug>/` with `final.mp4` and `meta.json`.

## YouTube upload setup (one-time, ~10 min)

1. Go to https://console.cloud.google.com
2. Create a project (e.g. "shorts-pipeline").
3. Enable the **YouTube Data API v3** (APIs & Services -> Library).
4. **OAuth consent screen:** choose External, add your email as a test user.
5. **Credentials -> Create Credentials -> OAuth client ID -> Application type "Desktop app".**
6. Download the JSON and save it as `secrets/client_secret.json` (gitignored).
7. Run `python pipeline.py --authorize` and approve in the browser.

That stores a refresh token in `secrets/token.json`. Uploads then work headlessly forever.

**Quota note:** each `videos.insert` costs ~1600 of the default 10,000 daily quota units, so ~6 uploads/day. Request a quota increase or use `--privacy private` while testing.

## Automation

Scheduled via Windows Task Scheduler — see `install_task.ps1`. It runs the pipeline daily and uploads if authorized.

## Config

Edit `config.json` for: TTS language, video size/fps, channel title suffix, tags, trends geo.

## License

MIT — see [LICENSE](LICENSE). Free to use, modify and redistribute, including commercially, as long as the copyright notice is kept.
