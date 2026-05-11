# 🌊 Localwave: Offline Music Studio

> **Your Music, Your Way. No Subs. No Ads. Just Pure Sound.**

Localwave is a premium, high-performance offline music management system and player designed for audiophiles who want to own their library. With a stunning glassmorphic UI, lightning-fast search, and a robust YouTube-to-MP3 import engine, it’s the ultimate studio for your local tracks.

---

## ✨ Features

- **💎 Elite UI/UX**: A state-of-the-art dark interface with dynamic blur effects, smooth animations, and a focus on visual excellence.
- **📥 YouTube Power-Import**: Seamlessly convert YouTube links to high-quality 192kbps MP3s. No external websites, no sketchy ads.
- **🏷️ Smart Tagging**: Built-in metadata editor and AI-assisted tagging to keep your library organized by Artist, Album, Genre, and more.
- **🎧 Pro Player Controls**: Precision speed control (0.75x - 2x), volume normalization, shuffle/repeat, and instant-play library browsing.
- **📁 Automated Organization**: Intelligent library scanning and file management—never lose a track again.
- **🌙 True Offline Experience**: Runs entirely on your local machine. Privacy first, always.

---

## 🚀 Installation & Setup

### Prerequisites

- **Python 3.10+**
- **FFmpeg**: (Automatically handled by the app via `static-ffmpeg` if not found in PATH)

### Quick Start

1. **Clone the Repository**
   ```bash
   git clone https://github.com/yourusername/localwave.git
   cd localwave
   ```

2. **Set up Virtual Environment**
   ```bash
   python -m venv venv
   # Windows
   .\venv\Scripts\activate
   # Linux/macOS
   source venv/bin/activate
   ```

3. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Launch the Studio**
   ```bash
   python main.py
   ```
   *The application will be available at `http://127.0.0.1:8000`*

---

## 🎵 Managing YouTube Imports

Localwave includes a specialized engine to help you build your library from the web reliably.

### How to Import:
1. Open the **Tools** panel in the right sidebar.
2. Click **📥 YouTube Import**.
3. Paste any YouTube URL and click **Analyze** to check the metadata.
4. Hit **Download MP3**. 
   - The app will fetch the best audio stream, solve signature challenges (via `quickjs`), and convert it to a clean `.mp3`.
   - Once finished, the track automatically appears in your library under the "YouTube Imports" album.

### Pro-Tips for Downloads:
- **Accuracy**: After downloading, use the **Edit Tags** tool to add high-res artist info or correct titles.
- **Performance**: We use a manual FFmpeg pipeline (MP4/WebM -> MP3) to ensure maximum compatibility across all devices.
- **Reliability**: If a download fails, ensure you have an active internet connection. The app uses `quickjs` to bypass YouTube's modern bot detection.

---

## 🛠️ Technology Stack

- **Backend**: Python / FastAPI / Uvicorn
- **Metadata**: Mutagen (ID3/MP4/FLAC support)
- **Engine**: yt-dlp + FFmpeg (Manual Pipeline)
- **Frontend**: Vanilla JS / CSS3 (Custom Design System) / HTML5
- **JS Runtime**: QuickJS (for extractor challenge solving)

---

## ⚖️ License

MIT License - Feel free to use, modify, and distribute. Stay tuned for updates!
