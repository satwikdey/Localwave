from __future__ import annotations

import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from hashlib import sha1
from pathlib import Path
from typing import Any
from urllib import error as url_error
from urllib import request as url_request

import yt_dlp
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

try:
    import static_ffmpeg

    static_ffmpeg.add_paths()
except Exception:
    pass

try:
    from mutagen import File as MutagenFile
except Exception:
    MutagenFile = None


ROOT_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = ROOT_DIR / "templates"
YOUTUBE_DIR = ROOT_DIR / "youtube_songs"
SONGS_DIR = ROOT_DIR / "songs"
DATA_DIR = ROOT_DIR / "data"
TAG_STORE_FILE = DATA_DIR / "track_tags.json"

LIBRARY_ROOTS = {
    "youtube_songs": {"path": YOUTUBE_DIR, "label": "YouTube Songs"},
    "songs": {"path": SONGS_DIR, "label": "Songs"},
}

SUPPORTED_AUDIO = {".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus"}
DEFAULT_OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
DEFAULT_OLLAMA_MODEL = os.getenv("MUSIC_AI_MODEL", "qwen2.5:0.5b-instruct")

TEMPLATES_DIR.mkdir(exist_ok=True)
YOUTUBE_DIR.mkdir(exist_ok=True)
SONGS_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Offline Music Studio")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


class UrlPayload(BaseModel):
    url: str = Field(..., min_length=8)


class TrackTags(BaseModel):
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    genre: str | None = None
    year: str | None = None
    language: str | None = None


class AiTagRequest(BaseModel):
    model: str = DEFAULT_OLLAMA_MODEL
    host: str = DEFAULT_OLLAMA_HOST


class OrganizeRequest(BaseModel):
    sources: list[str] | None = None
    dry_run: bool = False


def load_tag_store() -> dict[str, dict[str, Any]]:
    if not TAG_STORE_FILE.exists():
        return {}
    try:
        return json.loads(TAG_STORE_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_tag_store(store: dict[str, dict[str, Any]]) -> None:
    TAG_STORE_FILE.write_text(
        json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def model_to_dict(model: BaseModel, *, exclude_none: bool = False) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump(exclude_none=exclude_none)
    return model.dict(exclude_none=exclude_none)


def first_value(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        return str(value[0]).strip() if value else None
    return str(value).strip()


def clean_text(value: Any) -> str | None:
    if value is None:
        return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    return value or None


def safe_segment(value: Any, fallback: str = "Unknown", max_length: int = 80) -> str:
    text = clean_text(value) or fallback
    text = unicodedata.normalize("NFKC", text)
    text = "".join(char for char in text if char.isprintable() and ord(char) <= 0xFFFF)
    text = re.sub(r'[\\/:*?"<>|]+', "", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    return (text[:max_length] or fallback).strip()


def safe_file_stem(value: str) -> str:
    return safe_segment(value, "downloaded_song", 180)


def safe_audio_file_name(path: Path, max_stem: int = 110) -> str:
    return f"{safe_segment(path.stem, 'track', max_stem)}{path.suffix.lower()}"


def root_for_path(path: Path) -> tuple[str, dict[str, Any]]:
    resolved = path.resolve()
    for root_id, root in LIBRARY_ROOTS.items():
        try:
            resolved.relative_to(root["path"].resolve())
            return root_id, root
        except ValueError:
            continue
    raise ValueError(f"Path is outside configured library roots: {path}")


def relative_to_root(path: Path) -> Path:
    _, root = root_for_path(path)
    return path.resolve().relative_to(root["path"].resolve())


def legacy_track_id_for(path: Path) -> str:
    try:
        relative = path.relative_to(YOUTUBE_DIR).as_posix()
    except ValueError:
        relative = path.as_posix()
    return sha1(relative.lower().encode("utf-8", errors="ignore")).hexdigest()[:16]


def track_id_for(path: Path) -> str:
    root_id, _ = root_for_path(path)
    stat = path.stat()
    seed = f"{root_id}:{path.name.lower()}:{stat.st_size}:{int(stat.st_mtime)}"
    return sha1(seed.encode("utf-8", errors="ignore")).hexdigest()[:16]


def read_embedded_tags(path: Path) -> dict[str, Any]:
    if MutagenFile is None:
        return {}

    try:
        audio = MutagenFile(path, easy=True)
    except Exception:
        return {}

    if audio is None:
        return {}

    tags: dict[str, Any] = {
        "title": first_value(audio.get("title")),
        "artist": first_value(audio.get("artist") or audio.get("albumartist")),
        "album": first_value(audio.get("album")),
        "genre": first_value(audio.get("genre")),
        "language": first_value(audio.get("language")),
    }

    date_value = first_value(audio.get("date") or audio.get("originaldate"))
    if date_value:
        year_match = re.search(r"\b(19|20)\d{2}\b", date_value)
        tags["year"] = year_match.group(0) if year_match else date_value[:4]

    if getattr(audio, "info", None) is not None:
        duration = getattr(audio.info, "length", None)
        if duration:
            tags["duration"] = round(float(duration), 2)

    return {key: clean_text(value) for key, value in tags.items() if clean_text(value)}


def strip_video_words(text: str) -> str:
    patterns = [
        r"\bofficial\b",
        r"\bfull\b",
        r"\blyric(al)?\b",
        r"\baudio\b",
        r"\bvideo\b",
        r"\bmusic video\b",
        r"\bhd\b",
        r"\b4k\b",
        r"\bvisualizer\b",
    ]
    cleaned = text
    for pattern in patterns:
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\[[^\]]+\]", "", cleaned)
    cleaned = re.sub(r"\([^)]*\)", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip(" -_|")


def infer_language(text: str) -> str:
    checks = [
        ("\u0980", "\u09ff", "Bengali"),
        ("\u0900", "\u097f", "Hindi"),
        ("\u0a00", "\u0a7f", "Punjabi"),
        ("\u0b80", "\u0bff", "Tamil"),
        ("\u0c00", "\u0c7f", "Telugu"),
        ("\u0c80", "\u0cff", "Kannada"),
        ("\u0d00", "\u0d7f", "Malayalam"),
    ]
    for start, end, language in checks:
        if any(start <= char <= end for char in text):
            return language

    lowered = text.lower()
    keyword_map = {
        "bangla": "Bengali",
        "bengali": "Bengali",
        "hindi": "Hindi",
        "bollywood": "Hindi",
        "punjabi": "Punjabi",
        "telugu": "Telugu",
        "tollywood": "Telugu",
        "tamil": "Tamil",
        "korean": "Korean",
        "japanese": "Japanese",
        "english": "English",
    }
    for keyword, language in keyword_map.items():
        if keyword in lowered:
            return language
    return "Unknown"


def infer_genre(text: str) -> str:
    lowered = text.lower()
    keyword_map = [
        ("phonk", "Phonk"),
        ("hardstyle", "Hardstyle"),
        ("lofi", "Lo-fi"),
        ("edm", "Electronic"),
        ("electronic", "Electronic"),
        ("remix", "Remix"),
        ("amv", "AMV"),
        ("anime", "AMV"),
        ("rabindra", "Rabindra Sangeet"),
        ("coke studio", "Fusion"),
        ("bollywood", "Bollywood"),
        ("punjabi", "Punjabi Pop"),
        ("hip hop", "Hip Hop"),
        ("rap", "Hip Hop"),
        ("rock", "Rock"),
        ("jazz", "Jazz"),
        ("pop", "Pop"),
        ("soundtrack", "Soundtrack"),
    ]
    for keyword, genre in keyword_map:
        if keyword in lowered:
            return genre
    return "Unknown"


def metadata_from_path(path: Path) -> dict[str, str]:
    try:
        parts = relative_to_root(path).parts
    except ValueError:
        return {}

    if len(parts) < 5:
        return {}

    candidate = parts[-5:-1]
    if re.fullmatch(r"(19|20)\d{2}|Unknown Year", candidate[2]):
        return {
            "language": candidate[0],
            "genre": candidate[1],
            "year": candidate[2],
            "artist": candidate[3],
        }

    if re.fullmatch(r"(19|20)\d{2}", candidate[1]):
        return {
            "album": candidate[0],
            "year": candidate[1],
            "artist": candidate[2],
            "genre": candidate[3],
            "language": infer_language(" ".join(candidate)),
        }

    return {}


def guess_from_filename(path: Path) -> dict[str, str]:
    raw = path.stem.replace("_", " ")
    raw = raw.replace("\uff5c", "|").replace("\u29f8", "/")
    title = strip_video_words(raw) or raw
    artist = "Unknown Artist"

    if " - " in raw:
        left, right = raw.split(" - ", 1)
        artist = strip_video_words(left) or left.strip()
        title = strip_video_words(right) or right.strip()
    elif "|" in raw:
        parts = [part.strip() for part in raw.split("|") if part.strip()]
        if parts:
            title = strip_video_words(parts[0]) or parts[0]
        if len(parts) > 1:
            candidate = strip_video_words(parts[1])
            if candidate and len(candidate.split()) <= 8:
                artist = candidate

    year_match = re.search(r"\b(19|20)\d{2}\b", raw)

    return {
        "title": clean_text(title) or path.stem,
        "artist": clean_text(artist) or "Unknown Artist",
        "album": "Local Library",
        "genre": infer_genre(raw),
        "year": year_match.group(0) if year_match else "Unknown",
        "language": infer_language(raw),
    }


def selected_roots(source_ids: list[str] | None = None) -> dict[str, dict[str, Any]]:
    if not source_ids:
        return LIBRARY_ROOTS
    unknown = [source for source in source_ids if source not in LIBRARY_ROOTS]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown source: {', '.join(unknown)}")
    return {source: LIBRARY_ROOTS[source] for source in source_ids}


def audio_files(source_ids: list[str] | None = None) -> list[Path]:
    files: list[Path] = []
    for root in selected_roots(source_ids).values():
        for path in root["path"].rglob("*"):
            if path.is_file() and path.suffix.lower() in SUPPORTED_AUDIO:
                files.append(path)
    return sorted(files, key=lambda item: (root_for_path(item)[0], item.name.lower()))


def catalog_files() -> list[Path]:
    return sorted(path for path in SONGS_DIR.rglob("*.txt") if path.is_file())


def build_track(path: Path, store: dict[str, dict[str, Any]]) -> dict[str, Any]:
    track_id = track_id_for(path)
    root_id, root = root_for_path(path)
    guessed = guess_from_filename(path)
    from_path = metadata_from_path(path)
    embedded = read_embedded_tags(path)
    overrides = store.get(track_id) or store.get(legacy_track_id_for(path), {})
    stat = path.stat()
    relative = relative_to_root(path)

    tags = {**guessed, **from_path, **embedded, **overrides}
    file_name = path.name

    return {
        "id": track_id,
        "title": clean_text(tags.get("title")) or file_name,
        "artist": clean_text(tags.get("artist")) or "Unknown Artist",
        "album": clean_text(tags.get("album")) or "Local Library",
        "genre": clean_text(tags.get("genre")) or "Unknown",
        "year": clean_text(tags.get("year")) or "Unknown",
        "language": clean_text(tags.get("language")) or "Unknown",
        "duration": tags.get("duration"),
        "fileName": file_name,
        "relativePath": relative.as_posix(),
        "folder": relative.parent.as_posix() if str(relative.parent) != "." else "",
        "sourceId": root_id,
        "sourceLabel": root["label"],
        "size": stat.st_size,
        "addedAt": int(stat.st_mtime),
        "streamUrl": f"/api/tracks/{track_id}/stream",
    }


def get_library() -> list[dict[str, Any]]:
    store = load_tag_store()
    return [build_track(path, store) for path in audio_files()]


def get_track_path(track_id: str) -> Path:
    for path in audio_files():
        if track_id_for(path) == track_id:
            return path
    raise HTTPException(status_code=404, detail="Track not found")


def library_summary() -> dict[str, Any]:
    tracks = get_library()
    by_source = {
        source_id: {
            "id": source_id,
            "label": root["label"],
            "path": str(root["path"]),
            "audioCount": len(audio_files([source_id])),
        }
        for source_id, root in LIBRARY_ROOTS.items()
    }
    return {
        "tracks": tracks,
        "sources": list(by_source.values()),
        "catalogEntries": len(catalog_files()),
        "libraryRoots": {key: str(root["path"]) for key, root in LIBRARY_ROOTS.items()},
    }


def ensure_within_root(target: Path, root: Path) -> None:
    root_resolved = root.resolve()
    target_resolved = target.resolve(strict=False)
    try:
        target_resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Refusing to move outside library root") from exc


def next_available_path(target: Path, source: Path) -> Path:
    ensure_within_root(target, root_for_path(source)[1]["path"])
    if not target.exists() or target.resolve(strict=False) == source.resolve():
        return target

    counter = 2
    while True:
        candidate = target.with_name(f"{target.stem} ({counter}){target.suffix}")
        ensure_within_root(candidate, root_for_path(source)[1]["path"])
        if not candidate.exists():
            return candidate
        counter += 1


def desired_path_for(path: Path, track: dict[str, Any]) -> Path:
    _, root = root_for_path(path)
    year = clean_text(track.get("year")) or "Unknown"
    if not re.fullmatch(r"(19|20)\d{2}", year):
        year = "Unknown Year"

    target = (
        root["path"]
        / safe_segment(track.get("language"), "Unknown Language", 24)
        / safe_segment(track.get("genre"), "Unknown Genre", 28)
        / safe_segment(year, "Unknown Year", 12)
        / safe_segment(track.get("artist"), "Unknown Artist", 36)
        / safe_audio_file_name(path)
    )
    target = fit_target_length(target, root["path"], path)
    ensure_within_root(target, root["path"])
    return target


def fit_target_length(target: Path, root: Path, source: Path) -> Path:
    max_total = 220
    if len(str(target)) <= max_total:
        return target

    relative = target.relative_to(root)
    parts = list(relative.parts)
    if len(parts) < 5:
        return target

    language, genre, year, artist = parts[:4]
    parent = (
        root
        / safe_segment(language, "Unknown Language", 18)
        / safe_segment(genre, "Unknown Genre", 20)
        / safe_segment(year, "Unknown Year", 12)
        / safe_segment(artist, "Unknown Artist", 24)
    )
    available = max_total - len(str(parent)) - len(source.suffix) - 1
    stem_length = max(24, min(90, available))
    shortened = parent / safe_audio_file_name(source, stem_length)

    if len(str(shortened)) <= max_total:
        return shortened

    parent = root / safe_segment(language, "Unknown", 14) / safe_segment(genre, "Unknown", 16) / safe_segment(year, "Unknown", 12)
    available = max_total - len(str(parent)) - len(source.suffix) - 1
    stem_length = max(24, min(90, available))
    return parent / safe_audio_file_name(source, stem_length)


def cleanup_empty_directories(root: Path) -> int:
    removed = 0
    for directory in sorted(
        (path for path in root.rglob("*") if path.is_dir()),
        key=lambda item: len(item.parts),
        reverse=True,
    ):
        if directory == root:
            continue
        try:
            next(directory.iterdir())
        except StopIteration:
            directory.rmdir()
            removed += 1
        except OSError:
            continue
    return removed


def long_path(path: Path) -> str:
    resolved = str(path.resolve(strict=False))
    if os.name == "nt" and not resolved.startswith("\\\\?\\"):
        return "\\\\?\\" + resolved
    return resolved


def move_file(source: Path, target: Path) -> None:
    os.replace(long_path(source), long_path(target))


def organize_audio_files(
    source_ids: list[str] | None = None, *, dry_run: bool = False
) -> dict[str, Any]:
    store = load_tag_store()
    moved: list[dict[str, str]] = []
    skipped: list[str] = []
    planned = 0

    for path in audio_files(source_ids):
        if not path.exists():
            continue
        track = build_track(path, store)
        target = desired_path_for(path, track)
        target = next_available_path(target, path)

        if path.resolve() == target.resolve(strict=False):
            skipped.append(track["relativePath"])
            continue

        planned += 1
        old_id = track_id_for(path)
        old_relative = track["relativePath"]
        new_relative = target.resolve(strict=False).relative_to(root_for_path(path)[1]["path"].resolve()).as_posix()
        moved.append({"from": old_relative, "to": new_relative, "source": track["sourceId"]})

        if dry_run:
            continue

        target.parent.mkdir(parents=True, exist_ok=True)
        move_file(path, target)

        new_id = track_id_for(target)
        if old_id in store and new_id not in store:
            store[new_id] = store[old_id]

    removed_empty_dirs = 0
    if not dry_run:
        save_tag_store(store)
        for root in selected_roots(source_ids).values():
            removed_empty_dirs += cleanup_empty_directories(root["path"])

    return {
        "dryRun": dry_run,
        "planned": planned,
        "moved": 0 if dry_run else len(moved),
        "skipped": len(skipped),
        "removedEmptyDirs": removed_empty_dirs,
        "changes": moved[:80],
        "totalChanges": len(moved),
    }


def ytdlp_info(url: str) -> dict[str, Any]:
    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "nocheckcertificate": True,
        "geo_bypass": True,
        "noplaylist": True,
        "retries": 3,
        "http_chunk_size": 10485760,
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "http_headers": {
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Connection": "keep-alive",
            "Referer": "https://www.youtube.com/",
        },
        "source_address": "0.0.0.0",
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)

    return {
        "title": info.get("title"),
        "uploader": info.get("uploader") or info.get("channel"),
        "duration": info.get("duration"),
        "view_count": info.get("view_count"),
        "thumbnail": info.get("thumbnail"),
        "webpage_url": info.get("webpage_url") or url,
        "description": (info.get("description") or "")[:220],
        "artist": info.get("artist") or info.get("creator") or info.get("uploader"),
        "year": str(info.get("release_year") or "") or None,
    }


def _find_ffmpeg() -> str:
    """Return the path to ffmpeg, using static_ffmpeg if available."""
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import static_ffmpeg
        static_ffmpeg.add_paths()
        path = shutil.which("ffmpeg")
        if path:
            return path
    except Exception:
        pass
    return "ffmpeg"


def download_audio(url: str) -> dict[str, Any]:
    # Step 1: Download best audio (no postprocessors)
    options = {
        "format": "bestaudio/best",
        "outtmpl": str(YOUTUBE_DIR / "%(title).180B.%(ext)s"),
        "windowsfilenames": True,
        "trim_file_name": 180,
        "quiet": True,
        "no_warnings": True,
        "nocheckcertificate": True,
        "geo_bypass": True,
        "noplaylist": True,
        "retries": 10,
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "http_headers": {
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Connection": "keep-alive",
            "Referer": "https://www.youtube.com/",
        },
        "extractor_args": {
            "youtube": {
                "player_client": ["mweb", "android", "web"],
            }
        },
    }

    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)

    # Step 2: Find the downloaded mp4 file
    video_path: Path | None = None
    # yt-dlp sets 'requested_downloads' with the final file path
    downloads = info.get("requested_downloads") or []
    for dl in downloads:
        filepath = dl.get("filepath") or dl.get("filename")
        if filepath and Path(filepath).exists():
            video_path = Path(filepath)
            break

    # Fallback: scan the directory for the newest video file
    if video_path is None or not video_path.exists():
        video_exts = {".mp4", ".webm", ".mkv", ".avi", ".mov", ".m4a", ".opus"}
        candidates = [
            p for p in YOUTUBE_DIR.iterdir()
            if p.is_file() and p.suffix.lower() in video_exts
        ]
        if candidates:
            video_path = max(candidates, key=lambda p: p.stat().st_mtime)

    if video_path is None or not video_path.exists():
        raise RuntimeError("Download completed but no video file was found")

    # Step 3: Convert mp4 to mp3 using FFmpeg
    mp3_path = video_path.with_suffix(".mp3")
    ffmpeg_bin = _find_ffmpeg()
    cmd = [
        ffmpeg_bin,
        "-i", str(video_path),
        "-vn",
        "-ab", "192k",
        "-ar", "44100",
        "-y",
        str(mp3_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if result.returncode != 0:
        # Clean up video file even on failure
        video_path.unlink(missing_ok=True)
        raise RuntimeError(f"FFmpeg conversion failed: {result.stderr[:500]}")

    # Step 4: Delete the mp4 source file
    video_path.unlink(missing_ok=True)

    # Verify the mp3 was created
    if not mp3_path.exists():
        raise RuntimeError("FFmpeg conversion completed but .mp3 file was not found")

    downloaded_path = mp3_path

    # Save tags from YouTube metadata
    store = load_tag_store()
    track_id = track_id_for(downloaded_path)
    store[track_id] = {
        "title": clean_text(info.get("title")) or downloaded_path.stem,
        "artist": clean_text(
            info.get("artist") or info.get("creator") or info.get("uploader")
        )
        or "Unknown Artist",
        "album": clean_text(info.get("album")) or "YouTube Imports",
        "genre": infer_genre(
            " ".join(str(info.get(key) or "") for key in ("title", "categories"))
        ),
        "year": str(info.get("release_year") or info.get("upload_date") or "")[:4]
        or "Unknown",
        "language": infer_language(str(info.get("title") or "")),
        "taggedBy": "yt-dlp",
        "taggedAt": int(time.time()),
    }
    save_tag_store(store)

    return {
        "title": info.get("title", "Unknown"),
        "fileName": downloaded_path.name,
        "trackId": track_id_for(downloaded_path),
    }


def heuristic_tags(track: dict[str, Any]) -> dict[str, str]:
    text = " ".join(
        str(track.get(key) or "")
        for key in ("fileName", "title", "artist", "album", "genre", "language")
    )
    guessed = guess_from_filename(Path(str(track.get("fileName") or track.get("title") or "")))
    return {
        "title": track.get("title") or guessed["title"],
        "artist": track.get("artist") or guessed["artist"],
        "album": track.get("album") or "Local Library",
        "genre": track.get("genre") if track.get("genre") != "Unknown" else infer_genre(text),
        "year": track.get("year") or guessed["year"],
        "language": track.get("language")
        if track.get("language") != "Unknown"
        else infer_language(text),
    }


def call_ollama(track: dict[str, Any], request_data: AiTagRequest) -> dict[str, str]:
    prompt = (
        "Return JSON only for this local music file. "
        "Use short values and 'Unknown' when uncertain. "
        "Fields: title, artist, album, genre, year, language.\n\n"
        f"File name: {track['fileName']}\n"
        f"Folder: {track['folder']}\n"
        f"Current title: {track['title']}\n"
        f"Current artist: {track['artist']}\n"
        f"Current album: {track['album']}\n"
        f"Current genre: {track['genre']}\n"
        f"Current year: {track['year']}\n"
        f"Current language: {track['language']}\n"
    )
    payload = {
        "model": request_data.model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.1, "num_ctx": 2048},
    }
    body = json.dumps(payload).encode("utf-8")
    endpoint = request_data.host.rstrip("/") + "/api/generate"
    request = url_request.Request(
        endpoint, data=body, headers={"Content-Type": "application/json"}
    )

    with url_request.urlopen(request, timeout=45) as response:
        result = json.loads(response.read().decode("utf-8"))

    parsed = json.loads(result.get("response", "{}"))
    return {
        "title": clean_text(parsed.get("title")) or track["title"],
        "artist": clean_text(parsed.get("artist")) or track["artist"],
        "album": clean_text(parsed.get("album")) or track["album"],
        "genre": clean_text(parsed.get("genre")) or track["genre"],
        "year": clean_text(str(parsed.get("year") or "")) or track["year"],
        "language": clean_text(parsed.get("language")) or track["language"],
    }


def template_context(
    request: Request,
    *,
    data: dict[str, Any] | None = None,
    error: str | None = None,
    message: str | None = None,
    url: str | None = None,
) -> dict[str, Any]:
    return {
        "request": request,
        "data": data,
        "error": error,
        "message": message,
        "url": url,
    }


@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    return templates.TemplateResponse("index.html", template_context(request))


@app.get("/api/tracks")
async def tracks():
    return library_summary()


@app.get("/api/tracks/{track_id}/stream")
async def stream_track(track_id: str):
    path = get_track_path(track_id)
    media_type = mimetypes.guess_type(path.name)[0] or "audio/mpeg"
    return FileResponse(path, media_type=media_type)


@app.patch("/api/tracks/{track_id}/tags")
async def update_track_tags(track_id: str, tags: TrackTags):
    get_track_path(track_id)
    store = load_tag_store()
    current = store.get(track_id, {})
    updates = model_to_dict(tags, exclude_none=True)
    current.update({key: clean_text(value) or "Unknown" for key, value in updates.items()})
    current["taggedBy"] = "manual"
    current["taggedAt"] = int(time.time())
    store[track_id] = current
    save_tag_store(store)
    return {"track": next(track for track in get_library() if track["id"] == track_id)}


@app.post("/api/tracks/{track_id}/ai-tags")
async def ai_tag_track(track_id: str, request_data: AiTagRequest):
    track = next((item for item in get_library() if item["id"] == track_id), None)
    if track is None:
        raise HTTPException(status_code=404, detail="Track not found")

    source = "ollama"
    error: str | None = None
    try:
        tags = call_ollama(track, request_data)
    except (OSError, TimeoutError, json.JSONDecodeError, url_error.URLError) as exc:
        tags = heuristic_tags(track)
        source = "heuristic"
        error = str(exc)

    store = load_tag_store()
    store[track_id] = {
        **store.get(track_id, {}),
        **tags,
        "taggedBy": source,
        "taggedAt": int(time.time()),
    }
    save_tag_store(store)
    updated = next(item for item in get_library() if item["id"] == track_id)
    return {"track": updated, "source": source, "error": error}


@app.post("/api/library/organize")
async def api_organize_library(payload: OrganizeRequest | None = None):
    request_data = payload or OrganizeRequest()
    return organize_audio_files(request_data.sources, dry_run=request_data.dry_run)


@app.post("/api/youtube/analyze")
async def api_analyze(payload: UrlPayload):
    try:
        return {"data": ytdlp_info(payload.url)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/youtube/download")
async def api_download(payload: UrlPayload):
    try:
        result = download_audio(payload.url)
        return {"message": f"Successfully downloaded: {result['title']}", **result}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Download failed: {exc}") from exc


@app.post("/analyze", response_class=HTMLResponse)
async def analyze(request: Request, url: str = Form(...)):
    data = None
    error = None
    try:
        data = ytdlp_info(url)
    except Exception as exc:
        error = str(exc)

    return templates.TemplateResponse(
        "index.html", template_context(request, data=data, error=error, url=url)
    )


@app.post("/download")
async def download_video(request: Request, url: str | None = Form(default=None)):
    wants_json = "application/json" in request.headers.get("content-type", "")
    if wants_json:
        payload = await request.json()
        url = payload.get("url")

    if not url:
        if wants_json:
            return JSONResponse({"detail": "URL is required"}, status_code=422)
        return templates.TemplateResponse(
            "index.html",
            template_context(request, error="URL is required"),
            status_code=422,
        )

    message = None
    error = None
    try:
        result = download_audio(url)
        message = f"Successfully downloaded: {result['title']}"
    except Exception as exc:
        error = f"Download failed: {exc}"

    if wants_json:
        if error:
            return JSONResponse({"detail": error}, status_code=400)
        return {"message": message}

    return templates.TemplateResponse(
        "index.html",
        template_context(request, message=message, error=error, url=url),
    )


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "organize":
        dry_run = "--dry-run" in sys.argv
        print(json.dumps(organize_audio_files(dry_run=dry_run), indent=2))
        raise SystemExit(0)

    import uvicorn

    print("Starting server at http://127.0.0.1:8000")
    uvicorn.run(app, host="127.0.0.1", port=8000)
