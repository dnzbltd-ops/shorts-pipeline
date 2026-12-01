"""Sync the local backlog to YouTube: upload only what isn't already on the channel."""
import json
import re
import sys
from pathlib import Path

from upload import YouTubeUploader

HERE = Path(__file__).resolve().parent


def norm(title):
    return re.sub(r"[^a-z0-9]+", "", title.lower())


def main():
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    uploader = YouTubeUploader(HERE / "secrets")
    tags = cfg["channel"].get("tags", [])

    print("Listing existing uploads...")
    existing = uploader.list_uploads()
    existing_titles = [(norm(v["title"]), v) for v in existing]
    print(f"Found {len(existing)} video(s) already on the channel.")

    uploaded = 0
    already = 0
    for meta_path in sorted((HERE / cfg["output_dir"]).glob("*/meta.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        final = meta_path.parent / "final.mp4"
        if not final.exists():
            continue
        title = meta["title"].strip()
        hashtags = meta.get("hashtags") or tags

        if meta.get("uploaded"):
            already += 1
            continue

        # Already on the channel? Mark it and skip (prefix match: title + hashtags).
        nt = norm(title)
        match = None
        for existing_n, v in existing_titles:
            if existing_n.startswith(nt):
                match = v
                break
        if match:
            meta["uploaded"] = match
            meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
            already += 1
            continue

        full_title = title + " " + " ".join("#" + h for h in hashtags[:3])
        try:
            result = uploader.upload(
                final,
                full_title,
                meta.get("description", ""),
                tags=hashtags,
                privacy="public",
            )
            meta["uploaded"] = result
            meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
            uploaded += 1
            print(f"OK   {title} -> {result['url']}")
        except Exception as e:
            print(f"FAIL {title} -> {e}")

    print(f"\nUploaded {uploaded} new, {already} already on channel.")


if __name__ == "__main__":
    sys.exit(main())
