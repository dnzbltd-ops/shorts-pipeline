"""YouTube upload via OAuth 2.0 (Desktop app, loopback flow)."""
import http.server
import json
import threading
import urllib.parse
import webbrowser
from pathlib import Path

import requests

TOKEN_URL = "https://oauth2.googleapis.com/token"
AUTH_URL = "https://accounts.google.com/o/oauth2/auth"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload "
    "https://www.googleapis.com/auth/youtube.readonly "
    "https://www.googleapis.com/auth/yt-analytics.readonly"
)


class YouTubeUploader:
    def __init__(self, secrets_dir):
        self.secrets_dir = Path(secrets_dir)
        self.client_secret_path = self.secrets_dir / "client_secret.json"
        self.token_path = self.secrets_dir / "token.json"

    def _load_client(self):
        if not self.client_secret_path.exists():
            raise FileNotFoundError(
                "Missing client_secret.json. Create a Google Cloud project, enable the "
                "YouTube Data API v3, create an OAuth client of type 'Desktop app', and "
                f"download the JSON to {self.client_secret_path}"
            )
        data = json.loads(self.client_secret_path.read_text())
        installed = data.get("installed", data.get("web", {}))
        return installed["client_id"], installed["client_secret"]

    def _save_token(self, tok):
        self.secrets_dir.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text(json.dumps(tok), encoding="utf-8")

    def authorize(self, port=8080):
        client_id, client_secret = self._load_client()
        redirect_uri = f"http://localhost:{port}"
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": SCOPES,
            "access_type": "offline",
            "prompt": "consent",
        }
        auth_url = f"{AUTH_URL}?{urllib.parse.urlencode(params)}"

        result = {}

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                q = urllib.parse.urlparse(self.path)
                qs = urllib.parse.parse_qs(q.query)
                if "code" in qs:
                    result["code"] = qs["code"][0]
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"Authorization complete. You can close this tab.")
                else:
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(b"Authorization failed. Close this tab and retry.")
                threading.Thread(target=self.server.shutdown).start()

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("localhost", port), Handler)
        print("\nIf your browser shows 'browser not secure' or did not open, paste this URL into Chrome/Edge/Waterfox:\n")
        print(auth_url)
        print()
        webbrowser.open(auth_url)
        server.serve_forever()

        code = result.get("code")
        if not code:
            raise RuntimeError("No authorization code captured")

        resp = requests.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=60,
        )
        resp.raise_for_status()
        tok = resp.json()
        if "refresh_token" not in tok:
            raise RuntimeError("No refresh_token returned. Set prompt=consent and re-authorize.")
        self._save_token(tok)
        return tok

    def _access_token(self):
        if not self.token_path.exists():
            raise RuntimeError("Not authorized. Run --authorize first.")
        tok = json.loads(self.token_path.read_text())
        client_id, client_secret = self._load_client()
        resp = requests.post(
            TOKEN_URL,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": tok["refresh_token"],
                "grant_type": "refresh_token",
            },
            timeout=60,
        )
        resp.raise_for_status()
        fresh = resp.json()
        fresh.setdefault("refresh_token", tok["refresh_token"])
        self._save_token(fresh)
        return fresh["access_token"]

    def list_uploads(self):
        """Return [{id, title}] for every video on the channel."""
        access_token = self._access_token()
        headers = {"Authorization": f"Bearer {access_token}"}
        r = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "contentDetails", "mine": "true"},
            headers=headers,
            timeout=60,
        )
        r.raise_for_status()
        items = r.json().get("items", [])
        if not items:
            return []
        playlist_id = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        videos = []
        page_token = None
        while True:
            params = {"part": "snippet", "playlistId": playlist_id, "maxResults": 50}
            if page_token:
                params["pageToken"] = page_token
            r = requests.get(
                "https://www.googleapis.com/youtube/v3/playlistItems",
                params=params,
                headers=headers,
                timeout=60,
            )
            r.raise_for_status()
            data = r.json()
            for item in data.get("items", []):
                videos.append({
                    "id": item["snippet"]["resourceId"]["videoId"],
                    "title": item["snippet"]["title"],
                })
            page_token = data.get("nextPageToken")
            if not page_token:
                break
        return videos

    def upload(self, video_path, title, description, tags=None, privacy="public",
               category_id="24", contains_synthetic_media=True):
        video_path = Path(video_path)
        access_token = self._access_token()
        metadata = {
            "snippet": {
                "title": title,
                "description": description,
                "tags": tags or [],
                "categoryId": category_id,
            },
            "status": {
                "privacyStatus": privacy,
                "selfDeclaredMadeForKids": False,
                "containsSyntheticMedia": contains_synthetic_media,
            },
        }
        files = {
            "metadata": (
                None,
                json.dumps(metadata),
                "application/json; charset=UTF-8",
            ),
            "mediaFile": (
                video_path.name,
                open(video_path, "rb"),
                "video/mp4",
            ),
        }
        resp = requests.post(
            UPLOAD_URL,
            params={"part": "snippet,status", "uploadType": "multipart"},
            headers={"Authorization": f"Bearer {access_token}"},
            files=files,
            timeout=600,
        )
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Upload failed ({resp.status_code}): {resp.text[:600]}")
        data = resp.json()
        return {
            "id": data.get("id"),
            "url": f"https://youtube.com/shorts/{data.get('id')}",
        }
