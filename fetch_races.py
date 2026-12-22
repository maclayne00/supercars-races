#!/usr/bin/env python3
"""Fetch full-race videos from the Supercars YouTube channel -> races.json

Usage:
    export YT_API_KEY=your_key      # free key from Google Cloud (YouTube Data API v3)
    python3 fetch_races.py

No third-party packages needed.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

API_KEY = os.environ.get("YT_API_KEY")
HANDLE = "@supercars"

# --- Tweak these after looking at how the channel names its uploads -----------
MIN_MINUTES = 15  # safety net: drops clips and shorts that reuse the title
INCLUDE = re.compile(r"full race", re.I)
EXCLUDE = re.compile(
    r"highlights|qualifying|practice|shootout|preview|top \d+|best of|onboard|shorts",
    re.I,
)
# -------------------------------------------------------------------------------

API = "https://www.googleapis.com/youtube/v3/"


def api(endpoint, **params):
    params["key"] = API_KEY
    url = API + endpoint + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url) as resp:
        return json.load(resp)


def duration_minutes(iso):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
    h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return h * 60 + mi + s / 60


def uploads_playlist_id():
    data = api("channels", part="contentDetails", forHandle=HANDLE)
    return data["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]


def all_video_ids(playlist_id):
    ids, token = [], None
    while True:
        params = dict(part="contentDetails", playlistId=playlist_id, maxResults=50)
        if token:
            params["pageToken"] = token
        data = api("playlistItems", **params)
        ids += [i["contentDetails"]["videoId"] for i in data["items"]]
        token = data.get("nextPageToken")
        if not token:
            return ids


def main():
    if not API_KEY:
        sys.exit("Set the YT_API_KEY environment variable first.")

    ids = all_video_ids(uploads_playlist_id())
    print(f"Found {len(ids)} uploads, filtering...")

    races = []
    for i in range(0, len(ids), 50):
        chunk = ids[i : i + 50]
        data = api("videos", part="snippet,contentDetails,status", id=",".join(chunk))
        for v in data["items"]:
            title = v["snippet"]["title"]
            if not INCLUDE.search(title) or EXCLUDE.search(title):
                continue
            minutes = duration_minutes(v["contentDetails"]["duration"])
            if minutes < MIN_MINUTES:
                continue
            published = v["snippet"]["publishedAt"]
            # Prefer the season in the title; replays can be uploaded years later
            m = re.search(r"\b(19\d\d|20\d\d)\b", title)
            year = int(m.group(1)) if m else int(published[:4])
            races.append(
                {
                    "id": v["id"],
                    "title": title,
                    "year": year,
                    "published": published,
                    "duration": round(minutes * 60),
                    "embeddable": v["status"].get("embeddable", True),
                }
            )

    races.sort(key=lambda r: r["published"], reverse=True)
    out = {"updated": datetime.now(timezone.utc).isoformat(), "races": races}
    with open("races.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(races)} races to races.json")


if __name__ == "__main__":
    main()
