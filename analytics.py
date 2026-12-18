"""Fetch YouTube Analytics (watch time, retention) for the channel's videos."""
import datetime
from pathlib import Path

import requests

from upload import YouTubeUploader

HERE = Path(__file__).resolve().parent
ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"


def main():
    up = YouTubeUploader(HERE / "secrets")
    token = up._access_token()
    headers = {"Authorization": f"Bearer {token}"}

    end = datetime.date.today()
    start = end - datetime.timedelta(days=90)

    params = {
        "ids": "channel==MINE",
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "metrics": "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage",
        "dimensions": "video",
        "sort": "-views",
        "maxResults": 200,
    }
    r = requests.get(ANALYTICS_URL, params=params, headers=headers, timeout=60)
    if r.status_code != 200:
        print(f"Analytics API error ({r.status_code}): {r.text[:800]}")
        return

    data = r.json()
    cols = [h["name"] for h in data.get("columnHeaders", [])]
    rows = data.get("rows", [])
    vids = up.list_uploads()
    titles = {v["id"]: v["title"] for v in vids}

    print(f"{'VIEWS':>6} {'MIN':>7} {'AVG_S':>6} {'RET%':>6}  TITLE")
    for row in rows:
        d = dict(zip(cols, row))
        vid = row[0]
        title = titles.get(vid, vid)[:48]
        print(
            f"{int(d.get('views', 0)):>6} "
            f"{float(d.get('estimatedMinutesWatched', 0)):>7.1f} "
            f"{float(d.get('averageViewDuration', 0)):>6.1f} "
            f"{float(d.get('averageViewPercentage', 0)):>5.1f}%  {title}"
        )


if __name__ == "__main__":
    main()
