# Balotelli Fashion #45

A motion-graphics edit of **Mario Balotelli — #45**, a faithful remake of the
"FASHION" edit from the reference repo (`tiktok-videos-reference` →
`ssstik.io_1795267779536.mp4`, the Jude Bellingham fashion edit), swapped to
Mario Balotelli.

- **Format:** 1440×1080 (4:3 landscape, same as the reference), 30 fps
- **Duration:** 9.5 s (the reference's 14 s cut with the final ~4.5 s music fade trimmed)
- **Style:** off-white scratched-paper background, deep-red banners (`#6b0f0f`),
  black condensed type (standing in for the reference's Anton/Oswald look),
  red starbursts, black-and-white photo cutouts with drop shadows
- **Audio:** silent — see [Soundtrack](#soundtrack)

## Files

| File | Purpose |
| --- | --- |
| `index.html` | Editable HyperFrames composition (HTML + GSAP, 9 scenes). Open it in a browser to preview the edit with live play/pause. |
| `render.py` | Self-contained PIL renderer that reproduces the same 9 scenes frame-by-frame and encodes the MP4 (used because the sandbox has no Chrome/Chromium for `hyperframes render`). |
| `balotelli-fashion-45.mp4` | Final rendered edit (H.264, 1440×1080, 30 fps, 9.5 s). |
| `assets/balotelli-01…07.jpg` | The seven Balotelli fashion photos supplied by the user. |
| `assets/gsap.min.js` | GSAP 3 used by the `index.html` preview. |

## Preview the edit (index.html)

    open index.html          # macOS
    xdg-open index.html      # Linux

The composition autoplays with a standalone preview bar. Seek by clicking the
timeline. It is a plain HTML file — no build step.

## Re-render the MP4

    python3 render.py                       # full render → balotelli-fashion-45.mp4
    python3 render.py --still --frames /tmp/stills   # keyframe stills only
    python3 render.py --fps 30 --frames /tmp/frames --out out.mp4

Requires Python 3 + Pillow, and an ffmpeg binary (it auto-detects the
`imageio-ffmpeg` one if system ffmpeg is absent — `pip install imageio-ffmpeg`).
Only DejaVu fonts are needed (`/usr/share/fonts/truetype/dejavu/`).

## Scene map (matches the Bellingham edit beat-for-beat)

| # | Time | Beat |
| --- | --- | --- |
| S1 | 0.0–0.9 s | Intro card: red field, paper panel, starburst, giant **45** |
| S2 | 0.8–2.3 s | **MAKE IT** banner hero collage — hero runway shot, 4 photo cards, vertical 45 / BALOTELLI |
| S3 | 2.2–2.9 s | **THE / TO** mega type + serif quote "Why Always Me", film-strip edge, bottom MAKE IT band |
| S4 | 2.8–3.5 s | Grid lines + giant stretched **FASHION**, red arrow burst, track microcopy |
| S5 | 3.4–4.3 s | **FASHION 01 / 02 / 03** pill rows (the tracklist) |
| S6 | 4.2–5.5 s | Stats card — **2011–12 SEASON**: 23 league appearances, 13 Premier League goals, 36 Italy caps, 14 Italy goals; short bio |
| S7 | 5.4–7.3 s | **I'M ADDICTED TO MY** mega type over ink-figure photo |
| S8 | 7.2–8.7 s | Triple **FASHION** stack (black/red/black), right red rail with 45 + portraits |
| S9 | 8.6–9.5 s | Outro triptych: **MADE BY OPENMOTION**, DISCIPLINE / AMBITION, barcode |

## Soundtrack

The reference edit is cut to **"Fashion" by Britney Manson** (the track named in
the on-screen microcopy: *"TRACK: FASHION — ALBUM: HOT COUTURE"*). That track is
copyright-protected, so **the MP4 in this folder is silent by design**. To post
it: open the edit in TikTok / CapCut / Reels, search the in-app sound for
"Fashion" by Britney Manson, and lay it under the 9.5 s cut. The beat-driven
scene changes land on the reference's cut points.

`index.html` contains a commented-out `<audio>` element showing where the track
would go if you hold a licensed copy.

## Facts used on the stats card

- 2011–12 Manchester City, Premier League: **23 appearances, 13 goals**
  (he wore **#45**; City won their first PL title that season)
- Italy: **36 caps, 14 goals** (2010–2018; Euro 2012 runners-up)
- Balotelli image usage: photos are the user's own uploads (7 shots, B&W
  treated in the edit)

## Notes

- The `index.html` and `render.py` versions are kept in sync manually; if you
  tweak one, mirror the change in the other.
- The paper texture, scratches, starbursts and ink-figure multiply blend are
  all generated procedurally (see `make_paper` / `multiply_paste` in `render.py`,
  or the inline SVG/CSS noise in `index.html`) — no external textures needed.
