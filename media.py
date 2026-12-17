import urllib.request as u, subprocess, json, hashlib, pathlib, av

base = "https://raw.githubusercontent.com/ekramalam/GMDCSA24-A-Dataset-for-Human-Fall-Detection-in-Videos/d3edb5d8d5c1d047270c11139396796469d08fbc/"
meta = []
for i, src in enumerate(
    [
        "2/Fall/02",
        "3/ADL/06",
        "2/ADL/01",
        "3/ADL/04",
        "2/ADL/07",
        "3/ADL/02",
        "3/Fall/07",
        "3/ADL/09",
    ]
):
    url = base + "Subject%20" + src + ".mp4"
    path = pathlib.Path(f"media/o{i}.mp4")
    out = f"media/{i}.mp4"
    if not path.exists():
        u.urlretrieve(url, path)
    with av.open(path) as c:
        s = c.streams.video[0]
        meta.append(
            dict(
                id=i,
                url=url,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                width=s.width,
                height=s.height,
                fps=float(s.average_rate),
                duration=c.duration / 1e6,
            )
        )
    subprocess.run(
        [
            "bin/ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(path),
            "-an",
            "-vf",
            "fps=30,scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
            "-c:v",
            "libx264",
            "-threads",
            "6",
            "-preset",
            "veryfast",
            "-g",
            "60",
            "-bf",
            "0",
            "-b:v",
            "4M",
            "-maxrate",
            "4M",
            "-bufsize",
            "4M",
            "-x264-params",
            "nal-hrd=cbr:scenecut=0",
            "-pix_fmt",
            "yuv420p",
            out,
        ],
        check=True,
    )
    meta[-1]["prepared"] = hashlib.sha256(pathlib.Path(out).read_bytes()).hexdigest()
    print(meta[-1], flush=True)
    pathlib.Path("media/sources.json").write_text(json.dumps(meta, indent=2))
