import yt_dlp

opts = {"quiet": True, "no_warnings": True, "skip_download": True, "nocheckcertificate": True, "noplaylist": True}
with yt_dlp.YoutubeDL(opts) as ydl:
    info = ydl.extract_info("https://youtu.be/I-QfPUz1es8", download=False)
    fmts = info.get("formats", [])
    print(f"Total formats: {len(fmts)}")
    for f in fmts:
        fid = f.get("format_id", "?")
        ext = f.get("ext", "?")
        acodec = f.get("acodec", "?")
        vcodec = f.get("vcodec", "?")
        fsize = f.get("filesize") or f.get("filesize_approx", "?")
        proto = f.get("protocol", "?")
        print(f"  {fid:>6}  ext={ext:>5}  acodec={str(acodec):>10}  vcodec={str(vcodec):>10}  size={fsize}  proto={proto}")
    print(f"\nTitle: {info.get('title')}")
    print(f"Duration: {info.get('duration')}s")
