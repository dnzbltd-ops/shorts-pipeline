"""Render a vertical Short: AI images (blur-fill) + Ken Burns + TTS audio + burned captions."""
import os
import random
import shutil
import subprocess
from pathlib import Path

FONT_DIR = "C:/Windows/Fonts"
CAPTION_FONT = "Arial Black"
CAPTION_SIZE = 82
CAPTION_MARGIN_V = 150


def _find_tool(tool):
    found = shutil.which(tool)
    if found:
        return found
    exe = tool + ".exe"
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if base.exists():
        for candidate in base.glob(f"Gyan.FFmpeg*/**/{exe}"):
            return str(candidate)
    return tool


FFMPEG = _find_tool("ffmpeg")
FFPROBE = _find_tool("ffprobe")


def ffprobe_duration(path):
    out = subprocess.run(
        [
            FFPROBE, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def ass_time(seconds):
    ms = int(round(seconds * 100))
    h = ms // 360000
    m = (ms % 360000) // 6000
    s = (ms % 6000) // 100
    c = ms % 100
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def chunk_words(words, size=3):
    return [words[i : i + size] for i in range(0, len(words), size)]


def build_caption_events(beats):
    """beats: list of dicts with 'text' and 'duration'. Returns list of (start, end, chunk_text)."""
    events = []
    t = 0.0
    for b in beats:
        words = b["text"].split()
        chunks = chunk_words(words)
        n = max(1, len(chunks))
        per = b["duration"] / n
        for i, ch in enumerate(chunks):
            events.append((t + i * per, t + (i + 1) * per, " ".join(ch)))
        t += b["duration"]
    return events


def write_ass(events, path, width=1080, height=1920):
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        (
            f"Style: Cap,{CAPTION_FONT},{CAPTION_SIZE},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,"
            f"-1,0,0,0,100,100,0,0,1,5,2,2,{CAPTION_MARGIN_V},{CAPTION_MARGIN_V},10,1"
        ),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for start, end, text in events:
        safe = text.replace("\\", "").replace("{", "").replace("}", "")
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Cap,,0,0,0,,{safe}")
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def normalize_audio(src, dst, sr=44100, speed=1.0):
    cmd = [FFMPEG, "-y", "-i", str(src)]
    if speed and abs(speed - 1.0) > 1e-6:
        cmd += ["-filter:a", f"atempo={speed}"]
    cmd += ["-ac", "1", "-ar", str(sr), "-c:a", "pcm_s16le", str(dst)]
    subprocess.run(cmd, capture_output=True, check=True)


def build_segment(image, out, duration, fps=30, width=1080, height=1920):
    frames = max(1, int(round(duration * fps)))
    fg_h = width
    fg_y = (height - fg_h) // 2
    fc = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},gblur=sigma=28,eq=brightness=-0.12[bg];"
        f"[0:v]scale={fg_h}:{fg_h}:force_original_aspect_ratio=increase,crop={fg_h}:{fg_h},"
        f"zoompan=z='min(1.0+0.0007*on,1.25)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={frames}:s={fg_h}x{fg_h}:fps={fps}[fg];"
        f"[bg][fg]overlay=0:{fg_y},format=yuv420p[v]"
    )
    subprocess.run(
        [
            FFMPEG, "-y", "-i", str(image), "-filter_complex", fc,
            "-map", "[v]", "-frames:v", str(frames), "-r", str(fps),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out),
        ],
        capture_output=True, check=True,
    )


def concat(files, out):
    out = Path(out)
    list_file = out.with_suffix(".list.txt")
    lines = [f"file '{str(f).replace(chr(92), '/')}'" for f in files]
    list_file.write_text("\n".join(lines), encoding="utf-8")
    subprocess.run(
        [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(out)],
        capture_output=True, check=True,
    )


def render(beats, workdir, out_path, fps=30, width=1080, height=1920,
           music=None, music_volume=0.08, fade_in=1.0, fade_out=1.5,
           lowpass=5000, duck=True, speed=1.0):
    """beats: list of dicts {text, image, audio}. Renders final vertical mp4 to out_path."""
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    norm = []
    segs = []
    for i, b in enumerate(beats):
        wav = workdir / f"beat_{i}.wav"
        normalize_audio(b["audio"], wav, speed=speed)
        b["duration"] = ffprobe_duration(wav)
        norm.append(wav)

    for i, b in enumerate(beats):
        seg = workdir / f"seg_{i}.mp4"
        build_segment(b["image"], seg, b["duration"], fps=fps, width=width, height=height)
        segs.append(seg)

    video = workdir / "video.mp4"
    audio = workdir / "audio.wav"
    concat(segs, video)
    concat(norm, audio)

    events = build_caption_events(beats)
    ass = workdir / "captions.ass"
    write_ass(events, ass, width, height)

    ass_esc = ass.as_posix().replace(":", "\\:").replace("'", "\\'")
    fonts_esc = FONT_DIR.replace(":", "\\:")
    vf = f"subtitles=filename='{ass_esc}':fontsdir='{fonts_esc}'"

    total = sum(b["duration"] for b in beats)

    if music and Path(music).exists():
        mdur = ffprobe_duration(music)
        start = random.uniform(0.0, mdur) if mdur > 0 else 0.0
        fade_start = max(0.0, total - fade_out)

        mus_chain = (
            f"[2:a]atrim=start={start:.3f}:duration={total:.3f},asetpts=PTS-STARTPTS,"
            f"aresample=44100"
        )
        if lowpass:
            mus_chain += f",lowpass=f={lowpass}"
        mus_chain += (
            f",volume={music_volume},"
            f"afade=t=in:st=0:d={fade_in},"
            f"afade=t=out:st={fade_start:.3f}:d={fade_out}[mus]"
        )

        if duck:
            audio_filter = (
                f"[1:a]asplit=2[vo_main][vo_side];"
                f"{mus_chain};"
                f"[mus][vo_side]sidechaincompress=threshold=0.02:ratio=6:attack=10:release=400:makeup=1[ducked];"
                f"[vo_main][ducked]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                f"alimiter=limit=0.95[aout]"
            )
        else:
            audio_filter = (
                f"[1:a]volume=1.0[vo];"
                f"{mus_chain};"
                f"[vo][mus]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                f"alimiter=limit=0.95[aout]"
            )
        cmd = [
            FFMPEG, "-y", "-i", str(video), "-i", str(audio),
            "-stream_loop", "-1", "-i", str(music),
            "-vf", vf,
            "-filter_complex", audio_filter,
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_path),
        ]
    else:
        cmd = [
            FFMPEG, "-y", "-i", str(video), "-i", str(audio),
            "-vf", vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_path),
        ]

    subprocess.run(cmd, capture_output=True, check=True)
    return str(out_path)


def render_music_video(images, music, out_path, per_image=6.0, fps=30, width=1080, height=1920,
                       fade_in=1.5, fade_out=2.5):
    """Images + music only (no voiceover, no captions)."""
    out_path = Path(out_path)
    workdir = out_path.parent / "music_work"
    workdir.mkdir(parents=True, exist_ok=True)

    segs = []
    for i, img in enumerate(images):
        seg = workdir / f"mseg_{i}.mp4"
        build_segment(img, seg, per_image, fps=fps, width=width, height=height)
        segs.append(seg)
    video = workdir / "mvideo.mp4"
    concat(segs, video)

    total = per_image * len(images)
    fade_start = max(0.0, total - fade_out)
    fc = (
        f"[1:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,aresample=44100,"
        f"afade=t=in:st=0:d={fade_in},"
        f"afade=t=out:st={fade_start:.3f}:d={fade_out},"
        f"alimiter=limit=0.95[a]"
    )
    subprocess.run(
        [
            FFMPEG, "-y", "-i", str(video), "-stream_loop", "-1", "-i", str(music),
            "-filter_complex", fc,
            "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_path),
        ],
        capture_output=True, check=True,
    )
    return str(out_path)
