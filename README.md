# clipper-toolkit

Turn long videos into vertical short clips (TikTok / Reels / Shorts) with a
single Python file. Built from a real clipping workflow used for Indonesian
film-promo campaigns.

## What it does

1. **`moments`** — scans a long video for scene changes, proposes candidate
   clip windows, and builds a contact sheet so you can pick moments visually
   instead of scrubbing the whole timeline.
2. **`render`** — renders one 1080×1920 clip:
   - the full scene stays visible at fit-width over a blurred background
     (subjects are never cropped out, faces stay natural);
   - a big hook text for the first 3 seconds;
   - small burned subtitles (44 px at 1080 wide) in the lower safe zone,
     above the TikTok/Instagram UI area, never covering faces;
   - loudness-normalized audio (loudnorm, −14 LUFS);
   - an optional poster end-card with a CTA line;
   - high-quality output: H.264 CRF 17, AAC 192k, faststart.

## Requirements

- Python 3.9+ (standard library only)
- `ffmpeg` and `ffprobe` on your PATH
- A bold font for hook/CTA text (Noto Sans ExtraBold, DejaVu Sans Bold, or
  Liberation Sans Bold)

## Usage

Find candidate moments:

```bash
python3 clipper.py moments input.mp4 --out candidates.json --sheet contact.jpg
```

Render a clip:

```bash
python3 clipper.py render input.mp4 --start 12 --end 37 \
    --hook "POV: the moment everyone missed" \
    --srt clip.srt \
    --poster poster.jpg --cta "Watch the full video" \
    --out clip.mp4
```

`--poster`, `--cta`, `--hook`, and `--srt` are all optional. Subtitle timing
comes from your `.srt` file; the toolkit restyles it automatically.

## Workflow tip

`moments` → open the contact sheet → pick a candidate → transcribe that
segment (any speech-to-text tool) → save an `.srt` → `render`. One long
video becomes several ready-to-post clips.

## License

MIT — see [LICENSE](LICENSE).

---

## Ringkasan Bahasa Indonesia

clipper-toolkit mengubah video panjang menjadi klip vertikal 1080×1920
untuk TikTok/Reels/Shorts. Perintah `moments` mencari kandidat momen lewat
deteksi pergantian adegan dan membuat lembar kontak thumbnail. Perintah
`render` menghasilkan klip dengan adegan utuh (tidak terpotong) di atas
latar blur, teks hook besar 3 detik pertama, subtitle bakar kecil di zona
aman bawah, audio dinormalisasi, dan kartu poster penutup opsional.
Butuh Python 3.9+ dan ffmpeg. Contoh perintah ada di bagian Usage di atas.
