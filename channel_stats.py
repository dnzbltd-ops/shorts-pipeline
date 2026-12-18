"""Fetch YouTube view stats for the channel and rank by views."""
from pathlib import Path

import requests

from upload import YouTubeUploader

HERE = Path(__file__).resolve().parent


def main():
    up = YouTubeUploader(HERE / "secrets")
    vids = up.list_uploads()
    if not vids:
        print("No uploads found.")
        return
    token = up._access_token()
    ids = [v["id"] for v in vids]
    stats = []
    for i in range(0, len(ids), 50):
        r = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "statistics,snippet", "id": ",".join(ids[i:i + 50])},
            headers={"Authorization": f"Bearer {token}"},
            timeout=60,
        )
        r.raise_for_status()
        for item in r.json().get("items", []):
            s = item.get("statistics", {})
            stats.append({
                "title": item["snippet"]["title"],
                "id": item["id"],
                "views": int(s.get("viewCount", 0)),
                "likes": int(s.get("likeCount", 0)),
                "comments": int(s.get("commentCount", 0)),
                "published": item["snippet"].get("publishedAt", "")[:10],
            })
    stats.sort(key=lambda x: x["views"], reverse=True)
    total = sum(x["views"] for x in stats)
    print(f"Channel: {len(stats)} videos, {total} total views\n")
    print(f"{'VIEWS':>7} {'LIKES':>5} {'CMT':>4}  {'PUBLISHED':<11} TITLE")
    for s in stats:
        eng = (s["likes"] + s["comments"]) / s["views"] * 100 if s["views"] else 0
        print(f"{s['views']:>7} {s['likes']:>5} {s['comments']:>4}  {s['published']:<11} {s['title'][:52]:<52} {eng:4.1f}%")


if __name__ == "__main__":
    main()
