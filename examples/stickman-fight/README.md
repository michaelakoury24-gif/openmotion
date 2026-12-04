# STICKMAN: LAST STAND

A 60-second cinematic stick-figure fight in a neon alley, rendered twice:
once to a real MP4 with Python + Pillow, and once live in the browser on a
canvas, from the same choreography.

Two fighters — **A** (cyan, red headband) and **B** (orange) — meet in a
rain-soaked alley at 2:47 AM. Punch exchange, a throw into a concrete
pillar, a comeback, a storm-lit stare-down, and a spinning heel kick that
ends it. Three chapter cards, letterboxed 1280×720 at 30 fps.

## Run it

```bash
# the film (H.264, 60 s, with a synthesised soundtrack)
python3 render.py --mp4 film.mp4

# a smaller copy for streaming / the preview page
ffmpeg -i film.mp4 -crf 25 -preset slow -c:a aac -b:a 128k -movflags +faststart film-web.mp4

# stills
python3 render.py --frame 21.6 --out frame.png
python3 render.py --sheet sheet.png

# the browser preview
node serve.cjs          # http://localhost:8080
```

Requires `pillow`, `numpy`, `imageio`, `imageio-ffmpeg`
(`pip install --break-system-packages pillow numpy imageio imageio-ffmpeg`).

## Files

| file | what it is |
| --- | --- |
| `render.py` | the film. Poses, choreography, staging solver, camera, background, rain, impacts, grade, soundtrack. |
| `index.html` | live canvas playback of the same fight (plus a "Film" mode that plays the MP4). |
| `serve.cjs` | tiny static server, binds `0.0.0.0`, supports range requests for video. |
| `film.mp4` | the render (not committed — see `.gitignore`). |

## How it works

**Poses** are parameter dictionaries: `lean`, `head`, `crouch`, and arm/foot
targets. Arms are forward kinematics; legs are 2-bone IK solved against a
foot target, so a kick is authored as "foot goes here" rather than as a
joint angle.

**Strikes are solved, not eyeballed.** Each contact lists an attacker pose
and a victim reaction; `solve_spacing()` measures the attacker's posed limb
tip and the victim's posed chest, and derives the hip separation that puts
them exactly in contact. The staging is then A's ground track plus a gap
curve anchored on those contacts, so the pair never crosses or drifts apart.

**Hit-stops and spin kicks.** Spins are authored on their own timeline
(`add_spin`) so the body turns a full 360° across the strike and never
rewinds mid-hit. Impact VFX are timed to the frame where the limb is
actually extended.

**Camera** is a 25-shot list — wide / medium / close — with subject
biasing, impact shake and punch-in, plus handheld drift. The background is
one pre-rendered 1680×920 plate; the camera crops and scales into it, so
the rain, neon and reflections stay consistent as it pushes in.

**Audio** is synthesised: a filtered-noise rain bed, a low drone, a pulse,
a thump + crack + whoosh per impact, thunder after each lightning strike,
and a riser into the finisher.

The browser version is not a video — it re-renders every frame at 30 fps
from the same keyframes. Pose sampling and skeleton maths match the Python
renderer to sub-pixel accuracy (verified numerically), so both look the
same; the canvas version simply has no film grain bake-in and runs at
whatever the display can sustain.
