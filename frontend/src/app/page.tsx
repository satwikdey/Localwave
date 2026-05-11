"use client";

import {
  Bot,
  Clock3,
  Disc3,
  Download,
  FolderTree,
  FastForward,
  Gauge,
  Heart,
  Library,
  ListMusic,
  Mic2,
  Music2,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Repeat,
  Repeat1,
  Save,
  Search,
  Shuffle,
  Rewind,
  SkipBack,
  SkipForward,
  Sparkles,
  Tags,
  Volume2,
  Wand2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") ?? "http://127.0.0.1:8000";

type Track = {
  id: string;
  title: string;
  artist: string;
  album: string;
  genre: string;
  year: string;
  language: string;
  duration?: number;
  fileName: string;
  relativePath: string;
  folder: string;
  sourceId: string;
  sourceLabel: string;
  size: number;
  addedAt: number;
  streamUrl: string;
};

type Source = {
  id: string;
  label: string;
  path: string;
  audioCount: number;
};

type LibraryPayload = {
  tracks: Track[];
  sources: Source[];
  catalogEntries: number;
};

type View = "library" | "saved" | "recent" | "artist" | "album" | "genre";
type GroupView = "artist" | "album" | "genre";
type RepeatMode = "off" | "one" | "all";

type Status = {
  text: string;
  tone: "neutral" | "good" | "bad";
};

const storeKeys = {
  liked: "localwave.react.liked",
  playlists: "localwave.react.playlists",
  queue: "localwave.react.queue",
  recent: "localwave.react.recent",
};

function readJson<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  try {
    return JSON.parse(window.localStorage.getItem(key) || "") as T;
  } catch {
    return fallback;
  }
}

function writeJson(key: string, value: unknown) {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(key, JSON.stringify(value));
}

function formatTime(seconds?: number) {
  if (!seconds || Number.isNaN(seconds)) return "0:00";
  const total = Math.max(0, Math.floor(seconds));
  const minutes = Math.floor(total / 60);
  const remainder = `${total % 60}`.padStart(2, "0");
  return `${minutes}:${remainder}`;
}

function formatDuration(tracks: Track[]) {
  const seconds = tracks.reduce((sum, track) => sum + (Number(track.duration) || 0), 0);
  if (!seconds) return "Duration pending";
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return hours ? `${hours} hr ${minutes} min` : `${minutes} min`;
}

function uniqueValues(tracks: Track[], key: keyof Track) {
  return [...new Set(tracks.map((track) => String(track[key] || "Unknown")))].sort((a, b) =>
    a.localeCompare(b),
  );
}

function streamUrl(track: Track) {
  return `${API_BASE}${track.streamUrl}`;
}

function isGroupView(value: View): value is GroupView {
  return value === "artist" || value === "album" || value === "genre";
}

function draftFromTrack(track: Track | null) {
  return {
    title: track?.title ?? "",
    artist: track?.artist ?? "",
    album: track?.album ?? "",
    genre: track?.genre ?? "",
    year: track?.year ?? "",
    language: track?.language ?? "",
  };
}

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.detail || "Request failed");
  return payload as T;
}

export default function Home() {
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const [tracks, setTracks] = useState<Track[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [catalogEntries, setCatalogEntries] = useState(0);
  const [liked, setLiked] = useState<Set<string>>(new Set());
  const [playlists, setPlaylists] = useState<Record<string, string[]>>({});
  const [queue, setQueue] = useState<string[]>([]);
  const [recent, setRecent] = useState<string[]>([]);
  const [storageReady, setStorageReady] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [view, setView] = useState<View>("library");
  const [playlistView, setPlaylistView] = useState<string | null>(null);
  const [groupValue, setGroupValue] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [source, setSource] = useState("");
  const [genre, setGenre] = useState("");
  const [language, setLanguage] = useState("");
  const [sort, setSort] = useState("title");
  const [repeat, setRepeat] = useState<RepeatMode>("off");
  const [shuffle, setShuffle] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(0.85);
  const [speed, setSpeed] = useState(1);
  const [playlistName, setPlaylistName] = useState("");
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [status, setStatus] = useState<Status>({ text: "Ready", tone: "neutral" });
  const [youtubeStatus, setYoutubeStatus] = useState<Status>({
    text: "Ready",
    tone: "neutral",
  });
  const [tagDraft, setTagDraft] = useState({
    title: "",
    artist: "",
    album: "",
    genre: "",
    year: "",
    language: "",
  });

  const activeTrack = useMemo(
    () => tracks.find((track) => track.id === activeId) ?? null,
    [activeId, tracks],
  );

  const baseTracks = useMemo(() => {
    if (playlistView) {
      const ids = new Set(playlists[playlistView] ?? []);
      return tracks.filter((track) => ids.has(track.id));
    }
    if (view === "saved") return tracks.filter((track) => liked.has(track.id));
    if (view === "recent") {
      const ordered = recent
        .map((id) => tracks.find((track) => track.id === id))
        .filter(Boolean) as Track[];
      return ordered.length
        ? ordered
        : [...tracks].sort((a, b) => b.addedAt - a.addedAt).slice(0, 80);
    }
    return tracks;
  }, [liked, playlistView, playlists, recent, tracks, view]);

  const groups = useMemo(() => {
    if (!isGroupView(view)) return [];
    const counts = new Map<string, number>();
    baseTracks.forEach((track) => {
      const value = String(track[view] || "Unknown");
      counts.set(value, (counts.get(value) ?? 0) + 1);
    });
    return [...counts.entries()]
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .slice(0, 80);
  }, [baseTracks, view]);

  const filtered = useMemo(() => {
    const lower = query.trim().toLowerCase();
    const groupKey = isGroupView(view) ? view : null;
    const result = baseTracks.filter((track) => {
      if (source && track.sourceId !== source) return false;
      if (genre && track.genre !== genre) return false;
      if (language && track.language !== language) return false;
      if (groupKey && groupValue && String(track[groupKey]) !== groupValue) return false;
      if (!lower) return true;
      return [
        track.title,
        track.artist,
        track.album,
        track.genre,
        track.year,
        track.language,
        track.sourceLabel,
        track.relativePath,
      ]
        .join(" ")
        .toLowerCase()
        .includes(lower);
    });

    result.sort((a, b) => {
      if (sort === "added") return b.addedAt - a.addedAt;
      if (sort === "year") return String(b.year).localeCompare(String(a.year));
      if (sort === "artist") {
        return (
          String(a.artist).localeCompare(String(b.artist)) ||
          String(a.title).localeCompare(String(b.title))
        );
      }
      return String(a.title).localeCompare(String(b.title));
    });
    return result;
  }, [baseTracks, genre, groupValue, language, query, sort, source, view]);

  const queueTracks = useMemo(() => {
    const ids = queue.length ? queue : filtered.map((track) => track.id);
    return ids.map((id) => tracks.find((track) => track.id === id)).filter(Boolean) as Track[];
  }, [filtered, queue, tracks]);

  const loadLibrary = useCallback(async () => {
    setStatus({ text: "Scanning library", tone: "neutral" });
    const data = await api<LibraryPayload>("/api/tracks");
    setTracks(data.tracks ?? []);
    setSources(data.sources ?? []);
    setCatalogEntries(data.catalogEntries ?? 0);
    setActiveId((current) => current ?? data.tracks?.[0]?.id ?? null);
    if (data.tracks?.[0]) setTagDraft(draftFromTrack(data.tracks[0]));
    setStatus({ text: `Loaded ${data.tracks?.length ?? 0} tracks`, tone: "good" });
  }, []);

  useEffect(() => {
    const handle = window.setTimeout(() => {
      setLiked(new Set(readJson<string[]>(storeKeys.liked, [])));
      setPlaylists(readJson<Record<string, string[]>>(storeKeys.playlists, {}));
      setQueue(readJson<string[]>(storeKeys.queue, []));
      setRecent(readJson<string[]>(storeKeys.recent, []));
      setStorageReady(true);
      void loadLibrary();
    }, 0);
    return () => window.clearTimeout(handle);
  }, [loadLibrary]);

  useEffect(() => {
    if (!storageReady) return;
    writeJson(storeKeys.liked, [...liked]);
  }, [liked, storageReady]);

  useEffect(() => {
    if (!storageReady) return;
    writeJson(storeKeys.playlists, playlists);
  }, [playlists, storageReady]);

  useEffect(() => {
    if (!storageReady) return;
    writeJson(storeKeys.queue, queue);
  }, [queue, storageReady]);

  useEffect(() => {
    if (!storageReady) return;
    writeJson(storeKeys.recent, recent);
  }, [recent, storageReady]);

  useEffect(() => {
    if (audioRef.current) audioRef.current.volume = volume;
  }, [volume]);

  useEffect(() => {
    if (audioRef.current) audioRef.current.playbackRate = speed;
  }, [speed]);

  function selectView(nextView: View) {
    setView(nextView);
    setPlaylistView(null);
    setGroupValue(null);
  }

  function selectTrack(track: Track) {
    setActiveId(track.id);
    setTagDraft(draftFromTrack(track));
  }

  function playTrack(track: Track, nextQueue = filtered.map((item) => item.id)) {
    setActiveId(track.id);
    setTagDraft(draftFromTrack(track));
    setQueue(nextQueue);
    setRecent((items) => [track.id, ...items.filter((id) => id !== track.id)].slice(0, 100));
    const audio = audioRef.current;
    if (!audio) return;
    audio.src = streamUrl(track);
    audio.playbackRate = speed;
    void audio.play();
  }

  function togglePlay() {
    const audio = audioRef.current;
    if (!audio) return;
    if (!audio.src && activeTrack) {
      playTrack(activeTrack);
      return;
    }
    if (audio.paused) void audio.play();
    else audio.pause();
  }

  function nextTrack() {
    if (!queueTracks.length) return;
    if (repeat === "one" && audioRef.current) {
      audioRef.current.currentTime = 0;
      void audioRef.current.play();
      return;
    }
    if (shuffle) {
      playTrack(queueTracks[Math.floor(Math.random() * queueTracks.length)], queueTracks.map((t) => t.id));
      return;
    }
    const currentIndex = queueTracks.findIndex((track) => track.id === activeId);
    const nextIndex = currentIndex + 1;
    if (nextIndex >= queueTracks.length && repeat !== "all") {
      audioRef.current?.pause();
      return;
    }
    playTrack(queueTracks[nextIndex % queueTracks.length], queueTracks.map((t) => t.id));
  }

  function previousTrack() {
    if (!queueTracks.length) return;
    const audio = audioRef.current;
    if (audio && audio.currentTime > 4) {
      audio.currentTime = 0;
      return;
    }
    const currentIndex = queueTracks.findIndex((track) => track.id === activeId);
    playTrack(
      queueTracks[(currentIndex - 1 + queueTracks.length) % queueTracks.length],
      queueTracks.map((track) => track.id),
    );
  }

  function toggleLike(id: string) {
    setLiked((items) => {
      const next = new Set(items);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function addToQueue(id: string) {
    setQueue((items) => (items.length ? [...items, id] : [...filtered.map((track) => track.id), id]));
    setStatus({ text: "Added to queue", tone: "good" });
  }

  function removeFromQueue(id: string) {
    setQueue((items) => {
      const index = items.indexOf(id);
      if (index < 0) return items;
      const next = [...items];
      next.splice(index, 1);
      return next;
    });
  }

  function createPlaylist(event: FormEvent) {
    event.preventDefault();
    const name = playlistName.trim();
    if (!name) return;
    setPlaylists((items) => ({ ...items, [name]: items[name] ?? [] }));
    setPlaylistName("");
  }

  function addCurrentToPlaylist() {
    if (!activeTrack) return;
    const names = Object.keys(playlists);
    const target = playlistView ?? names[0];
    if (!target) {
      setStatus({ text: "Create a playlist first", tone: "bad" });
      return;
    }
    setPlaylists((items) => ({
      ...items,
      [target]: [...new Set([...(items[target] ?? []), activeTrack.id])],
    }));
    setStatus({ text: `Added to ${target}`, tone: "good" });
  }

  async function saveTags() {
    if (!activeTrack) return;
    const payload = await api<{ track: Track }>(`/api/tracks/${activeTrack.id}/tags`, {
      method: "PATCH",
      body: JSON.stringify(tagDraft),
    });
    replaceTrack(payload.track);
    setStatus({ text: "Tags saved", tone: "good" });
  }

  async function aiTag() {
    if (!activeTrack) return;
    setStatus({ text: "Tagging with local AI", tone: "neutral" });
    const payload = await api<{ track: Track; source: string }>(
      `/api/tracks/${activeTrack.id}/ai-tags`,
      {
        method: "POST",
        body: JSON.stringify({}),
      },
    );
    replaceTrack(payload.track);
    setStatus({
      text: payload.source === "ollama" ? "AI tags applied" : "Heuristic tags applied",
      tone: "good",
    });
  }

  function replaceTrack(track: Track) {
    setTracks((items) => items.map((item) => (item.id === track.id ? track : item)));
    if (track.id === activeId) setTagDraft(draftFromTrack(track));
  }

  async function organizeLibrary() {
    setStatus({ text: "Organizing folders", tone: "neutral" });
    const result = await api<{ moved: number; planned: number }>("/api/library/organize", {
      method: "POST",
      body: JSON.stringify({}),
    });
    await loadLibrary();
    setStatus({ text: `Organized ${result.moved} files`, tone: "good" });
  }

  async function analyzeYouTube() {
    if (!youtubeUrl.trim()) return;
    setYoutubeStatus({ text: "Analyzing", tone: "neutral" });
    const payload = await api<{ data: { title?: string; uploader?: string } }>("/api/youtube/analyze", {
      method: "POST",
      body: JSON.stringify({ url: youtubeUrl.trim() }),
    });
    setYoutubeStatus({
      text: `${payload.data.title ?? "Video"} | ${payload.data.uploader ?? "Unknown"}`,
      tone: "good",
    });
  }

  async function downloadYouTube(event: FormEvent) {
    event.preventDefault();
    if (!youtubeUrl.trim()) return;
    setYoutubeStatus({ text: "Downloading", tone: "neutral" });
    const payload = await api<{ message: string }>("/api/youtube/download", {
      method: "POST",
      body: JSON.stringify({ url: youtubeUrl.trim() }),
    });
    setYoutubeStatus({ text: payload.message, tone: "good" });
    await loadLibrary();
  }

  const viewTitle = playlistView
    ? playlistView
    : view === "saved"
      ? "Saved Tracks"
      : view === "recent"
        ? "Recently Played"
        : view === "artist"
          ? groupValue || "Artists"
          : view === "album"
            ? groupValue || "Albums"
            : view === "genre"
              ? groupValue || "Genres"
              : "Localwave Library";

  return (
    <main className="shell">
      <aside className="side glass">
        <div className="brand">
          <div className="brandMark">
            <Music2 size={22} />
          </div>
          <div>
            <strong>Localwave</strong>
            <span>Glass Studio</span>
          </div>
        </div>

        <nav className="nav">
          <NavButton active={view === "library" && !playlistView} icon={<Library />} label="Library" count={tracks.length} onClick={() => selectView("library")} />
          <NavButton active={view === "saved"} icon={<Heart />} label="Saved" count={liked.size} onClick={() => selectView("saved")} />
          <NavButton active={view === "recent"} icon={<Clock3 />} label="Recent" count={recent.length} onClick={() => selectView("recent")} />
          <NavButton active={view === "artist"} icon={<Mic2 />} label="Artists" count={uniqueValues(tracks, "artist").length} onClick={() => selectView("artist")} />
          <NavButton active={view === "album"} icon={<Disc3 />} label="Albums" count={uniqueValues(tracks, "album").length} onClick={() => selectView("album")} />
          <NavButton active={view === "genre"} icon={<ListMusic />} label="Genres" count={uniqueValues(tracks, "genre").length} onClick={() => selectView("genre")} />
        </nav>

        <section className="stackSection">
          <h2>Filters</h2>
          <select value={source} onChange={(event) => setSource(event.target.value)}>
            <option value="">All sources</option>
            {sources.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label} ({item.audioCount})
              </option>
            ))}
          </select>
          <select value={genre} onChange={(event) => setGenre(event.target.value)}>
            <option value="">All genres</option>
            {uniqueValues(tracks, "genre").map((item) => (
              <option key={item}>{item}</option>
            ))}
          </select>
          <select value={language} onChange={(event) => setLanguage(event.target.value)}>
            <option value="">All languages</option>
            {uniqueValues(tracks, "language").map((item) => (
              <option key={item}>{item}</option>
            ))}
          </select>
          <select value={sort} onChange={(event) => setSort(event.target.value)}>
            <option value="title">Title</option>
            <option value="artist">Artist</option>
            <option value="added">Recently added</option>
            <option value="year">Year</option>
          </select>
        </section>

        <section className="stackSection">
          <h2>Playlists</h2>
          <div className="playlistList">
            {Object.entries(playlists).map(([name, ids]) => (
              <button
                className={`playlistButton ${playlistView === name ? "active" : ""}`}
                key={name}
                onClick={() => {
                  setPlaylistView(playlistView === name ? null : name);
                  setView("library");
                  setGroupValue(null);
                }}
              >
                <span>{name}</span>
                <small>{ids.length}</small>
              </button>
            ))}
          </div>
          <form className="inlineForm" onSubmit={createPlaylist}>
            <input
              value={playlistName}
              onChange={(event) => setPlaylistName(event.target.value)}
              placeholder="New playlist"
            />
            <button aria-label="Create playlist" className="iconButton">
              <Plus size={17} />
            </button>
          </form>
        </section>

        <section className="sideNow glass">
          <div className="miniArt">
            <Music2 size={20} />
          </div>
          <div>
            <strong>{activeTrack?.title ?? "No track selected"}</strong>
            <span>{activeTrack?.artist ?? "Choose a song"}</span>
          </div>
        </section>
      </aside>

      <section className={`workspace ${groups.length > 0 ? "hasGroups" : ""}`}>
        <header className="topbar glass">
          <label className="searchBox">
            <Search size={18} />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search tracks, artists, albums"
            />
          </label>
          <div className="statRow">
            <span>{filtered.length} tracks</span>
            <span>{formatDuration(filtered)}</span>
            <span>{catalogEntries} catalog</span>
          </div>
        </header>

        <section className="hero glass">
          <div>
            <p>{playlistView ? "Playlist" : "Local storage"}</p>
            <h1>{viewTitle}</h1>
          </div>
        </section>

        <section className="actionBar glass">
          <div className="heroActions">
            <button onClick={() => filtered[0] && playTrack(filtered[0])}>
              <Play size={17} /> Play All
            </button>
            <button onClick={addCurrentToPlaylist}>
              <Plus size={17} /> Playlist
            </button>
            <button onClick={() => void organizeLibrary().catch((error) => setStatus({ text: error.message, tone: "bad" }))}>
              <FolderTree size={17} /> Organize
            </button>
            <button className="iconButton" onClick={() => void loadLibrary().catch((error) => setStatus({ text: error.message, tone: "bad" }))} aria-label="Refresh">
              <RefreshCw size={17} />
            </button>
          </div>
        </section>

        {groups.length > 0 && (
          <section className="groupRail">
            {groups.map(([name, count]) => (
              <button
                className={`groupCard glass ${groupValue === name ? "active" : ""}`}
                key={name}
                onClick={() => setGroupValue(groupValue === name ? null : name)}
              >
                <strong>{name}</strong>
                <span>{count} tracks</span>
              </button>
            ))}
          </section>
        )}

        <section className="trackTable glass">
          <div className="tableHead">
            <span></span>
            <span></span>
            <span>Title</span>
            <span>Album / Source</span>
            <span>Genre</span>
            <span>Year</span>
            <span>Time</span>
            <span></span>
          </div>
          <div className="trackList">
            {filtered.length === 0 ? (
              <div className="emptyState">No songs found</div>
            ) : (
              filtered.map((track) => (
                <div
                  className={`trackRow ${track.id === activeId ? "active" : ""}`}
                  key={track.id}
                  onClick={() => selectTrack(track)}
                  onDoubleClick={() => playTrack(track)}
                >
                  <button className="iconButton" onClick={(event) => {
                    event.stopPropagation();
                    playTrack(track);
                  }} aria-label={`Play ${track.title}`}>
                    <Play size={16} />
                  </button>
                  <button className={`iconButton heart ${liked.has(track.id) ? "active" : ""}`} onClick={(event) => {
                    event.stopPropagation();
                    toggleLike(track.id);
                  }} aria-label="Save">
                    <Heart size={16} />
                  </button>
                  <div className="trackName">
                    <strong>{track.title}</strong>
                    <span>{track.artist}</span>
                  </div>
                  <span>{track.album} / {track.sourceLabel}</span>
                  <span>{track.genre}</span>
                  <span>{track.year}</span>
                  <span>{formatTime(track.duration)}</span>
                  <button className="iconButton" onClick={(event) => {
                    event.stopPropagation();
                    addToQueue(track.id);
                  }} aria-label="Add to queue">
                    <Plus size={16} />
                  </button>
                </div>
              ))
            )}
          </div>
        </section>
      </section>

      <aside className="rightRail">
        <section className="panel glass nowPanel">
          <div className="albumArt">
            <Sparkles size={42} />
          </div>
          <div className="detailText">
            <strong>{activeTrack?.title ?? "No track selected"}</strong>
            <span>{activeTrack ? `${activeTrack.artist} | ${activeTrack.sourceLabel}` : "Local library"}</span>
          </div>
          <StatusPill status={status} />
        </section>

        <section className="panel glass queuePanel">
          <div className="panelTitle">
            <h2>Queue</h2>
            <button className="iconButton" onClick={() => setQueue([])} aria-label="Clear queue">
              <X size={16} />
            </button>
          </div>
          <div className="queueList">
            {queueTracks.length === 0 ? (
              <span className="muted">Queue is empty</span>
            ) : (
              queueTracks.slice(0, 80).map((track, index) => (
                <button
                  className={`queueItem ${track.id === activeId ? "active" : ""}`}
                  key={`${track.id}-${index}`}
                  onClick={() => playTrack(track, queueTracks.map((item) => item.id))}
                >
                  <span className="queueIndex">{index + 1}</span>
                  <span>
                    <strong>{track.title}</strong>
                    <small>{track.artist}</small>
                  </span>
                  <X size={14} onClick={(event) => {
                    event.stopPropagation();
                    removeFromQueue(track.id);
                  }} />
                </button>
              ))
            )}
          </div>
        </section>

        <section className="panel glass tagsPanel">
          <div className="panelTitle">
            <h2>Edit Tags</h2>
            <Tags size={17} />
          </div>
          <div className="tagGrid">
            {(["title", "artist", "album", "genre", "year", "language"] as const).map((key) => (
              <label key={key}>
                <span>{key}</span>
                <input
                  value={tagDraft[key]}
                  onChange={(event) => setTagDraft((draft) => ({ ...draft, [key]: event.target.value }))}
                />
              </label>
            ))}
          </div>
          <div className="buttonRow">
            <button onClick={() => void saveTags().catch((error) => setStatus({ text: error.message, tone: "bad" }))}>
              <Save size={16} /> Save
            </button>
            <button onClick={() => void aiTag().catch((error) => setStatus({ text: error.message, tone: "bad" }))}>
              <Bot size={16} /> AI Tag
            </button>
          </div>
        </section>

        <section className="panel glass importPanel">
          <div className="panelTitle">
            <h2>YouTube Import</h2>
            <Download size={17} />
          </div>
          <form className="downloadForm" onSubmit={(event) => void downloadYouTube(event).catch((error) => setYoutubeStatus({ text: error.message, tone: "bad" }))}>
            <input value={youtubeUrl} onChange={(event) => setYoutubeUrl(event.target.value)} placeholder="YouTube URL" />
            <div className="buttonRow">
              <button type="button" onClick={() => void analyzeYouTube().catch((error) => setYoutubeStatus({ text: error.message, tone: "bad" }))}>
                <Wand2 size={16} /> Analyze
              </button>
              <button>
                <Download size={16} /> Download
              </button>
            </div>
          </form>
          <StatusPill status={youtubeStatus} />
        </section>

        <section className="railTools glass compactControls">
          <label>
            <Gauge size={16} />
            <select value={speed} onChange={(event) => setSpeed(Number(event.target.value))}>
              <option value={0.75}>0.75x</option>
              <option value={1}>1x</option>
              <option value={1.25}>1.25x</option>
              <option value={1.5}>1.5x</option>
              <option value={2}>2x</option>
            </select>
          </label>
          <label>
            <Volume2 size={16} />
            <input type="range" min={0} max={1} step={0.01} value={volume} onChange={(event) => setVolume(Number(event.target.value))} />
          </label>
        </section>
      </aside>

      <footer className="player glass">
        <div className="transport">
          <div className="transportButtons">
            <button className={`iconButton ${shuffle ? "active" : ""}`} onClick={() => setShuffle((value) => !value)} aria-label="Shuffle">
              <Shuffle size={18} />
            </button>
            <button className="iconButton" onClick={previousTrack} aria-label="Previous track">
              <SkipBack size={18} />
            </button>
            <button className="iconButton" onClick={() => {
              if (audioRef.current) audioRef.current.currentTime = Math.max(0, audioRef.current.currentTime - 10);
            }} aria-label="Back 10 seconds">
              <Rewind size={18} />
            </button>
            <button className="mainPlay" onClick={togglePlay} aria-label={playing ? "Pause" : "Play"}>
              {playing ? <Pause size={24} /> : <Play size={24} />}
            </button>
            <button className="iconButton" onClick={() => {
              if (audioRef.current) audioRef.current.currentTime = Math.min(duration, audioRef.current.currentTime + 10);
            }} aria-label="Forward 10 seconds">
              <FastForward size={18} />
            </button>
            <button className="iconButton" onClick={nextTrack} aria-label="Next track">
              <SkipForward size={18} />
            </button>
            <button className={`iconButton ${repeat !== "off" ? "active" : ""}`} onClick={() => setRepeat(repeat === "off" ? "one" : repeat === "one" ? "all" : "off")} aria-label="Repeat">
              {repeat === "one" ? <Repeat1 size={18} /> : <Repeat size={18} />}
            </button>
          </div>
          <div className="seekLine">
            <span>{formatTime(currentTime)}</span>
            <input
              type="range"
              min={0}
              max={1000}
              value={duration ? Math.floor((currentTime / duration) * 1000) : 0}
              onChange={(event) => {
                if (audioRef.current && duration) {
                  audioRef.current.currentTime = (Number(event.target.value) / 1000) * duration;
                }
              }}
            />
            <span>{formatTime(duration)}</span>
          </div>
        </div>

        <audio
          ref={audioRef}
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onLoadedMetadata={(event) => setDuration(event.currentTarget.duration || 0)}
          onTimeUpdate={(event) => setCurrentTime(event.currentTarget.currentTime || 0)}
          onEnded={nextTrack}
        />
      </footer>
    </main>
  );
}

function NavButton({
  active,
  icon,
  label,
  count,
  onClick,
}: {
  active: boolean;
  icon: ReactNode;
  label: string;
  count: number;
  onClick: () => void;
}) {
  return (
    <button className={`navButton ${active ? "active" : ""}`} onClick={onClick}>
      <span>
        {icon}
        {label}
      </span>
      <small>{count}</small>
    </button>
  );
}

function StatusPill({ status }: { status: Status }) {
  return <div className={`status ${status.tone}`}>{status.text}</div>;
}
