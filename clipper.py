#!/usr/bin/env python3
"""clipper-toolkit — turn long videos into vertical short clips.

Two commands in one file:

  moments  Find candidate clip moments in a long video using scene-change
           detection, and build a contact sheet so you can pick moments fast.
  render   Render one vertical 1080x1920 clip: full scene kept at fit-width
           over a blurred background (subjects are never cropped out),
           a big hook text for the first 3 seconds, small burned subtitles
           in the lower safe zone, loudness-normalized audio, and an
           optional poster end-card.

Examples:
  python3 clipper.py moments input.mp4 --out candidates.json --sheet contact.jpg
  python3 clipper.py render input.mp4 --start 12 --end 37 \
      --hook "POV: the moment everyone missed" --srt clip.srt \
      --poster poster.jpg --cta "Watch the full video" --out clip.mp4

Requires: ffmpeg + ffprobe on PATH. Python 3.9+, standard library only.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

# --------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]

SUB_FONT_SIZE = 44     # px at 1080 wide — readable, never covers the scene
SUB_MARGIN_V = 270     # subtitle block base sits at ~86% of frame height
HOOK_FONT_SIZE = 60
HOOK_SECONDS = 3.0


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def find_font():
    for candidate in FONT_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    return None


def temp_file(content, suffix=".txt"):
    handle = tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False)
    handle.write(content)
    handle.close()
    return handle.name


def duration(path):
    probe = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "csv=p=0", path])
    return float(probe.stdout.strip())


# --------------------------------------------------------------------------
# moments: scene detection + candidate windows + contact sheet
# --------------------------------------------------------------------------

def scene_times(path, threshold=0.35):
    probe = run(["ffmpeg", "-i", path, "-filter:v",
                 f"select='gt(scene,{threshold})',showinfo", "-f", "null", "-"])
    times = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", probe.stderr)]
    return sorted(set(round(t, 2) for t in times))


def candidates(scenes, total, clip_len=25.0, min_scene=6.0):
    points = [0.0] + scenes + [total]
    out = []
    for i in range(len(points) - 1):
        scene_len = points[i + 1] - points[i]
        if scene_len >= min_scene:
            start = max(0.0, points[i] - 1.0)
            out.append({"start": round(start, 2),
                        "end": round(min(total, start + clip_len), 2),
                        "scene_len": round(scene_len, 2)})
    return out


def contact_sheet(path, cands, out, cols=4, limit=12):
    picked = cands[:limit]
    if not picked:
        return
    frames = []
    for i, cand in enumerate(picked):
        frame = f"/tmp/clipper_frame_{i}.jpg"
        run(["ffmpeg", "-y", "-ss", str(cand["start"] + 1), "-i", path,
             "-frames:v", "1", "-vf",
             "scale=270:480:force_original_aspect_ratio=increase,crop=270:480",
             frame])
        frames.append(frame)
    inputs = []
    for frame in frames:
        inputs += ["-i", frame]
    layout = "|".join(f"{(i % cols) * 270}_{(i // cols) * 480}"
                      for i in range(len(frames)))
    run(["ffmpeg", "-y", *inputs, "-filter_complex",
         f"xstack=inputs={len(frames)}:layout={layout}", out])


def cmd_moments(args):
    total = duration(args.video)
    scenes = scene_times(args.video, args.threshold)
    cands = candidates(scenes, total, args.clip_len, args.min_scene)
    contact_sheet(args.video, cands, args.sheet)
    data = {"video": args.video, "duration": total,
            "scenes": scenes, "candidates": cands}
    Path(args.out).write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"Duration {total:.1f}s | {len(scenes)} scene changes | "
          f"{len(cands)} candidates -> {args.out}, contact sheet -> {args.sheet}")
    for i, cand in enumerate(cands):
        print(f"  #{i}: {cand['start']}s - {cand['end']}s "
              f"(scene {cand['scene_len']}s)")


# --------------------------------------------------------------------------
# render: vertical clip with hook, subtitles, loudnorm, poster end-card
# --------------------------------------------------------------------------

def srt_to_ass(srt_path):
    """Convert an SRT file to a styled ASS with small lower-safe-zone subs."""
    raw = Path(srt_path).read_text(encoding="utf-8").strip()
    events = []
    for block in re.split(r"\n\s*\n", raw):
        lines = [line for line in block.strip().splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        match = re.match(
            r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)",
            lines[1])
        if not match:
            continue
        g = [int(x) for x in match.groups()]

        def ts(h, mi, s, ms):
            return f"{h}:{mi:02d}:{s:02d}.{ms // 10:02d}"

        text = r"\N".join(lines[2:])
        events.append(f"Dialogue: 0,{ts(g[0], g[1], g[2], g[3])},"
                      f"{ts(g[4], g[5], g[6], g[7])},Sub,,0,0,0,,{text}")
    ass = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n"
        "WrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Sub,Noto Sans,{SUB_FONT_SIZE},&H00FFFFFF,&H000000FF,"
        f"&H00000000,&H66000000,-1,0,0,0,100,100,0,0,3,6,0,2,60,60,"
        f"{SUB_MARGIN_V},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text\n" + "\n".join(events) + "\n"
    )
    return temp_file(ass, suffix=".ass")


def cmd_render(args):
    font = find_font()
    if (args.hook or args.cta) and not font:
        sys.exit("No bold font found for hook/CTA text; install fonts-noto "
                 "or fonts-dejavu, or render without --hook/--cta.")
    clip_dur = args.end - args.start
    poster_dur = args.poster_dur if args.poster else 0.0

    # Full scene at fit-width 1080 over a blurred fill; scene centre at 42%
    # of frame height so faces stay natural and nothing important is cropped.
    base = ("[0:v]split[a][b];"
            "[a]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,gblur=sigma=40[bg];"
            "[b]scale=1080:-2[fg];"
            "[bg][fg]overlay=(W-w)/2:(H*0.42-h/2)")
    extra = []
    if args.hook:
        wrapped = "\n".join(textwrap.wrap(args.hook, width=22))
        extra.append(
            f"drawtext=fontfile={font}:textfile={temp_file(wrapped)}:"
            f"expansion=none:fontsize={HOOK_FONT_SIZE}:fontcolor=white:"
            "borderw=3:bordercolor=black@0.85:box=1:boxcolor=black@0.45:"
            "boxborderw=18:line_spacing=10:x=(w-text_w)/2:y=150:"
            f"enable='lt(t,{HOOK_SECONDS})'")
    if args.srt:
        extra.append(f"subtitles={srt_to_ass(args.srt)}")
    chain = base + ("," + ",".join(extra) if extra else "") \
        + ",setsar=1,fps=30,format=yuv420p[vmain];"

    if args.poster:
        cta = ""
        if args.cta:
            cta = (f"drawtext=fontfile={font}:textfile={temp_file(args.cta)}:"
                   "expansion=none:fontsize=46:fontcolor=yellow:borderw=3:"
                   "bordercolor=black@0.85:box=1:boxcolor=black@0.55:"
                   "boxborderw=16:x=(w-text_w)/2:y=h-220,")
        poster = ("[1:v]split[pa][pb];"
                  "[pa]scale=1080:1920:force_original_aspect_ratio=increase,"
                  "crop=1080:1920,gblur=sigma=40[pbg];"
                  "[pb]scale=1080:-2[pfg];"
                  "[pbg][pfg]overlay=(W-w)/2:(H-h)/2," + cta
                  + "setsar=1,fps=30,format=yuv420p[vpost];")
        tail = "[vmain][vpost]concat=n=2:v=1:a=0[vout]"
    else:
        poster = ""
        tail = "[vmain]null[vout]"

    total_dur = clip_dur + poster_dur
    graph = (chain + poster
             + f"[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,apad=whole_dur={total_dur:.2f}[aout];"
             + tail)

    cmd = ["ffmpeg", "-y", "-ss", str(args.start), "-to", str(args.end),
           "-i", args.video]
    if args.poster:
        cmd += ["-loop", "1", "-t", str(poster_dur), "-i", args.poster]
    cmd += ["-filter_complex", graph, "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "17",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", args.out]

    result = run(cmd)
    if result.returncode != 0:
        print(result.stderr[-2500:])
        sys.exit("render failed")
    probe = run(["ffprobe", "-v", "error", "-show_entries",
                 "stream=codec_type,width,height:format=duration,size",
                 "-of", "default=noprint_wrappers=1", args.out])
    print(probe.stdout.strip())
    print("OK ->", args.out)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Turn long videos into vertical short clips.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_moments = sub.add_parser(
        "moments", help="Find candidate clip moments + contact sheet")
    p_moments.add_argument("video")
    p_moments.add_argument("--out", default="candidates.json")
    p_moments.add_argument("--sheet", default="contact.jpg")
    p_moments.add_argument("--clip-len", type=float, default=25.0)
    p_moments.add_argument("--min-scene", type=float, default=6.0)
    p_moments.add_argument("--threshold", type=float, default=0.35)
    p_moments.set_defaults(func=cmd_moments)

    p_render = sub.add_parser("render", help="Render one vertical clip")
    p_render.add_argument("video")
    p_render.add_argument("--start", type=float, default=0.0)
    p_render.add_argument("--end", type=float, required=True)
    p_render.add_argument("--hook", default="",
                          help="Hook text shown for the first 3 seconds")
    p_render.add_argument("--srt", default="",
                          help="Subtitle file (.srt), burned in small")
    p_render.add_argument("--poster", default="",
                          help="Optional end-card image")
    p_render.add_argument("--poster-dur", type=float, default=3.0)
    p_render.add_argument("--cta", default="",
                          help="CTA text drawn on the end-card")
    p_render.add_argument("--out", required=True)
    p_render.set_defaults(func=cmd_render)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
