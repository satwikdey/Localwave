import yt_dlp
from pathlib import Path
import os

YOUTUBE_DIR = Path("youtube_downloads")
YOUTUBE_DIR.mkdir(exist_ok=True)

url = "https://youtu.be/I-QfPUz1es8?si=swBWcYqm8cZ1Jznh"

options = {
    "format": "bestaudio/best", # Best audio
    "outtmpl": str(YOUTUBE_DIR / "%(title).180B.%(ext)s"),
    "windowsfilenames": True,
    "trim_file_name": 180,
    "quiet": False,
    "no_warnings": False,
    "nocheckcertificate": True,
    "geo_bypass": True,
    "noplaylist": True,
    "retries": 10,
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    # Try to avoid HLS/DASH manifest to get direct links
    "extractor_args": {
        "youtube": {
            "player_client": ["web", "ios"],
            "skip": ["dash", "hls"]
        }
    }
}

try:
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
        print("\nDownload Success!")
        print(f"Title: {info.get('title')}")
        downloads = info.get("requested_downloads") or []
        for dl in downloads:
            print(f"File: {dl.get('filepath')}")
except Exception as e:
    print(f"\nDownload Failed: {e}")
