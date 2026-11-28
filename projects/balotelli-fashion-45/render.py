#!/usr/bin/env python3
"""
Render balotelli-fashion-45.mp4 from the same scene spec as index.html.

Frame-for-frame remake of the Bellingham "FASHION" edit
(ssstik.io_1795267779536.mp4, 1440x1080, active cut 0-9.3s) for
Mario Balotelli #45. Silent preview — add "Fashion" by Britney Manson
in TikTok/CapCut when posting (see README.md).

Usage:  python3 render.py [--frames DIR] [--out MP4] [--fps 30]
"""
import argparse, math, os, random, subprocess, sys
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageOps

W, H = 1440, 1080
FPS = 30
DUR = 9.5
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")

PAPER = (233, 231, 224)
INK = (13, 13, 13)
WHITE = (245, 243, 239)
RED = (92, 10, 10)
RED_DEEP = (42, 3, 3)
RED_BRIGHT = (200, 16, 46)
RED_MID = (138, 26, 26)
GRAY = (185, 182, 174)

FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FSB = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
FSR = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"

def font(path, size):
    return ImageFont.truetype(path, size)

# ---------------------------------------------------------------- paper
def make_paper(seed=7):
    rng = random.Random(seed)
    img = Image.new("RGB", (W, H), PAPER)
    px = img.load()
    # subtle noise
    for _ in range(260000):
        x, y = rng.randrange(W), rng.randrange(H)
        d = rng.randint(-9, 9)
        r, g, b = px[x, y]
        px[x, y] = (max(0, min(255, r + d)), max(0, min(255, g + d)), max(0, min(255, b + d)))
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(90):  # scratches
        x, y = rng.randrange(W), rng.randrange(H)
        ln = rng.randint(60, 420)
        ang = rng.uniform(0, math.pi)
        x2, y2 = x + ln * math.cos(ang), y + ln * math.sin(ang)
        d.line([(x, y), (x2, y2)], fill=(20, 20, 20, rng.randint(8, 22)), width=1)
    return img

PAPER_IMG = make_paper()

# ---------------------------------------------------------------- helpers
def bw(img):
    g = ImageOps.grayscale(img).convert("RGB")
    g = ImageEnhance.Contrast(g).enhance(1.16)
    g = ImageEnhance.Brightness(g).enhance(1.03)
    return g

def load_photo(name):
    return bw(Image.open(os.path.join(ASSETS, name)).convert("RGB"))

PHOTOS = {n: load_photo(f"balotelli-{n:02d}.jpg") for n in range(1, 8)}

def crop_to(img, tw, th, focus_y=0.5):
    """Center-crop img to tw:th aspect, biased toward focus_y."""
    w, h = img.size
    target = tw / th
    cur = w / h
    if cur > target:  # too wide
        nw = int(h * target)
        x0 = (w - nw) // 2
        box = (x0, 0, x0 + nw, h)
    else:  # too tall
        nh = int(w / target)
        y0 = int((h - nh) * focus_y)
        y0 = max(0, min(h - nh, y0))
        box = (0, y0, w, y0 + nh)
    return img.crop(box).resize((tw, th), Image.LANCZOS)

def paste_photo(base, n, box, focus_y=0.5):
    x, y, w, h = box
    base.paste(crop_to(PHOTOS[n], w, h, focus_y), (x, y))

def multiply_paste(base, n, box, focus_y=0.5):
    x, y, w, h = box
    ph = crop_to(PHOTOS[n], w, h, focus_y)
    # gamma-darken so the figure pops against the paper (multiply ghost fix)
    ph = ph.point(lambda v: int(255 * ((v / 255) ** 1.35)))
    region = base.crop((x, y, x + w, y + h))
    out = Image.frombytes("RGB", (w, h),
        bytes((a * b) // 255 for a, b in zip(region.tobytes(), ph.tobytes())))
    base.paste(out, (x, y))

def vtext(base, xy, s, size, fill=INK, fpath=FB):
    """Vertical (bottom-to-top) text at xy."""
    f = font(fpath, size)
    tmp = Image.new("RGBA", (int(size * len(s) * 0.9) + 20, int(size * 1.4)), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    td.text((10, 10), s, font=f, fill=fill + (255,))
    bb = tmp.getbbox()
    tmp = tmp.crop(bb).rotate(90, expand=True)
    base.paste(tmp, xy, tmp)

def text_c(base, xy, s, size, fill=INK, squeeze=0.72, fpath=FB, anchor="la", spacing=0):
    """Condensed text: render then squeeze horizontally (Anton look)."""
    f = font(fpath, size)
    tmp = Image.new("RGBA", (int(size * (len(s) * 0.95 + 2)), int(size * 1.5)), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    td.text((4, 4), s, font=f, fill=fill + (255,))
    bbox = tmp.getbbox()
    if not bbox:
        return
    tmp = tmp.crop(bbox)
    nw = max(1, int(tmp.width * squeeze))
    tmp = tmp.resize((nw, tmp.height), Image.LANCZOS)
    x, y = xy
    if anchor == "ma":  # middle-top
        x -= nw // 2
    elif anchor == "ra":
        x -= nw
    elif anchor == "mm":
        x -= nw // 2; y -= tmp.height // 2
    base.paste(tmp, (int(x), int(y)), tmp)

def text_plain(base, xy, s, size, fill=INK, fpath=FR, anchor="la"):
    f = font(fpath, size)
    d = ImageDraw.Draw(base)
    d.text(xy, s, font=f, fill=fill, anchor=anchor)

def starburst(size, color=RED, rot=0.0):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = cy = size / 2
    pts = []
    n = 16
    for i in range(n * 2):
        r = size * 0.5 if i % 2 == 0 else size * 0.30
        a = rot + i * math.pi / n
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(pts, fill=color + (255,))
    return img

def rrect(base, box, radius, fill):
    ImageDraw.Draw(base).rounded_rectangle(box, radius=radius, fill=fill)

def zoom_crop(img, p, dur_frac=1.0):
    """Ken Burns: entry slide+settle, then slow zoom-in drift."""
    # scale: 1.06 -> 1.0 in first 20%, then -> 1.07
    if p < 0.2:
        s = 1.045 - 0.045 * (p / 0.2)
        dx = 36 * (1 - p / 0.2)
    else:
        q = (p - 0.2) / 0.8
        s = 1.0 + 0.035 * q
        dx = -14 * q
    nw, nh = int(W * s), int(H * s)
    big = img.resize((nw, nh), Image.LANCZOS)
    x0 = max(0, min(nw - W, (nw - W) // 2 + int(dx * s)))
    y0 = max(0, min(nh - H, (nh - H) // 2))
    return big.crop((x0, y0, x0 + W, y0 + H))

# ---------------------------------------------------------------- scenes
def s1(p):
    img = Image.new("RGB", (W, H), RED_DEEP)
    d = ImageDraw.Draw(img)
    img.paste(PAPER_IMG.crop((270, 220, 1170, 860)), (270, 220))
    d.rectangle([270, 220, 1170, 860], outline=(0, 0, 0), width=2)
    text_plain(img, (120, 120), "MARIO BALOTELLI", 26, WHITE, FB)
    img.paste(starburst(90, RED_BRIGHT), (120, 420), starburst(90, RED_BRIGHT))
    text_c(img, (720, 640), "45", 420, INK, squeeze=0.8, anchor="ma")
    return img

def s2(p):
    img = PAPER_IMG.copy()
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 270], fill=RED)
    rrect(img, (380, 52, 1060, 250), 10, (17, 17, 17))
    text_c(img, (720, 66), "MAKE IT", 190, WHITE, squeeze=0.78, anchor="ma")
    text_plain(img, (36, 26), "EDITED BY OPENMOTION", 22, WHITE, FB)
    text_plain(img, (36, 54), "TRACK 01 FASHION.", 18, WHITE)
    # advisory box
    d.rectangle([1290, 26, 1404, 92], fill=WHITE, outline=(17, 17, 17), width=3)
    text_plain(img, (1347, 32), "PARENTAL", 15, INK, FB, anchor="ma")
    text_plain(img, (1347, 50), "ADVISORY", 15, INK, FB, anchor="ma")
    text_plain(img, (1347, 68), "EXPLICIT CONTENT", 10, INK, anchor="ma")
    # hero + cards
    paste_photo(img, 3, (460, 330, 520, 660), focus_y=0.18)
    paste_photo(img, 1, (150, 360, 210, 300), focus_y=0.15)
    paste_photo(img, 5, (920, 360, 190, 240), focus_y=0.2)
    paste_photo(img, 6, (330, 830, 180, 220), focus_y=0.1)
    text_plain(img, (150, 668), "BALOTELLI", 17, INK, FB)
    text_plain(img, (150, 690), "Why Always Me", 13, INK)
    text_plain(img, (920, 608), "MARIO", 17, INK, FB)
    text_plain(img, (920, 630), "Number 45", 13, INK)
    text_plain(img, (330, 1058), "FASHION", 17, INK, FB)
    # 45 BALOTELLI vertical
    text_c(img, (1100, 430), "45", 210, INK, squeeze=0.75)
    vtext(img, (1312, 430), "BALOTELLI", 64, INK)
    img.paste(starburst(110), (60, 520), starburst(110))
    img.paste(starburst(150), (1220, 840), starburst(150))
    for i, c in enumerate([(138, 138, 138), (17, 17, 17), RED]):
        d.rectangle([36 + i * 32, 1000, 62 + i * 32, 1026], fill=c)
    text_plain(img, (1404, 990), "FASHION BY BRITNEY MANSON", 18, INK, FB, anchor="ra")
    text_plain(img, (1404, 1014), "© 2025–2026 OPENMOTION. All Rights Reserved.", 15, INK, anchor="ra")
    return img

def s3(p):
    img = PAPER_IMG.copy()
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 90, H], fill=RED)
    for y in range(20, H, 86):
        d.rectangle([24, y, 66, y + 18], fill=WHITE)
    text_c(img, (270, 150), "THE", 300, INK, squeeze=0.75)
    text_c(img, (280, 470), "TO", 190, INK, squeeze=0.75)
    text_plain(img, (700, 370), "Why Always Me", 84, INK, FSR)
    paste_photo(img, 4, (110, 150, 120, 380), focus_y=0.1)
    d.rectangle([90, 780, W, H], fill=RED)
    text_c(img, (720, 820), "MAKE IT", 210, WHITE, squeeze=0.78, anchor="ma")
    paste_photo(img, 1, (1080, 790, 200, 250), focus_y=0.15)
    return img

def s4(p):
    img = PAPER_IMG.copy()
    d = ImageDraw.Draw(img)
    for x in (360, 720, 1080):
        d.line([(x, 0), (x, H)], fill=(13, 13, 13), width=2)
    for y in (270, 540, 810):
        d.line([(0, y), (W, y)], fill=(13, 13, 13), width=2)
    d.rectangle([0, 0, 110, H], fill=RED)
    for i, ch in enumerate("FASHION"):
        text_c(img, (55, 40 + i * 140), ch, 64, WHITE, squeeze=0.8, anchor="ma")
    d.ellipse([330, 90, 520, 280], fill=RED_BRIGHT)
    text_c(img, (425, 120), "↘", 130, INK, squeeze=0.9, anchor="ma")
    # mega FASHION stretched tall
    tmp = Image.new("RGBA", (2000, 460), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    td.text((10, 10), "FASHION", font=font(FB, 380), fill=INK + (255,))
    bb = tmp.getbbox()
    tmp = tmp.crop(bb).resize((1240, 560), Image.LANCZOS)
    img.paste(tmp, (170, 60), tmp)
    multiply_paste(img, 7, (560, 150, 90, 150), focus_y=0.05)
    multiply_paste(img, 4, (1080, 330, 100, 170), focus_y=0.1)
    multiply_paste(img, 2, (800, 640, 110, 180), focus_y=0.2)
    paste_photo(img, 6, (1240, 430, 120, 300), focus_y=0.15)
    d.rectangle([110, 960, W, H], fill=RED)
    text_plain(img, (140, 978), "TRACK: FASHION    RELEASED: 2023", 20, WHITE, FB)
    text_plain(img, (140, 1006), "ALBUM: HOT COUTURE    WRITTEN BY: BRITNEY MANSON", 20, WHITE, FB)
    return img

def s5(p):
    img = PAPER_IMG.copy()
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 44], fill=RED)
    d.rectangle([0, H - 44, W, H], fill=RED)
    rows = [(90, 4, "FASHION", "BRITNEY MANSON"), (390, 1, "EDITED BY OMAR", None), (690, 2, "TRACK ON HOT COUTURE.", None)]
    caps = ["FASHION\nBRITNEY\nMANSON", "EDITED\nBY\nOPENMOTION", "TRACK\nON\nHOT COUTURE."]
    for i, (y, ph, _, _) in enumerate(rows):
        text_c(img, (60, y + 30), "FASHION", 195, INK, squeeze=0.74)
        rrect(img, (820, y + 45, 1380, y + 255), 105, GRAY)
        text_c(img, (860, y + 80), f"0{i+1}", 110, INK, squeeze=0.8)
        for j, line in enumerate(caps[i].split("\n")):
            text_plain(img, (1010, y + 85 + j * 26), line, 17, INK, FB)
        paste_photo(img, ph, (1150, y + 45, 230, 210), focus_y=0.2)
        if i < 2:
            d.line([(60, y + 300), (1380, y + 300)], fill=INK, width=3)
    return img

def s6(p):
    img = PAPER_IMG.copy()
    d = ImageDraw.Draw(img)
    text_c(img, (720, 22), "FASHION", 150, INK, squeeze=0.75, anchor="ma")
    text_plain(img, (36, 120), "OPENMOTION", 16, (90, 90, 90))
    text_plain(img, (1404, 120), "FASHION", 16, (90, 90, 90), anchor="ra")
    rrect(img, (170, 170, 1270, 890), 36, (58, 8, 8))
    rrect(img, (206, 206, 626, 506), 18, (0, 0, 0))
    paste_photo(img, 4, (206, 206, 420, 300), focus_y=0.25)
    # red tint overlay
    tint = Image.new("RGB", (420, 300), RED_BRIGHT)
    region = img.crop((206, 206, 626, 506))
    img.paste(Image.blend(region, tint, 0.25), (206, 206))
    d.rounded_rectangle([206, 530, 766, 700], radius=18, outline=WHITE, width=2)
    text_plain(img, (228, 542), "2011-12 SEASON", 34, WHITE, FB)
    text_plain(img, (228, 590), "League Appearances", 19, WHITE, FB)
    text_plain(img, (228, 614), "23", 30, WHITE, FB)
    text_plain(img, (228, 652), "Italy Caps", 19, WHITE, FB)
    text_plain(img, (228, 676), "36", 30, WHITE, FB)
    text_plain(img, (520, 590), "Premier League Goals", 19, WHITE, FB)
    text_plain(img, (520, 614), "13", 30, WHITE, FB)
    text_plain(img, (520, 652), "Italy Goals", 19, WHITE, FB)
    text_plain(img, (520, 676), "14", 30, WHITE, FB)
    d.rounded_rectangle([206, 716, 766, 866], radius=18, outline=WHITE, width=2)
    text_plain(img, (228, 726), "MARIO BALOTELLI", 22, WHITE, FB)
    bio = ("Mario Balotelli (born 12 August 1990) is an Italian professional footballer "
           "who went from Inter Milan's treble winners to Manchester City's 2011-12 "
           "Premier League title, always wearing number 45. With Italy he was part of "
           "the Euro 2012 runners-up side.")
    # simple word wrap
    words, lines, cur = bio.split(), [], ""
    for w_ in words:
        if len(cur + " " + w_) > 62:
            lines.append(cur); cur = w_
        else:
            cur = (cur + " " + w_).strip()
    lines.append(cur)
    for j, ln in enumerate(lines[:4]):
        text_plain(img, (228, 756 + j * 24), ln, 15, WHITE)
    paste_photo(img, 4, (880, 250, 330, 640), focus_y=0.08)
    text_c(img, (1245, 180), "BALOTELLI", 132, (150, 45, 45), squeeze=0.72, anchor="ra")
    img.paste(starburst(300, RED), (660, 580), starburst(300, RED))
    text_c(img, (810, 650), "FASHION", 62, WHITE, squeeze=0.8, anchor="ma")
    text_plain(img, (720, 930), "FASHION. SONG HOT COUTURE. ALBUM BRITNEY MANSON PERFORMED BY OPENMOTION EDITED & DESIGNED BY", 20, INK, FB, anchor="ma")
    text_plain(img, (720, 958), "2023. YEAR PUBLISHED AUGUST MONTH OF", 20, INK, FB, anchor="ma")
    text_plain(img, (720, 986), "NO AI USE YOUR BRAIN. INQUIRE WORK AT OPENMOTION.COM", 20, INK, FB, anchor="ma")
    return img

def s7(p):
    img = PAPER_IMG.copy()
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 26], fill=RED); d.rectangle([0, H - 26, W, H], fill=RED)
    d.rectangle([0, 0, 26, H], fill=RED); d.rectangle([W - 26, 0, W, H], fill=RED)
    text_c(img, (1260, 40), "I'M", 220, INK, squeeze=0.75, anchor="ra")
    text_c(img, (40, 300), "ADDICTED", 280, INK, squeeze=0.72)
    multiply_paste(img, 7, (560, 180, 340, 760), focus_y=0.05)
    d.rectangle([0, 380, 90, 700], fill=RED)
    vtext(img, (12, 400), "MARIO", 54, WHITE)
    rrect(img, (760, 730, 1320, 960), 26, (17, 17, 17))
    text_c(img, (800, 790), "TO MY", 90, WHITE, squeeze=0.8)
    paste_photo(img, 3, (1085, 730, 230, 230), focus_y=0.15)
    d.rectangle([1080, 990, 1320, 1030], fill=RED)
    text_plain(img, (1200, 998), "OPENMOTION", 26, WHITE, FB, anchor="ma")
    return img

def s8(p):
    img = PAPER_IMG.copy()
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 26], fill=RED); d.rectangle([0, H - 26, W, H], fill=RED)
    d.rectangle([0, 0, 26, H], fill=RED); d.rectangle([W - 26, 0, W, H], fill=RED)
    rrect(img, (560, 70, 880, 170), 8, RED)
    text_c(img, (720, 78), "FASHION", 44, WHITE, squeeze=0.8, anchor="ma")
    text_plain(img, (720, 128), "MARIO BALOTELLI", 15, WHITE, FB, anchor="ma")
    for y in (400, 630):
        d.line([(110, y), (1010, y)], fill=INK, width=2)
    d.line([(560, 170), (560, 890)], fill=INK, width=2)
    text_c(img, (140, 200), "FASHION", 230, INK, squeeze=0.72)
    text_c(img, (140, 430), "FASHION", 230, RED, squeeze=0.72)
    text_c(img, (140, 660), "FASHION", 230, INK, squeeze=0.72)
    multiply_paste(img, 2, (430, 230, 420, 640), focus_y=0.3)
    d.rectangle([1140, 0, W, H], fill=RED)
    text_c(img, (1170, 30), "45", 150, WHITE, squeeze=0.8)
    paste_photo(img, 5, (1160, 220, 260, 220), focus_y=0.2)
    paste_photo(img, 6, (1160, 460, 260, 220), focus_y=0.1)
    vtext(img, (1158, 615), "FASHION", 84, WHITE)
    text_plain(img, (1404, 980), "MADE BY", 30, WHITE, FB, anchor="ra")
    text_plain(img, (1404, 1014), "OPENMOTION", 30, WHITE, FB, anchor="ra")
    return img

def s9(p):
    img = Image.new("RGB", (W, H), (10, 10, 10))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 26], fill=RED); d.rectangle([0, H - 26, W, H], fill=RED)
    d.rectangle([0, 0, 26, H], fill=RED); d.rectangle([W - 26, 0, W, H], fill=RED)
    paste_photo(img, 3, (0, 26, W, 340), focus_y=0.2)
    paste_photo(img, 5, (0, 366, W, 340), focus_y=0.35)
    paste_photo(img, 1, (0, 706, W, 348), focus_y=0.6)
    # darken edges
    ov = Image.new("RGBA", (W, H), (10, 10, 10, 60))
    img.paste(Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB"), (0, 0))
    text_plain(img, (420, 36), "DISCIPLINE", 26, WHITE, FSR)
    text_plain(img, (880, 36), "AMBITION", 26, WHITE, FSR)
    text_c(img, (1380, 30), "45", 64, WHITE, squeeze=0.8, anchor="ra")
    for j, ln in enumerate(["INTER", "MAN CITY", "ITALY", "STRIKER", "NUMBER 45"]):
        text_plain(img, (1380, 110 + j * 28), ln, 19, WHITE, FB, anchor="ra")
    text_plain(img, (70, 430), "MADE", 90, RED_MID, FB)
    text_plain(img, (70, 520), "BY", 90, WHITE, FB)
    text_plain(img, (70, 610), "OPENMOTION", 90, RED_MID, FB)
    text_plain(img, (70, 700), "MARIO", 90, WHITE, FB)
    text_c(img, (40, 890), "FASHION", 148, RED, squeeze=0.72)
    text_plain(img, (615, 955), "Mario Balotelli", 54, WHITE, FSR)
    for j, ln in enumerate(["FOOTBALL", "FASHION", "NUMBER 45"]):
        text_plain(img, (1380, 880 + j * 34), ln, 22, WHITE, FB, anchor="ra")
    # barcode
    x = 1230
    while x < 1380:
        w_ = random.Random(x).choice([2, 3, 5])
        d.rectangle([x, 1000, x + w_, 1034], fill=WHITE)
        x += w_ + random.Random(x + 1).choice([2, 4])
    text_plain(img, (90, 60), "+", 40, (200, 200, 200))
    text_plain(img, (1300, 380), "+", 40, (200, 200, 200))
    return img

SCENES = [
    (0.0, 0.9, s1), (0.8, 1.5, s2), (2.2, 0.7, s3), (2.8, 0.7, s4),
    (3.4, 0.9, s5), (4.2, 1.3, s6), (5.4, 1.9, s7), (7.2, 1.5, s8),
    (8.6, 0.9, s9),
]

def frame_at(t):
    # find active scene (last started)
    active = None
    for start, dur, fn in SCENES:
        if start <= t < start + dur:
            active = (start, dur, fn)
    if active is None:  # gap: hold previous scene end
        prev = [s for s in SCENES if s[0] <= t]
        active = prev[-1] if prev else SCENES[0]
        start, dur, fn = active
        return zoom_crop(fn(1.0), 1.0)
    start, dur, fn = active
    p = (t - start) / dur
    return zoom_crop(fn(p), p)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="/tmp/bal_frames")
    ap.add_argument("--out", default=os.path.join(HERE, "balotelli-fashion-45.mp4"))
    ap.add_argument("--fps", type=int, default=FPS)
    ap.add_argument("--still", action="store_true", help="render keyframe stills only")
    args = ap.parse_args()
    os.makedirs(args.frames, exist_ok=True)
    n = int(DUR * args.fps)
    if args.still:
        times = [0.4, 1.5, 2.5, 3.1, 3.8, 4.8, 6.3, 7.9, 9.1]
        for t in times:
            frame_at(t).save(os.path.join(args.frames, f"still_{t:.1f}.jpg"), quality=90)
            print(f"still {t}s")
        return
    for i in range(n):
        t = i / args.fps
        frame_at(t).save(os.path.join(args.frames, f"frame_{i:04d}.png"))
        if i % 30 == 0:
            print(f"frame {i}/{n} t={t:.1f}s", flush=True)
    # encode
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ff, "-y", "-framerate", str(args.fps), "-i", os.path.join(args.frames, "frame_%04d.png"),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium",
           "-movflags", "+faststart", args.out]
    print(" ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-3000:])
        # fallback to mpeg4
        cmd2 = [ff, "-y", "-framerate", str(args.fps), "-i", os.path.join(args.frames, "frame_%04d.png"),
                "-c:v", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p", args.out]
        r2 = subprocess.run(cmd2, capture_output=True, text=True)
        print(r2.stderr[-2000:])
        if r2.returncode != 0:
            sys.exit("encode failed")
    print(f"wrote {args.out} ({os.path.getsize(args.out)//1024} KB)")

if __name__ == "__main__":
    main()
