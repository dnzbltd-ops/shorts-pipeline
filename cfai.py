"""Cloudflare Workers AI client: token management, LLM, TTS, image generation."""
import base64
import datetime
import json
import subprocess
import time
from pathlib import Path

import requests

API_BASE = "https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}"


class CloudflareAI:
    def __init__(self, account_id, wrangler_config, models):
        self.account_id = account_id
        self.wrangler_config = Path(wrangler_config)
        self.models = models

    def _read_wrangler_token(self):
        token = None
        exp = None
        for line in self.wrangler_config.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("oauth_token"):
                token = line.split("=", 1)[1].strip().strip('"')
            elif line.startswith("expiration_time"):
                exp = line.split("=", 1)[1].strip().strip('"')
        return token, exp

    def _refresh_token(self):
        # `whoami` refreshes the OAuth token when it has expired. Run via the
        # shell so the .cmd shim executes correctly on Windows. A stale
        # CLOUDFLARE_API_TOKEN in the env stops the OAuth refresh, so strip it.
        import os
        env = {k: v for k, v in os.environ.items() if k != "CLOUDFLARE_API_TOKEN"}
        last_err = "no wrangler command found"
        for cmd in ("wrangler.cmd whoami", "npx.cmd wrangler whoami"):
            try:
                r = subprocess.run(cmd, shell=True, capture_output=True, timeout=240, env=env)
            except subprocess.TimeoutExpired:
                last_err = f"`{cmd}` timed out"
                continue
            if r.returncode == 0:
                return
            last_err = f"`{cmd}` exited {r.returncode}"
        raise RuntimeError(
            f"Could not refresh Cloudflare OAuth token ({last_err}). "
            "Run `wrangler login` (or `npx wrangler login`)."
        )

    def get_token(self):
        token, exp = self._read_wrangler_token()
        needs_refresh = not token
        if exp and not needs_refresh:
            try:
                t = datetime.datetime.fromisoformat(exp.replace("Z", "+00:00"))
                if datetime.datetime.now(datetime.timezone.utc) >= t - datetime.timedelta(minutes=5):
                    needs_refresh = True
            except ValueError:
                needs_refresh = True
        if needs_refresh:
            self._refresh_token()
            token, _ = self._read_wrangler_token()
        if not token:
            raise RuntimeError("No Cloudflare OAuth token found in wrangler config")
        return token

    def _run(self, model, payload, retries=4):
        token = self.get_token()
        for attempt in range(retries):
            resp = requests.post(
                API_BASE.format(acct=self.account_id, model=model),
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=payload,
                timeout=240,
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get("success"):
                    return data.get("result", {})
                raise RuntimeError(f"AI call failed: {json.dumps(data)[:500]}")
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"AI call failed ({resp.status_code}): {resp.text[:500]}")
        raise RuntimeError(f"AI call failed after {retries} retries")

    def llm(self, messages, max_tokens=900, temperature=0.7):
        result = self._run(
            self.models["llm"],
            {"messages": messages, "max_tokens": max_tokens, "temperature": temperature},
        )
        if "choices" in result:
            return result["choices"][0]["message"]["content"]
        return result.get("response", "")

    def tts(self, text, speaker="helios"):
        token = self.get_token()
        model = self.models["tts"]
        resp = requests.post(
            API_BASE.format(acct=self.account_id, model=model),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"text": text, "speaker": speaker},
            timeout=240,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"TTS failed ({resp.status_code}): {resp.text[:500]}")
        if (resp.headers.get("content-type") or "").startswith("audio/"):
            return resp.content
        result = resp.json().get("result", {})
        audio_b64 = result.get("audio")
        if not audio_b64:
            raise RuntimeError(f"TTS returned no audio: {list(result.keys())}")
        return base64.b64decode(audio_b64)

    def image(self, prompt):
        fallback = "abstract soft gradient background, calm muted colors, no text, no people"
        for p in (prompt, fallback):
            try:
                result = self._run(self.models["image"], {"prompt": p})
                img_b64 = result.get("image")
                if img_b64:
                    return base64.b64decode(img_b64)
            except RuntimeError:
                continue
        raise RuntimeError("Image generation failed even with fallback prompt")


def sniff_audio_ext(data: bytes) -> str:
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return ".wav"
    if data[:3] == b"ID3" or (data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        return ".mp3"
    if data[:4] == b"OggS":
        return ".ogg"
    if data[:4] == b"fLaC":
        return ".flac"
    return ".wav"


def sniff_image_ext(data: bytes) -> str:
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    return ".jpg"
