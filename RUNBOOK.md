# Shorts Pipeline — Runbook & Handoff

Automated, faceless YouTube Shorts generator: **trending topic → AI script → AI voiceover + images → rendered 9:16 vertical video → YouTube upload.**

This document packages the full process so it can be reproduced on another machine or driven by an agent harness. Everything below is copy-pasteable (Windows / PowerShell).

---

## 1. What it does

A single command turns a topic (or the day's trending searches) into a finished, uploaded Short:

1. **Topic** — Google Trends daily RSS (filtered to safe, explainable terms) with an evergreen fallback list.
2. **Script** — an LLM writes a 6-beat script (hook → facts → CTA) with an image prompt and hashtags per beat.
3. **Voiceover** — text-to-speech (calm, measured narrator) per beat.
4. **Images** — AI-generated image per beat (blur-fill + Ken Burns zoom for vertical).
5. **Render** — FFmpeg assembles 1080×1920 with burned word-timed captions.
6. **Upload** — YouTube Data API v3 (OAuth 2.0), with synthetic-media disclosure set.

---

## 2. Prerequisites

| Tool | Why | Install |
|---|---|---|
| Python 3.10+ | runtime | https://python.org |
| FFmpeg (full build) | render | `winget install Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements` |
| Node.js + wrangler | Cloudflare OAuth token refresh | `npm i -g wrangler` (or use `npx`) |
| `requests` (Python) | HTTP | `pip install -r requirements.txt` |

Windows-specific bits: `npx.cmd` for wrangler, `winget` for FFmpeg, `C:/Windows/Fonts` for caption fonts, Task Scheduler for automation.

---

## 3. Files

| File | Role |
|---|---|
| `pipeline.py` | CLI orchestrator (topic → script → TTS+images → render → upload) |
| `cfai.py` | Cloudflare Workers AI client: token refresh, `llm`, `tts`, `image` |
| `content.py` | trend discovery (Google Trends + fallback) + script generation |
| `render.py` | FFmpeg: blur-fill, Ken Burns, captions, voiceover (optional music bed + ducking) |
| `upload.py` | YouTube OAuth 2.0 (loopback flow) + `upload` + `list_uploads` |
| `upload_all.py` | sync local backlog → YouTube, de-duping against existing uploads |
| `config.json` | all settings (models, voice, video, trends, channel, music) |
| `install_task.ps1` | registers the daily Windows Scheduled Task |
| `requirements.txt` | `requests` |

`secrets/` (gitignored) holds `client_secret.json` and `token.json` — **never share these**.

---

## 4. Setup (one time)

### 4.1 Copy + deps

```powershell
# put the project folder somewhere, then:
cd shorts-pipeline
pip install -r requirements.txt
winget install Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
```

### 4.2 Cloudflare (Workers AI)

Log in once — the token auto-refreshes via `npx.cmd wrangler whoami`:

```powershell
npx wrangler login
```

Put **your** account ID in `config.json` (`account_id`). The default wrangler config path is auto-detected at `%APPDATA%\xdg.config\.wrangler\config\default.toml` — set `wrangler_config` if yours differs.

### 4.3 `config.json`

Copy `config.example.json` to `config.json`, then edit:

```jsonc
{
  "account_id": "YOUR_CLOUDFLARE_ACCOUNT_ID",
  "wrangler_config": "C:\\Users\\YOU\\AppData\\Roaming\\xdg.config\\.wrangler\\config\\default.toml",
  "models": {
    "llm": "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
    "tts": "@cf/deepgram/aura-1",
    "image": "@cf/black-forest-labs/flux-1-schnell"
  },
  "tts": { "speaker": "helios", "speed": 0.94 },
  "video": { "width": 1080, "height": 1920, "fps": 30 },
  "trends": { "geo": "US" },
  "channel": {
    "name": "",
    "title_suffix": " #shorts #facts #explained",
    "tags": ["shorts", "facts", "explained", "viral", "didyouknow"]
  },
  "music": { "tracks": [], "volume": 0.08, "lowpass": 5000, "duck": true, "fade_in": 1.0, "fade_out": 1.5 },
  "output_dir": "output"
}
```

Notes:
- `tts.speaker` options (Deepgram Aura): `angus`, `asteria`, `arcas`, `orion`, `orpheus`, `athena`, `luna`, `zeus`, `perseus`, `helios`, `hera`, `stella`.
- `tts.speed` slows the voiceover (1.0 = normal, 0.94 = calmer). Pitch-preserving.
- `music.tracks` is an empty list (voiceover-only). To add a background bed, list absolute paths to audio files; `volume`/`lowpass`/`duck` control the bed (sidechain ducks it under speech).
- `models.llm` can be swapped to a cheaper model (e.g. `@cf/meta/llama-3.1-8b-instruct`) to reduce neuron usage.

### 4.4 YouTube upload (optional, only if auto-uploading)

1. https://console.cloud.google.com → create a project.
2. Enable **YouTube Data API v3**.
3. OAuth consent screen → External → add your email as a test user.
4. Credentials → Create OAuth client ID → **Desktop app** → download JSON → save as `secrets/client_secret.json`.
5. Authorize once (opens browser):

```powershell
python pipeline.py --authorize
```

This stores a refresh token at `secrets/token.json`; uploads then work headlessly.

**Quota:** each upload costs ~1600 of the default 10,000 daily units → ~6/day. Request a quota increase for higher volume.

---

## 5. Usage

```powershell
cd shorts-pipeline

# one short from a trending topic (render only, no upload)
python pipeline.py

# specific topic
python pipeline.py --topic "How does GPS work without internet"

# generate + upload
python pipeline.py --upload

# upload every local render not yet on the channel (de-dupes by title)
python upload_all.py

# one-time YouTube authorization
python pipeline.py --authorize
```

Output lands in `output/<timestamp>-<slug>/` with `final.mp4` and `meta.json` (script, title, hashtags, description, upload record).

---

## 6. How each stage works

- **Token refresh** (`cfai.get_token`): reads the wrangler OAuth token; if within 5 min of expiry, runs `npx.cmd wrangler whoami` to refresh, then re-reads.
- **LLM** (`cfai.llm`): chat-format request, returns `choices[0].message.content`. Used for script + hashtags.
- **TTS** (`cfai.tts`): `@cf/deepgram/aura-1` returns raw MP3 bytes (not base64 JSON) — handled by sniffing the `content-type`. `melotts` (deprecated) returns base64 JSON.
- **Image** (`cfai.image`): `flux-1-schnell` returns base64 JPEG (square). On a moderation/NSFW false-positive or failure, it retries with a safe fallback prompt.
- **Render** (`render.py`): per-beat TTS normalized to 44.1 kHz mono (with optional `atempo` slowdown), duration probed, image → blur-fill + Ken Burns segment per beat, segments/audio concatenated, word-timed captions burned via an ASS subtitle file (Arial Black, `fontsdir=C:/Windows/Fonts`).
- **Music bed** (`render.py`, off by default): low-pass + low volume + sidechain ducking under the voiceover.
- **Upload** (`upload.py`): multipart `videos.insert`, sets `status.containsSyntheticMedia=true` and `selfDeclaredMadeForKids=false`.

---

## 7. Scheduling (daily)

```powershell
powershell -ExecutionPolicy Bypass -File install_task.ps1          # register daily 9 AM task
powershell -ExecutionPolicy Bypass -File install_task.ps1 -Uninstall
```

The task runs `python pipeline.py --upload` (generates a trending short and uploads; records `uploaded` in `meta.json`).

---

## 8. Gotchas

- **Free tier cap:** Cloudflare Workers AI free tier = 10,000 neurons/day. A burst of videos exhausts it (HTTP 429 "daily free allocation"). Upgrade to Workers Paid (~$5/mo) for a far larger allocation.
- **Image safety flags:** `flux-1-schnell` occasionally false-positives on prompts (e.g. "octopus suckers") — the fallback prompt handles it.
- **flux is square-only:** the pipeline uses blur-fill (blurred background + centered image) for 9:16.
- **Caption path quoting:** the ASS filename must use forward slashes and `\:`-escaped colons (handled in `render.py`).
- **De-dupe:** `upload_all.py` matches by normalized title prefix; keep titles unique.
- **Synthetic-media disclosure:** set to `true` on every upload — required for AI-voiced/AI-image content to stay monetization-safe.

---

## 9. Sending to someone else

Zip the project **excluding** `output/`, `secrets/`, `__pycache__/`, and any `*.mp4`/`*.wav`. The recipient must do 4.2–4.4 with **their own** Cloudflare and Google accounts.
