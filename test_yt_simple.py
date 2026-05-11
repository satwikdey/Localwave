import yt_dlp
from pathlib import Path

YOUTUBE_DIR = Path("youtube_downloads")
YOUTUBE_DIR.mkdir(exist_ok=True)

url = "https://youtu.be/I-QfPUz1es8?si=swBWcYqm8cZ1Jznh"

# Simple options
options = {
    "format": "bestaudio/best",
    "outtmpl": str(YOUTUBE_DIR / "%(title).180B.%(ext)s"),
    "quiet": False,
}

try:
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
        print("\nDownload Success!")
except Exception as e:
    print(f"\nDownload Failed: {e}")
