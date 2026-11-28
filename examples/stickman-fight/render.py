#!/usr/bin/env python3
"""
STICKMAN: LAST STAND  —  a 60 second cinematic stick-man fight.

Pure Python / Pillow renderer. 1280x720, 30 fps, H.264, with a
procedurally synthesised soundtrack.

  python3 render.py --mp4 film.mp4
  python3 render.py --frame 12.5 --out f.png
  python3 render.py --sheet sheet.png
"""
import argparse, math, os, random, subprocess, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# ---------------------------------------------------------------- config
W, H = 1280, 720
FPS = 30
DUR = 60.0
GROUND = 578.0
BAR = 84                       # letterbox height
SS = 2                         # background supersample factor
BGX0, BGY0 = -200, -100        # background world origin
BGW, BGH = 1680, 920

FONT_DIR = "/usr/share/fonts/truetype/dejavu/"
def font(size, bold=True, mono=False):
    p = FONT_DIR + ("DejaVuSansMono.ttf" if mono else
                    ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"))
    try:    return ImageFont.truetype(p, int(size))
    except Exception: return ImageFont.load_default()

# palette
INK        = (5, 6, 14)
MAGENTA    = (255, 46, 136)
CYAN       = (62, 240, 255)
SODIUM     = (255, 183, 101)
A_CORE     = (228, 248, 255)
A_GLOW     = (72, 196, 255)
B_CORE     = (255, 214, 198)
B_GLOW     = (255, 96, 62)
SPARK      = (255, 236, 180)

def clamp(v, a=0.0, b=1.0): return max(a, min(b, v))
def lerp(a, b, u): return a + (b - a) * u
def smooth(u): u = clamp(u); return u*u*(3-2*u)
def ease_out(u): u = clamp(u); return 1-(1-u)**3
def ease_in(u): u = clamp(u); return u*u*u

# ---------------------------------------------------------------- poses
# Angles: 0deg = limb pointing straight down, +deg = swinging toward facing.
# foot targets: (forward offset from the hip, height above the ground)
def P(lean=10, head=0, crouch=0.28, rot=0.0, hipH=None,
      armF=(40, 110), armB=(32, 120), footF=(26, 0), footB=(-30, 0)):
    return dict(lean=lean, head=head, crouch=crouch, rot=rot, hipH=hipH,
                armF=armF, armB=armB, footF=footF, footB=footB)

POSES = {
 # --- stances
 "guard":   P(14, 0, 0.34, armF=(58, 118), armB=(46, 132), footF=(30, 0), footB=(-38, 0)),
 "stare":   P(6, 0, 0.20, armF=(24, 40),  armB=(18, 46),  footF=(24, 0), footB=(-30, 0)),
 "block":   P(9, 8, 0.40, armF=(66, 142), armB=(58, 148), footF=(24, 0), footB=(-40, 0)),
 "duck":    P(42, 22, 0.86, armF=(46, 120), armB=(40, 128), footF=(34, 0), footB=(-48, 0)),
 "dodge":   P(-24, -12, 0.44, armF=(16, 86), armB=(-6, 96), footF=(20, 0), footB=(-44, 0)),
 "tired":   P(26, 26, 0.58, armF=(10, 26), armB=(5, 30),  footF=(20, 0), footB=(-34, 0)),
 "charge":  P(34, 6, 0.42, armF=(-38, 64), armB=(-48, 62), footF=(40, 0), footB=(-52, 0)),
 "getup":   P(46, 18, 1.00, armF=(30, 66), armB=(24, 74), footF=(52, 0), footB=(-30, 0)),
 "win":     P(-4, -6, 0.06, armF=(170, 10), armB=(176, 14), footF=(22, 0), footB=(-26, 0)),
 # --- strikes
 "jab":     P(28, 0, 0.34, armF=(86, 6),  armB=(48, 130), footF=(40, 0), footB=(-44, 0)),
 "cross":   P(36, 0, 0.36, armF=(50, 132), armB=(92, 4),  footF=(42, 0), footB=(-50, 0)),
 "hook":    P(26, 4, 0.40, armF=(96, 74), armB=(40, 128), footF=(34, 0), footB=(-46, 0)),
 "upperWind": P(20, 6, 0.62, armF=(46, 118), armB=(-12, 48), footF=(30, 0), footB=(-46, 0)),
 "upperHit":  P(10, -12, 0.26, armF=(52, 120), armB=(152, 10), footF=(36, 0), footB=(-44, 0)),
 "throw":   P(24, 0, 0.32, armF=(96, 8),  armB=(60, 44), footF=(38, 0), footB=(-46, 0)),
 "feint":   P(20, 0, 0.34, armF=(72, 58), armB=(44, 126), footF=(32, 0), footB=(-40, 0)),
 # --- kicks
 "frontKick": P(-20, 0, 0.16, armF=(-34, 44), armB=(-48, 56), footF=(104, 84), footB=(-26, 0)),
 "roundhouse":P(14, 0, 0.22, armF=(-26, 34), armB=(34, 66),  footF=(116, 64), footB=(-22, 0)),
 "spinKick":  P(-6, -4, 0.16, armF=(140, 40), armB=(-70, 60), footF=(126, 104), footB=(-26, 6)),
 "jumpKick":  P(12, 0, 0.10, armF=(-30, 46), armB=(-54, 58), footF=(100, 62), footB=(-36, 40)),
 "pushKick":  P(-10, 0, 0.30, armF=(20, 60), armB=(10, 70),  footF=(86, 34),  footB=(-40, 0)),
 # --- reactions
 "hit":     P(-26, -28, 0.48, armF=(-54, 62), armB=(44, 52), footF=(16, 0), footB=(-34, 0)),
 "hitHard": P(-38, -40, 0.58, armF=(-72, 44), armB=(58, 38), footF=(22, 0), footB=(-40, 0)),
 "wallHit": P(-14, -22, 0.54, armF=(-64, 30), armB=(-76, 26), footF=(30, 0), footB=(-40, 0)),
 "fall":    P(-6, -18, 0.72, armF=(-66, 24), armB=(64, 30), footF=(34, 6), footB=(-48, 12), rot=62),
 "down":    P(0, 0, 1.0, hipH=26, armF=(-80, 16), armB=(74, 22), footF=(64, 4), footB=(-26, 2), rot=88),
 "flip":    P(0, 0, 0.55, armF=(118, 78), armB=(108, 92), footF=(44, 54), footB=(-30, 46), rot=0),
 "walk":    P(8, 0, 0.20, armF=(14, 34), armB=(-12, 34), footF=(0, 0), footB=(0, 0)),
}
POSE_KEYS = ["lean", "head", "crouch", "rot"]
LIMBS = ("armF", "armB", "footF", "footB")

def pose_params(name):
    p = POSES[name]
    d = {k: float(p[k]) for k in POSE_KEYS}
    d["hipH"] = -1.0 if p["hipH"] is None else float(p["hipH"])
    for limb in LIMBS:
        d[limb + "_a"], d[limb + "_b"] = float(p[limb][0]), float(p[limb][1])
    return d

# ---------------------------------------------------------------- choreography
def K(t, x, pose, dy=0, rot=0, f=1):
    return dict(t=t, x=x, pose=pose, dy=dy, rot=rot, f=f)

A_KEYS = [
 K(0.0, 120, "walk"), K(2.4, 330, "walk"), K(4.6, 452, "walk"), K(5.6, 470, "guard"),
 K(7.4, 492, "guard"), K(8.4, 470, "guard"),
 # exchange 1
 K(9.2, 500, "jab"),       K(9.6, 500, "guard"),
 K(10.1, 516, "cross"),    K(10.5, 516, "guard"),
 K(11.0, 528, "guard"),    K(11.35, 502, "hit", dy=0), K(11.9, 516, "guard"),
 K(12.6, 540, "roundhouse"), K(13.1, 546, "guard"),
 K(13.6, 552, "hook"),     K(14.0, 552, "guard"),
 K(14.5, 560, "guard"),    K(14.9, 534, "hit"), K(15.5, 548, "guard"),
 # B pushes back
 K(16.4, 566, "guard"),    K(16.9, 540, "hitHard"), K(17.6, 552, "guard"),
 K(18.2, 560, "dodge"),    K(18.6, 590, "frontKick"), K(19.0, 596, "guard"),
 K(19.6, 600, "tired"),    K(20.6, 596, "guard"),
 # wall slam: A is thrown into the pillar on the left
 K(21.2, 588, "hit"),      K(21.7, 470, "wallHit", dy=-46), K(22.1, 452, "wallHit"),
 K(22.6, 448, "fall", dy=-20), K(23.2, 448, "down"), K(24.2, 448, "down"),
 K(25.0, 462, "getup"), K(25.9, 486, "guard"),
 # A comes back
 K(26.6, 512, "jab"), K(27.0, 512, "guard"),
 K(27.5, 536, "cross"), K(27.9, 536, "guard"),
 K(28.4, 552, "spinKick", dy=-30, rot=360), K(29.0, 560, "guard"),
 K(29.7, 566, "guard"), K(30.3, 546, "duck"), K(30.8, 552, "guard"),
 K(31.2, 566, "flip", dy=-130, rot=360), K(31.8, 606, "jumpKick", dy=-30),
 K(32.3, 612, "guard"), K(32.8, 594, "hit"), K(33.4, 600, "guard"),
 K(34.0, 604, "guard"), K(34.6, 580, "hitHard"), K(35.0, 574, "fall", dy=-16),
 K(35.8, 574, "down"), K(37.6, 574, "down"),
 K(38.6, 586, "getup"), K(39.6, 596, "tired"), K(40.6, 600, "guard"),
 # stare-down in the rain
 K(41.4, 604, "stare"), K(43.0, 610, "stare"),
 K(43.8, 620, "feint"), K(44.2, 626, "jab"), K(44.6, 626, "guard"),
 K(45.2, 632, "guard"), K(45.7, 612, "hit"), K(46.2, 620, "guard"),
 K(46.8, 628, "upperWind"), K(47.2, 636, "upperHit"), K(47.7, 640, "guard"),
 K(48.2, 646, "guard"), K(48.7, 652, "guard"),
 # finisher
 K(49.3, 668, "spinKick", dy=-34, rot=360), K(50.0, 672, "guard"),
 K(50.6, 672, "win"), K(56.0, 672, "win"),
 K(57.0, 664, "walk", f=-1), K(60.0, 520, "walk", f=-1),
]

B_KEYS = [
 K(0.0, 1240, "walk", f=-1), K(2.4, 960, "walk", f=-1), K(4.6, 856, "walk", f=-1), K(5.6, 838, "guard", f=-1),
 K(7.4, 876, "guard", f=-1), K(8.4, 838, "guard", f=-1),
 # exchange 1
 K(9.2, 872, "block", f=-1), K(9.6, 806, "guard", f=-1),
 K(10.1, 856, "block", f=-1), K(10.5, 792, "dodge", f=-1),
 K(11.0, 840, "guard", f=-1), K(11.35, 796, "hit", f=-1), K(11.9, 782, "guard", f=-1),
 K(12.6, 836, "block", f=-1), K(13.1, 756, "hit", f=-1), K(13.6, 748, "guard", f=-1),
 K(14.0, 802, "block", f=-1), K(14.5, 740, "guard", f=-1), K(14.9, 754, "hit", f=-1), K(15.5, 744, "guard", f=-1),
 # B pushes back
 K(16.4, 794, "upperWind", f=-1), K(16.9, 726, "upperHit", f=-1), K(17.6, 728, "guard", f=-1),
 K(18.2, 782, "guard", f=-1), K(18.6, 716, "block", f=-1), K(19.0, 700, "hit", f=-1), K(19.6, 708, "guard", f=-1),
 K(20.6, 774, "guard", f=-1), K(21.2, 736, "charge", f=-1), K(21.7, 748, "throw", f=-1),
 K(22.1, 806, "guard", f=-1), K(23.2, 740, "guard", f=-1), K(25.0, 730, "guard", f=-1),
 # A comes back
 K(25.9, 776, "guard", f=-1), K(26.6, 700, "hit", f=-1), K(27.0, 694, "guard", f=-1),
 K(27.5, 744, "hit", f=-1), K(27.9, 678, "guard", f=-1),
 K(28.4, 724, "hitHard", f=-1), K(29.0, 652, "fall", f=-1),
 K(29.7, 728, "getup", f=-1), K(30.3, 676, "jumpKick", dy=-104, f=-1),
 K(30.8, 750, "guard", f=-1), K(31.2, 706, "guard", f=-1),
 K(31.8, 760, "hit", f=-1), K(32.3, 692, "guard", f=-1),
 K(32.8, 746, "roundhouse", f=-1), K(33.4, 672, "guard", f=-1),
 K(34.0, 724, "guard", f=-1), K(34.6, 660, "hitHard", f=-1), K(35.0, 652, "fall", dy=-10, f=-1),
 K(35.8, 708, "down", f=-1), K(38.6, 648, "down", f=-1),
 K(40.6, 714, "getup", f=-1), K(41.4, 668, "tired", f=-1), K(43.0, 672, "stare", f=-1),
 K(43.8, 746, "guard", f=-1), K(44.2, 690, "guard", f=-1), K(44.6, 692, "block", f=-1),
 K(45.2, 754, "guard", f=-1), K(45.7, 684, "cross", f=-1), K(46.2, 676, "guard", f=-1),
 K(46.8, 724, "guard", f=-1), K(47.2, 656, "hit", f=-1), K(47.7, 646, "guard", f=-1),
 K(48.2, 696, "guard", f=-1), K(48.7, 628, "guard", f=-1),
 K(49.3, 678, "hitHard", f=-1), K(50.0, 592, "fall", dy=-30, f=-1),
 K(50.6, 634, "down", f=-1), K(60.0, 574, "down", f=-1),
]


# ---------------------------------------------------------------- time
def warp(t):
    """Animation time. Slight slow-motion through the finisher only."""
    s, a = 49.2, 50.6
    if t <= s: return t
    slow_len = (a - s) * 2.1
    if t <= s + slow_len:
        return s + (t - s) / 2.1
    return a + (t - s - slow_len)

def rain_amount(t):
    if t < 3.0: return lerp(0.0, 0.55, t / 3.0)
    if t < 20:  return 0.55
    if t < 36:  return 0.66
    if t < 46:  return 1.0
    if t < 52:  return 0.8
    return 0.5

SPINS = []

def spin_rot(t, f):
    """Full-turn rotation, authored outside the keyframe system so it never rewinds."""
    r = 0.0
    for (who, t0, t1) in SPINS:
        if who == "A" and f > 0 or who == "B" and f < 0:
            if t0 <= t <= t1:
                u = (t - t0) / max(1e-6, t1 - t0)
                r = 360.0 * (u * u * (3 - 2 * u))
    return r

def sample_keys(keys, t):
    if t <= keys[0]["t"]: k1 = k2 = keys[0]; u = 0.0
    elif t >= keys[-1]["t"]: k1 = k2 = keys[-1]; u = 0.0
    else:
        k1, k2, u = keys[-1], keys[-1], 0.0
        for i in range(len(keys) - 1):
            if keys[i]["t"] <= t <= keys[i + 1]["t"]:
                k1, k2 = keys[i], keys[i + 1]
                u = (t - k1["t"]) / max(1e-6, k2["t"] - k1["t"])
                break
    ue = smooth(u)
    p1, p2 = pose_params(k1["pose"]), pose_params(k2["pose"])
    p = {k: lerp(p1[k], p2[k], ue) for k in p1}
    pose = k1["pose"] if u < 0.5 else k2["pose"]
    if pose == "walk":
        ph = t * 8.2
        p["footF_a"] = 34 * math.sin(ph)
        p["footF_b"] = 6 + 34 * max(0, math.sin(ph - 1.1))
        p["footB_a"] = 34 * math.sin(ph + math.pi)
        p["footB_b"] = 6 + 34 * max(0, math.sin(ph + math.pi - 1.1))
        p["armF_a"] = 12 + 20 * math.sin(ph + math.pi)
        p["armB_a"] = 12 + 20 * math.sin(ph)
        p["crouch"] = 0.16 + 0.05 * abs(math.sin(ph))
    elif pose in ("guard", "stare", "block", "feint", "charge"):
        b = math.sin(t * 5.4)
        p["crouch"] += 0.04 * b
        p["lean"] += 2.0 * b
        p["armF_a"] += 3.5 * b
        p["armB_a"] -= 3.0 * b
    elif pose == "tired":
        b = math.sin(t * 2.1)
        p["crouch"] += 0.045 * b; p["lean"] += 3.0 * b; p["head"] += 4.0 * b
    elif pose in ("down", "win"):
        p["crouch"] += 0.02 * math.sin(t * 2.6 + 1.0)
    x = lerp(k1["x"], k2["x"], ue)
    y = lerp(k1["dy"], k2["dy"], ue)
    f = k1["f"] if u < 0.5 else k2["f"]
    return dict(p=p, x=x, dy=y, rot=spin_rot(t, f), f=f, pose=pose)

# ---------------------------------------------------------------- skeleton
LEG_U, LEG_L = 50.0, 50.0
TORSO, NECK, ARM_U, ARM_L, HEAD_R = 70.0, 26.0, 42.0, 40.0, 16.0

def ik2(hip, foot, l1, l2, f):
    dx, dy = foot[0] - hip[0], foot[1] - hip[1]
    d = math.hypot(dx, dy)
    d = max(abs(l1 - l2) + 0.5, min(l1 + l2 - 0.5, d))
    if d < 1e-6: d = 1e-6
    ux, uy = dx / d, dy / d
    a = (d * d + l1 * l1 - l2 * l2) / (2 * d)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    px, py = uy * f, -ux * f          # perpendicular, knee toward facing
    return (hip[0] + ux * a + px * h, hip[1] + uy * a + py * h)

def skeleton(s):
    p, f = s["p"], s["f"]
    hip_h = p["hipH"] if p["hipH"] > 0 else 96.0 - 34.0 * p["crouch"]
    hip = (s["x"], GROUND + s["dy"] - hip_h)
    lean = math.radians(p["lean"])
    shoulder = (hip[0] + f * math.sin(lean) * TORSO, hip[1] - math.cos(lean) * TORSO)
    hl = math.radians(p["lean"] + p["head"])
    head = (shoulder[0] + f * math.sin(hl) * NECK, shoulder[1] - math.cos(hl) * NECK)

    def limb(origin, ang, bend, l1, l2):
        a = math.radians(ang + p["lean"] * 0.5)
        ex, ey = origin[0] + f * math.sin(a) * l1, origin[1] + math.cos(a) * l1
        a2 = math.radians(ang + p["lean"] * 0.5 + bend)
        return (ex, ey), (ex + f * math.sin(a2) * l2, ey + math.cos(a2) * l2)

    elbowF, handF = limb(shoulder, p["armF_a"], p["armF_b"], ARM_U, ARM_L)
    elbowB, handB = limb(shoulder, p["armB_a"], p["armB_b"], ARM_U, ARM_L)
    footF = (hip[0] + f * p["footF_a"], GROUND + s["dy"] - p["footF_b"])
    footB = (hip[0] + f * p["footB_a"], GROUND + s["dy"] - p["footB_b"])
    kneeF = ik2(hip, footF, LEG_U, LEG_L, f)
    kneeB = ik2(hip, footB, LEG_U, LEG_L, f)

    pts = dict(hip=hip, shoulder=shoulder, head=head,
               elbowF=elbowF, handF=handF, elbowB=elbowB, handB=handB,
               kneeF=kneeF, footF=footF, kneeB=kneeB, footB=footB)
    rot = math.radians(s["rot"])
    if abs(rot) > 0.005:
        pivot = (hip[0], hip[1] + 24)
        c, sn = math.cos(rot), math.sin(rot)
        for k, v in list(pts.items()):
            dx, dy = v[0] - pivot[0], v[1] - pivot[1]
            pts[k] = (pivot[0] + dx * c - dy * sn, pivot[1] + dx * sn + dy * c)
    return pts

# ================================================================ choreography
# Positions are DERIVED so strikes actually make contact.
# A faces right, B faces left. For a strike, we solve the hip separation
# from the attacker's posed limb tip and the victim's posed body.

TIP = {"jab": ("handF", "hit"), "cross": ("handF", "hit"), "hook": ("handF", "hit"),
       "upperHit": ("handF", "hitHard"), "frontKick": ("footF", "hit"),
       "roundhouse": ("footF", "hit"), "spinKick": ("footF", "hitHard"),
       "jumpKick": ("footF", "hit"), "throw": ("handF", "wallHit"),
       "pushKick": ("footF", "hitHard")}

BEATS = []      # (t, who, pose, dy, rot, f, x_override)
CONTACTS = []   # solved strike contacts
DUST = []
A_KEYS, B_KEYS = [], []
IMPACTS = []
CHAPTERS = [
    (6.2,  "I",   "THE STANDOFF"),
    (21.9, "II",  "NO WAY OUT"),
    (36.5, "III", "THE LAST STAND"),
]
LIGHTNING = [38.2, 40.0, 46.4]


def add_beat(t, who, pose, dy=0, rot=0, f=None, x=None):
    if f is None:
        f = 1 if who == "A" else -1
    BEATS.append(dict(t=t, who=who, pose=pose, dy=dy, rot=rot, f=f, x=x))

def add_spin(t, who, pose, dur=0.26, **kw):
    """A spin kick: the body turns a full 360 across this window."""
    f = kw.get("f", 1 if who == "A" else -1)
    x = kw.get("x")
    add_beat(t, who, "guard", f=f, x=x)
    add_beat(t + dur, who, pose, f=f, x=x, dy=kw.get("dy", 0))
    add_beat(t + dur + 0.30, who, "guard", f=f, x=x)
    SPINS.append((who, t, t + dur))

def add_hold(t, who, pose, dur=0.35, **kw):
    """A beat plus one that resets the pose, so a single pose can be seen."""
    add_beat(t, who, pose, **kw)
    add_beat(t + dur, who, "guard", **{k: v for k, v in kw.items() if k in ("f", "x")})

def add_hit(t, att, vic, att_pose, vic_pose, strength, kind, contact="chest", margin=0.0):
    CONTACTS.append(dict(t=t, att=att, vic=vic, ap=att_pose, vp=vic_pose,
                         s=strength, kind=kind, contact=contact, margin=margin))

# ------------------------------------------------------------------ the fight
# 0-6      walk-in
add_beat(0.0, "A", "walk"); add_beat(2.4, "A", "walk"); add_beat(4.6, "A", "walk")
add_beat(5.6, "A", "guard")
add_beat(0.0, "B", "walk"); add_beat(2.4, "B", "walk"); add_beat(4.6, "B", "walk")
add_beat(5.6, "B", "guard")

# 6-9.2    standoff
add_beat(7.4, "A", "guard"); add_beat(7.4, "B", "guard")
add_beat(8.4, "A", "guard"); add_beat(8.4, "B", "guard")

# 9.2-11.4  A opens with a jab, then a cross
add_beat(9.2, "A", "jab"); add_beat(9.2, "B", "block")
add_hit(9.35, "A", "B", "jab", "block", 1, "punch")
add_beat(9.55, "A", "guard"); add_beat(9.55, "B", "guard")
add_beat(10.2, "A", "cross"); add_beat(10.2, "B", "hit")
add_hit(10.45, "A", "B", "cross", "hit", 2, "punch")
add_beat(10.85, "A", "guard"); add_beat(10.85, "B", "guard")

# 11.4-12.6  B answers
add_beat(11.8, "B", "cross"); add_beat(11.8, "A", "hit")
add_hit(12.05, "B", "A", "cross", "hit", 2, "punch")
add_beat(12.4, "B", "guard"); add_beat(12.4, "A", "guard")

# 12.6-14.4  roundhouse to the ribs
add_beat(13.2, "A", "roundhouse"); add_beat(13.2, "B", "hit")
add_hit(13.42, "A", "B", "roundhouse", "hit", 2, "kick")
add_beat(13.8, "A", "guard"); add_beat(13.8, "B", "guard")

# 14.4-17.4  hook, then B's uppercut lands
add_beat(15.0, "A", "hook"); add_beat(15.0, "B", "block")
add_hit(15.18, "A", "B", "hook", "block", 1, "punch")
add_beat(15.45, "A", "guard"); add_beat(15.45, "B", "guard")
add_beat(16.2, "B", "upperWind")
add_beat(16.85, "B", "upperHit"); add_beat(16.85, "A", "hitHard")
add_hit(16.95, "B", "A", "upperHit", "hitHard", 3, "punch")
add_beat(17.3, "B", "guard"); add_beat(17.3, "A", "guard")

# 17.4-20.2  A's front kick puts B on the floor
add_beat(18.1, "A", "frontKick"); add_beat(18.1, "B", "hit")
add_hit(18.3, "A", "B", "frontKick", "hit", 2, "kick")
add_beat(18.6, "A", "guard")
add_beat(18.7, "B", "getup"); add_beat(19.6, "B", "tired")

# 20.2-23.2  B hurls A into the pillar
add_beat(20.7, "B", "charge")
add_beat(21.35, "B", "throw"); add_beat(21.5, "A", "wallHit", dy=-38, x=372)
add_hit(21.55, "B", "A", "throw", "wallHit", 3, "slam")
add_beat(22.1, "A", "wallHit", dy=-12, x=372)
add_beat(22.7, "A", "fall", dy=-3, x=372)
add_beat(23.2, "A", "down", x=372)
add_beat(21.9, "B", "guard")

# 23.2-25.4  A gets up
add_beat(24.2, "A", "getup", x=372); add_beat(25.4, "A", "guard")

# 25.4-29.4  A comes back hot
add_beat(26.4, "A", "jab"); add_beat(26.4, "B", "hit")
add_hit(26.6, "A", "B", "jab", "hit", 2, "punch")
add_beat(26.9, "A", "guard"); add_beat(26.9, "B", "guard")
add_spin(27.68, "A", "spinKick", dur=0.32, dy=-26)
add_beat(28.0, "B", "hitHard")
add_hit(27.99, "A", "B", "spinKick", "hitHard", 3, "kick")
add_beat(28.5, "A", "guard"); add_beat(28.5, "B", "fall")
add_beat(29.2, "B", "getup")

# 29.4-32.4  A flips over B and lands a jump kick
add_beat(30.2, "A", "duck")
add_beat(30.2, "B", "jumpKick", dy=-96)
add_beat(30.7, "B", "guard")
add_beat(31.1, "A", "flip", dy=-140, rot=360)
add_beat(31.6, "A", "jumpKick", dy=-22); add_beat(31.6, "B", "hit")
add_hit(31.75, "A", "B", "jumpKick", "hit", 2, "kick")
add_beat(32.0, "A", "guard"); add_beat(32.0, "B", "guard")

# 32.4-35.6  trade; B's roundhouse drops A
add_beat(33.0, "A", "hook"); add_beat(33.0, "B", "block")
add_hit(33.15, "A", "B", "hook", "block", 1, "punch")
add_beat(33.4, "A", "guard"); add_beat(33.4, "B", "guard")
add_beat(33.9, "B", "roundhouse"); add_beat(33.9, "A", "hitHard")
add_hit(34.1, "B", "A", "roundhouse", "hitHard", 3, "kick")
add_beat(34.6, "A", "fall", dy=-6)
add_beat(35.2, "A", "down")

# 35.2-38.0  B stands over him as the storm peaks
add_beat(36.0, "B", "tired"); add_beat(38.0, "B", "tired")

# 38.0-41.2  the stare-down
add_beat(39.2, "A", "getup"); add_beat(41.0, "A", "stare")
add_beat(39.6, "B", "stare")

# 41.2-43.2  slow, deliberate close
add_beat(42.2, "A", "walk"); add_beat(43.0, "A", "guard")
add_beat(42.2, "B", "guard")

# 43.2-46.0  flurry
add_beat(43.8, "A", "jab"); add_beat(43.8, "B", "block")
add_hit(43.95, "A", "B", "jab", "block", 1, "punch")
add_beat(44.15, "A", "guard"); add_beat(44.15, "B", "guard")
add_beat(45.1, "B", "cross"); add_beat(45.1, "A", "hit")
add_hit(45.3, "B", "A", "cross", "hit", 2, "punch")
add_beat(45.5, "B", "guard"); add_beat(45.5, "A", "guard")

# 46.0-48.0  uppercut
add_beat(46.5, "A", "upperWind")
add_beat(47.1, "A", "upperHit"); add_beat(47.1, "B", "hitHard")
add_hit(47.3, "A", "B", "upperHit", "hitHard", 3, "punch")
add_beat(47.6, "A", "guard"); add_beat(47.6, "B", "guard")

# 48.0-50.4  THE FINISHER
add_beat(48.6, "A", "guard")
add_spin(49.02, "A", "spinKick", dur=0.34, dy=-34)
add_beat(49.35, "B", "hitHard")
add_hit(49.34, "A", "B", "spinKick", "hitHard", 3, "finish")
add_beat(49.8, "A", "guard"); add_beat(50.5, "A", "win")

# 50.4-60  aftermath
add_beat(49.9, "B", "fall", dy=-22); add_beat(50.6, "B", "down")
add_beat(56.0, "A", "win")
add_beat(57.2, "A", "walk", f=1); add_beat(60.0, "A", "walk", f=1)

DUST += [(23.0, 372), (35.2, 520), (50.4, 700)]

# ================================================================ solve
def _pose_pts(pose, f, dy=0.0, x=0.0, rot=0.0):
    return skeleton(dict(p=pose_params(pose), x=x, dy=dy, rot=rot, f=f, pose=pose))

def _tip_off(pose, f):
    pts = _pose_pts(pose, f)
    limb = TIP.get(pose, ("handF", None))[0]
    return pts[limb][0] - pts["hip"][0]

def _target_off(pose, f, contact):
    pts = _pose_pts(pose, f)
    if contact == "head":
        return pts["head"][0] - pts["hip"][0]
    return ((pts["shoulder"][0] + pts["hip"][0]) / 2) - pts["hip"][0]

def solve_spacing():
    """Attach a solved A->B hip separation to every contact frame."""
    for c in CONTACTS:
        att_f = 1 if c["att"] == "A" else -1
        vic_f = 1 if c["vic"] == "A" else -1
        tip = _tip_off(c["ap"], att_f)
        tgt = _target_off(c["vp"], vic_f, c["contact"])
        # A is on the left.  Attacker's tip must meet the victim's target.
        #   A strikes:  xa + tipA = xb + tgtB   ->  gap = tipA - tgtB
        #   B strikes:  xb + tipB = xa + tgtA   ->  gap = tgtA - tipB
        gap = (tip - tgt) if c["att"] == "A" else (tgt - tip)
        if c["ap"] in ("roundhouse", "hook"):
            gap -= 10.0
        c["sep"] = max(34.0, gap - c["margin"])
        c["t"] = c["t"]

solve_spacing()

# world x for every fighter event: contacts pin the pair, walks are authored
# ------------------------------------------------------------------ staging
# A's ground track (authored), plus the gap to B (authored + contact locks).
# B.x = A.x + gap  ->  the pair can never cross.
A_TRACK = [
    (0.0, 150), (2.4, 300), (4.6, 430), (5.6, 470), (9.0, 474), (13.0, 486),
    (17.0, 496), (19.0, 506), (20.9, 512), (21.5, 372), (23.2, 372), (24.0, 372),
    (25.6, 470), (29.4, 520), (32.0, 560), (35.2, 578), (38.5, 578), (41.0, 590),
    (46.0, 604), (48.4, 616), (50.6, 620), (56.0, 620), (57.0, 612), (60.0, 430),
]

def _track(keys, t):
    if t <= keys[0][0]: return keys[0][1]
    if t >= keys[-1][0]: return keys[-1][1]
    for i in range(len(keys) - 1):
        (t0, v0), (t1, v1) = keys[i], keys[i + 1]
        if t0 <= t <= t1:
            u = (t - t0) / max(1e-6, t1 - t0)
            return v0 + (v1 - v0) * smooth(u)
    return keys[-1][1]

def gap_track():
    """Authored gap curve, anchored exactly on every solved contact."""
    anchors = [(0.0, 960.0), (2.4, 700.0), (4.6, 500.0), (5.6, 330.0)]
    for c in sorted(CONTACTS, key=lambda c: c["t"]):
        anchors.append((c["t"], c["sep"]))
    anchors += [(52.4, 230.0), (60.0, 226.0)]
    # de-duplicate times, keep last
    seen = {}
    for t, v in anchors: seen[t] = v
    return sorted(seen.items())

GAP_TRACK = gap_track()

def build_sequence():
    gap_pts = GAP_TRACK
    keys = {"A": [], "B": []}
    for e in sorted(BEATS, key=lambda e: (e["t"], e["who"])):
        xa = _track(A_TRACK, e["t"]) if e["x"] is None else float(e["x"])
        if e["who"] == "A":
            x = xa
        else:
            x = xa + _track(gap_pts, e["t"])
        keys[e["who"]].append(dict(t=e["t"], x=x, pose=e["pose"],
                                   dy=e["dy"], rot=e["rot"], f=e["f"]))
    IMPACTS.clear()
    for c in CONTACTS:
        IMPACTS.append((c["t"], c["vic"], c["s"], c["kind"]))
    return keys["A"], keys["B"]

def build_sequence():
    # contacts override the gap at their exact frame
    locks = sorted(CONTACTS, key=lambda c: c["t"])
    gap_locks = [(c["t"], c["sep"]) for c in locks if c["sep"] > 0]

    def gap_at(t):
        """Authored gap, blended toward solved contact gaps near their time."""
        base = _track(GAP_TRACK, t)
        best = None
        for (ct, cs) in gap_locks:
            d = abs(t - ct)
            if d < 0.55:
                w = smooth(1 - d / 0.55)
                cand = (w, cs)
                if best is None or w > best[0]: best = cand
        if best:
            return lerp(base, best[1], best[0])
        return base

    # A's track also needs the contact-locked offsets to line up with B
    keys = {"A": [], "B": []}
    for e in sorted(BEATS, key=lambda e: (e["t"], e["who"])):
        xa = _track(A_TRACK, e["t"]) if e["x"] is None else float(e["x"])
        if e["who"] == "A":
            x = xa
        else:
            x = xa + gap_at(e["t"])
        keys[e["who"]].append(dict(t=e["t"], x=x, pose=e["pose"],
                                   dy=e["dy"], rot=e["rot"], f=e["f"]))
    # after the finish, B is knocked away and stays down
    for k in keys["B"]:
        if 50.4 <= k["t"]:
            k["x"] = 700 + (k["x"] - k["x"]) + 96 * smooth(clamp((k["t"] - 50.4) / 0.9))
    IMPACTS.clear()
    for c in CONTACTS:
        IMPACTS.append((c["t"], c["vic"], c["s"], c["kind"]))
    return keys["A"], keys["B"]

A_KEYS, B_KEYS = build_sequence()


# ---------------------------------------------------------------- camera
def _smooth_track(a, radius):
    if radius < 1: return a
    k = np.ones(radius * 2 + 1) / (radius * 2 + 1)
    pad = np.pad(a, radius, mode="edge")
    return np.convolve(pad, k, mode="valid")

def build_camera(n):
    """Continuous autoframe values; the shot planner uses these as a base."""
    cx, cy, zs = np.zeros(n), np.zeros(n), np.zeros(n)
    for i in range(n):
        t = warp(i / FPS)
        sa = sample_keys(A_KEYS, t); sb = sample_keys(B_KEYS, t)
        pa, pb = skeleton(sa), skeleton(sb)
        sep = abs(pa["hip"][0] - pb["hip"][0])
        mid = (pa["hip"][0] + pb["hip"][0]) / 2
        z = 1280.0 / (sep + 880.0)
        cx[i] = mid + 20
        cy[i] = 452
        zs[i] = clamp(z, 1.0, 1.30)
    cx = _smooth_track(cx, 16); cy = _smooth_track(cy, 16); zs = _smooth_track(zs, 12)
    return cx, cy, zs

# ---------------------------------------------------------------- shots
# (start, end, size, who, cy_offset, zoom_boost)
#   size: "wide" | "med" | "cu" | "pod"
SHOTS = [
    (0.0,  5.0,  "wide", "both", 10,  0.00),
    (5.0,  8.2,  "med",  "both", 6,   0.00),
    (8.2,  11.9, "med",  "A",    -4,  0.04),
    (11.9, 13.6, "med",  "both", 6,   0.00),
    (13.6, 15.8, "cu",   "B",    -6,  0.02),
    (15.8, 17.7, "med",  "both", 6,   0.00),
    (17.7, 20.4, "med",  "A",    -4,  0.04),
    (20.4, 21.4, "med",  "both", 12,  0.08),
    (21.4, 23.4, "med",  "A",    10,  0.06),
    (23.4, 25.9, "cu",   "A",    22,  0.06),
    (25.9, 28.1, "med",  "both", 6,   0.00),
    (28.1, 30.2, "med",  "B",    -6,  0.03),
    (30.2, 31.8, "med",  "both", 4,   0.02),
    (31.8, 33.6, "wide", "both", 2,   0.00),
    (33.6, 35.6, "cu",   "A",    0,   0.04),
    (35.6, 38.0, "wide", "B",    18,  0.04),
    (38.0, 41.6, "wide", "both", 12,  0.00),
    (41.6, 43.6, "cu",   "both", -2,  0.03),
    (43.6, 46.0, "med",  "both", 4,   0.02),
    (46.0, 47.8, "cu",   "B",    -8,  0.04),
    (47.8, 48.9, "med",  "both", 2,   0.02),
    (48.9, 50.4, "med",  "B",    0,   0.06),
    (50.4, 51.6, "cu",   "A",    -8,  0.02),
    (51.6, 53.0, "wide", "A",    16,  0.00),
    (53.0, 61.0, "wide", "both", 14,  0.00),
]
# zoom targets: wide 1.03 / med 1.28 / cu 1.85 / pod 2.75 (before per-shot boost)
SIZE_ZOOM = {"wide": 1.00, "med": 1.12, "cu": 1.30, "pod": 1.7}

def shot_at(t):
    for (a, b, size, who, dy, boost) in SHOTS:
        if a <= t < b:
            return (size, who, dy, boost, a, b)
    return ("wide", "both", 10, 0.0, 0.0, 61.0)

def camera_state(i, t):
    if CAM is None: return Cam(640, 432, 1.0)
    cx, cy, zs = CAM
    j = min(max(i, 0), len(cx) - 1)
    base_x = cx[j]; base_z = zs[j]
    size, who, dy, boost, t0, t1 = shot_at(t)
    ptA = skeleton(sample_keys(A_KEYS, t))["hip"]
    ptB = skeleton(sample_keys(B_KEYS, t))["hip"]
    if who == "both":
        tx = (ptA[0] + ptB[0]) / 2
    elif who == "A":
        tx = ptA[0]
    else:
        tx = ptB[0]
    # keep the pair inside frame: subject framing is a gentle bias only
    pair_mid = (ptA[0] + ptB[0]) / 2
    tx = lerp(pair_mid, tx, 0.22 if who != "both" else 0.10)
    if 21.4 <= t < 23.6: tx -= 26.0
    tz = SIZE_ZOOM[size] + boost
    # during fast moves push in a touch
    shake_x = shake_y = 0.0
    punch = 0.0
    for (it, victim, s_, kind) in IMPACTS:
        age = t - it
        if 0 <= age < 0.55:
            amp = (5 + 4 * s_) * math.exp(-age * 8.0) / tz
            shake_x += amp * math.sin(age * 78 + it * 11) * 1.2
            shake_y += amp * math.cos(age * 66) * 0.9
            punch += 0.022 * s_ * math.exp(-age * 5.0)
    shake_x += math.sin(t * 0.9) * 1.1 / tz
    shake_y += math.cos(t * 0.7) * 0.8 / tz
    # handheld drift
    shake_x += math.sin(t * 0.31 + 1.2) * 3.2 / tz
    shake_y += math.sin(t * 0.23 + 0.4) * 2.2 / tz
    return Cam(tx, 452 + dy, clamp(tz + punch, 0.98, 3.0), shake_x, shake_y)

# ---------------------------------------------------------------- background
def vgrad(w, h, top, bot):
    u = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    top = np.array(top, np.float32); bot = np.array(bot, np.float32)
    arr = top + (bot - top) * u
    return np.repeat(arr, w, axis=1).astype(np.uint8)

def blur_rgba(img, r): return img.filter(ImageFilter.GaussianBlur(r))

def make_bg():
    """World-space alley set: brick end wall, side walls in perspective, wet ground."""
    bw, bh = BGW * SS, BGH * SS
    def wx(x): return (x - BGX0) * SS
    def wy(y): return (y - BGY0) * SS
    def box(x0, y0, x1, y1): return [wx(x0), wy(y0), wx(x1), wy(y1)]

    base = Image.fromarray(vgrad(bw, bh, (7, 9, 22), (24, 18, 32)), "RGB").convert("RGBA")
    d = ImageDraw.Draw(base)

    # -------- sky + haze behind the buildings
    sky = Image.new("RGBA", (bw, bh), (0, 0, 0, 0)); sd = ImageDraw.Draw(sky)
    sd.ellipse(box(-500, 120, 1800, 620), fill=(96, 64, 150, 40))
    sd.ellipse(box(-300, 300, 1000, 600), fill=(255, 90, 150, 20))
    sd.ellipse(box(700, 340, 1900, 620), fill=(60, 170, 255, 22))
    base.alpha_composite(sky.filter(ImageFilter.GaussianBlur(80 * SS)))

    rng = random.Random(21)
    # -------- distant skyline (beyond the alley end wall)
    x = BGX0 - 20
    while x < BGX0 + BGW:
        bwid = rng.randint(60, 140); bhei = rng.randint(120, 300)
        top = 430 - bhei
        d.rectangle(box(x, top, x + bwid, 430), fill=(13, 15, 34, 255))
        for yy in range(int(top) + 14, 420, 22):
            for xx in range(int(x) + 8, int(x + bwid) - 8, 18):
                if rng.random() < 0.26:
                    d.rectangle(box(xx, yy, xx + 6, yy + 9),
                                fill=rng.choice([(62, 70, 120), (52, 60, 104), (92, 74, 112)]) + (255,))
        x += bwid + rng.randint(2, 16)
    base = base.filter(ImageFilter.GaussianBlur(1.5 * SS))
    d = ImageDraw.Draw(base)

    # =========================================================
    # ALLEY SHELL: end wall at the far end, two side walls receding.
    # Vanishing area is around x 400..1120, y 130..470.
    # =========================================================
    BRCK = (30, 22, 30); BRCK2 = (46, 34, 40); MORTAR = (12, 10, 18)
    ground_y = 470

    # --- far end wall (fills the gap between the two side walls)
    d.polygon([(wx(300), wy(-100)), (wx(1180), wy(-100)),
               (wx(1180), wy(ground_y)), (wx(300), wy(ground_y))], fill=BRCK)
    # brick courses on the end wall
    for by in range(-100, ground_y, 24):
        off = 0 if ((by + 100) // 24) % 2 == 0 else 30
        for bx in range(300 + off - 60, 1180, 60):
            d.rectangle(box(bx + 2, by + 3, bx + 56, by + 20), fill=BRCK2 + (255,))
    # end-wall vertical buttresses for depth
    for bx in (300, 1180):
        d.rectangle(box(bx, -100, bx + 24, ground_y), fill=(19, 15, 23, 255))
    # a lit doorway in the far wall
    d.rectangle(box(700, 344, 856, ground_y), fill=(10, 9, 17, 255))
    d.rectangle(box(712, 356, 844, ground_y), fill=(38, 26, 24, 255))
    door = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(door).rectangle(box(708, 350, 848, ground_y), fill=(255, 140, 70, 60))
    base.alpha_composite(door.filter(ImageFilter.GaussianBlur(22 * SS)))
    d = ImageDraw.Draw(base)

    # --- left side wall (perspective wedge, dark, close to camera)
    d.polygon([(wx(BGX0 - 200), wy(-100)), (wx(300), wy(-100)),
               (wx(300), wy(ground_y)), (wx(BGX0 - 200), wy(640))], fill=(17, 13, 21, 255))
    # --- right side wall
    d.polygon([(wx(1180), wy(-100)), (wx(BGX0 + BGW + 200), wy(-100)),
               (wx(BGX0 + BGW + 200), wy(640)), (wx(1180), wy(ground_y))], fill=(15, 12, 20, 255))
    # ---- the pillar the hero gets slammed into
    PX0, PX1 = 330, 432
    d.rectangle(box(PX0, -100, PX1, 660), fill=(9, 8, 14, 255))
    d.rectangle(box(PX1 - 4, -100, PX1, 660), fill=(46, 52, 78, 255))
    d.rectangle(box(PX0, -100, PX0 + 4, 660), fill=(4, 4, 9, 255))
    for sy in range(-100, 660, 74):
        d.rectangle(box(PX0, sy, PX1, sy + 4), fill=(5, 5, 10, 255))
        d.line([(wx(PX0), wy(sy + 4)), (wx(PX1), wy(sy + 4))], fill=(58, 62, 92, 110), width=int(1.4 * SS))
    st = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(st).rectangle(box(PX1 - 26, -100, PX1 - 6, 660), fill=(110, 160, 255, 40))
    base.alpha_composite(st.filter(ImageFilter.GaussianBlur(7 * SS)))
    # graffiti-ish poster on the pillar
    d.rectangle(box(352, 300, 410, 392), fill=(62, 32, 38, 255))
    d.line([(wx(357), wy(338)), (wx(405), wy(314))], fill=(190, 62, 72, 255), width=int(3 * SS))
    d.line([(wx(357), wy(360)), (wx(405), wy(336))], fill=(190, 62, 72, 255), width=int(3 * SS))

    # perspective "brick" streaks along the side walls
    for i in range(16):
        u = i / 15.0
        lx = lerp(BGX0 - 200, 300, u ** 0.7)
        ly0 = lerp(-100, -100, u); ly1 = lerp(640, ground_y, u ** 0.7)
        d.line([(wx(lx), wy(ly0)), (wx(lx), wy(ly1))], fill=(11, 9, 16, 255), width=int(2 * SS))
        rx = lerp(1180, BGX0 + BGW + 200, u ** 0.7)
        d.line([(wx(rx), wy(ly0)), (wx(rx), wy(ly1))], fill=(10, 8, 15, 255), width=int(2 * SS))

    # --- sky slot above the alley (rain falls through this)
    d.polygon([(wx(300), wy(-100)), (wx(1180), wy(-100)), (wx(1180), wy(150)), (wx(300), wy(150))],
              fill=(9, 11, 26, 255))
    sky2 = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(sky2).polygon(
        [(wx(300), wy(-100)), (wx(1180), wy(-100)), (wx(1180), wy(170)), (wx(300), wy(170))],
        fill=(70, 40, 120, 90))
    base.alpha_composite(sky2.filter(ImageFilter.GaussianBlur(40 * SS)))

    # =========================================================
    # WET GROUND
    # =========================================================
    for y in range(ground_y, BGH + BGY0):
        u = (y - ground_y) / float(BGH + BGY0 - ground_y)
        c = (int(lerp(26, 9, u)), int(lerp(26, 9, u)), int(lerp(40, 14, u)))
        d.line([(0, wy(y)), (bw, wy(y))], fill=c + (255,))
    d.line([(0, wy(ground_y)), (bw, wy(ground_y))], fill=(38, 34, 52, 255), width=int(2 * SS))
    # kerb line + drain
    d.line([(0, wy(492)), (bw, wy(492))], fill=(20, 18, 30, 150), width=int(2 * SS))
    # wet streaks
    rngw = random.Random(31)
    for _ in range(140):
        gx = rngw.uniform(BGX0, BGX0 + BGW)
        gy0 = rngw.uniform(ground_y + 6, 720)
        ln = rngw.uniform(20, 120)
        a = int(rngw.uniform(8, 26))
        d.line([(wx(gx), wy(gy0)), (wx(gx), wy(gy0 + ln))], fill=(120, 145, 190, a), width=int(SS))
    # puddles
    for (pxx, pw, ph) in [(520, 320, 34), (940, 250, 28), (210, 200, 24), (760, 160, 18)]:
        d.ellipse(box(pxx - pw // 2, GROUND + 5, pxx + pw // 2, GROUND + 5 + ph), fill=(26, 30, 52, 160))
        d.arc(box(pxx - pw // 2, GROUND + 5, pxx + pw // 2, GROUND + 5 + ph), 195, 345,
              fill=(104, 120, 168, 105), width=int(1.6 * SS))

    # =========================================================
    # NEON: signs, lamp, cables
    # =========================================================
    signs = [("DOJO", 232, 236, MAGENTA, 36), ("BAR", 1074, 214, CYAN, 42)]
    for (txt, sx, sy, col, size) in signs:
        fnt = font(size * SS)
        tw = d.textlength(txt, font=fnt)
        layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
        px, py = wx(sx) - tw / 2, wy(sy)
        ld.text((px, py), txt, font=fnt, fill=col + (255,))
        g1 = layer.filter(ImageFilter.GaussianBlur(7 * SS))
        g2 = layer.filter(ImageFilter.GaussianBlur(28 * SS))
        tint1 = Image.new("RGBA", (bw, bh), col + (255,)); tint1.putalpha(g1.split()[3].point(lambda v: int(v * 0.9)))
        tint2 = Image.new("RGBA", (bw, bh), col + (255,)); tint2.putalpha(g2.split()[3].point(lambda v: int(v * 0.55)))
        base.alpha_composite(tint2); base.alpha_composite(tint1); base.alpha_composite(layer)
        # white-hot tube core
        core = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        ImageDraw.Draw(core).text((px, py), txt, font=fnt, fill=(255, 250, 255, 190))
        base.alpha_composite(core)
        # mount bar
        d.line([(wx(sx) - tw / 2 - 26 * SS, wy(sy + size + 8)),
                (wx(sx) + tw / 2 + 26 * SS, wy(sy + size + 8))], fill=(50, 44, 60, 255), width=int(3 * SS))
    # vertical HOTEL sign on the right wall
    d.rectangle(box(1196, 286, 1240, 424), fill=(12, 11, 20, 235))
    d.rectangle(box(1196, 286, 1240, 424), outline=(52, 44, 62, 255), width=int(2 * SS))
    for i, ch in enumerate("HOTEL"):
        fnt = font(19 * SS)
        tw = d.textlength(ch, font=fnt)
        lay = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        ImageDraw.Draw(lay).text((wx(1218) - tw / 2, wy(294 + i * 25)), ch, font=fnt,
                                 fill=(255, 196, 96, 255))
        base.alpha_composite(lay.filter(ImageFilter.GaussianBlur(7 * SS)))
        base.alpha_composite(lay)

    # overhead cables
    for (x0, y0, x1, y1, sag) in [(300, 120, 1180, 96, 34), (300, 150, 1180, 138, 22)]:
        pts = []
        for i in range(26):
            u = i / 25.0
            pts.append((wx(lerp(x0, x1, u)), wy(lerp(y0, y1, u) + math.sin(u * math.pi) * sag)))
        d.line(pts, fill=(6, 6, 12, 255), width=int(2.6 * SS))

    # street lamp with a real cone
    lx = 1010
    d.line([(wx(lx), wy(300)), (wx(lx), wy(470))], fill=(62, 58, 74, 255), width=int(8 * SS))
    d.line([(wx(lx + 2), wy(300)), (wx(lx + 2), wy(470))], fill=(104, 96, 116, 255), width=int(2 * SS))
    d.line([(wx(lx), wy(300)), (wx(lx + 54), wy(300))], fill=(62, 58, 74, 255), width=int(5 * SS))
    cone = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(cone).polygon([(wx(lx + 54), wy(304)), (wx(lx - 90), wy(600)), (wx(lx + 230), wy(600))],
                                 fill=(255, 190, 110, 34))
    base.alpha_composite(cone.filter(ImageFilter.GaussianBlur(26 * SS)))
    lg = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(lg).ellipse(box(lx + 26, 286, lx + 84, 318), fill=(255, 210, 140, 255))
    base.alpha_composite(lg.filter(ImageFilter.GaussianBlur(14 * SS)))
    d.ellipse(box(lx + 32, 290, lx + 78, 312), fill=(255, 236, 200, 255))

    # neon reflection on the wet ground
    refl = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    for (txt, sx, sy, col, size) in signs:
        fnt = font(size * SS)
        tw = d.textlength(txt, font=fnt)
        tmp = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((wx(sx) - tw / 2, wy(GROUND + 4)), txt, font=fnt, fill=col + (255,))
        tmp = tmp.filter(ImageFilter.GaussianBlur(6 * SS))
        # vertical smear upward + stronger
        smear = tmp.copy()
        for k in range(1, 7):
            s2 = tmp.filter(ImageFilter.GaussianBlur((5 + k * 4) * SS))
            s2.putalpha(s2.split()[3].point(lambda v: int(v * 0.55)))
            smear.alpha_composite(s2, (0, k * 5 * SS))
        smear.putalpha(smear.split()[3].point(lambda v: int(v * 0.42)))
        refl.alpha_composite(smear)
    base.alpha_composite(refl)

    # out-of-focus foreground silhouettes
    fg = Image.new("RGBA", (bw, bh), (0, 0, 0, 0)); fd = ImageDraw.Draw(fg)
    fd.rectangle(box(-200, 470, 60, 720), fill=(3, 4, 10, 255))
    fd.rectangle(box(40, 430, 86, 720), fill=(3, 4, 10, 255))
    fd.rectangle(box(1230, 468, 1280, 720), fill=(3, 4, 10, 255))
    fd.ellipse(box(1200, 430, 1330, 486), fill=(4, 5, 12, 255))
    base.alpha_composite(fg.filter(ImageFilter.GaussianBlur(6 * SS)))

    # vertical darkening: strong at the top, a pool of light in the action band
    grad = Image.new("L", (1, bh), 0); px = grad.load()
    for y in range(bh):
        wyv = y / SS + BGY0
        top = clamp((250 - wyv) / 340.0) * 130
        bottom = clamp((wyv - 640) / 160.0) * 90
        px[0, y] = int(max(top, bottom))
    dark = Image.new("RGBA", (bw, bh), (0, 0, 0, 255)); dark.putalpha(grad.resize((bw, bh)))
    base.alpha_composite(dark)
    # ---- coloured light pools on the wet ground (sodium lamp + neon spill)
    pool = Image.new("RGBA", (bw, bh), (0, 0, 0, 0)); pd = ImageDraw.Draw(pool)
    pd.ellipse(box(860, 500, 1260, 760), fill=(255, 170, 96, 62))     # sodium
    pd.ellipse(box(70, 500, 420, 760), fill=(255, 46, 136, 34))       # magenta spill
    pd.ellipse(box(820, 500, 1200, 740), fill=(62, 240, 255, 22))     # cyan spill
    base.alpha_composite(pool.filter(ImageFilter.GaussianBlur(56 * SS)))

    # ---- grade: cool crushed shadows, warm highlights, gentle S-curve
    arr = np.asarray(base.convert("RGB"), np.float32) / 255.0
    arr = np.clip(arr * 1.16, 0, 1) ** 1.34
    lum = arr.mean(axis=2, keepdims=True)
    shadow_tint = np.array([0.72, 0.86, 1.22], np.float32)   # multiply toward teal-blue
    high_tint   = np.array([1.10, 1.02, 0.92], np.float32)   # multiply toward amber
    w = np.clip((lum - 0.10) / 0.45, 0, 1)
    tint = shadow_tint * (1 - w) + high_tint * w
    arr = np.clip(arr * tint, 0, 1)
    arr = np.clip(arr + (arr - 0.32) * 0.22 * (1 - np.abs(arr - 0.32) * 2.2), 0, 1)
    return Image.fromarray((arr * 255).astype(np.uint8), "RGB")

BG = make_bg()
CAM = None

# ---------------------------------------------------------------- drawing utils
def new_layer(): return Image.new("RGBA", (W, H), (0, 0, 0, 0))

def screen_over(base_rgb, layer, strength=1.0):
    arr = np.asarray(layer, dtype=np.float32)
    a = arr[..., 3:4] / 255.0 * strength
    src = arr[..., :3] * a
    b = np.asarray(base_rgb.convert("RGB") if base_rgb.mode != "RGB" else base_rgb,
                   dtype=np.float32)
    out = 255.0 - (255.0 - b) * (255.0 - src) / 255.0
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")

def spaced(s):
    return " ".join(list(s.replace(" ", "\u2009")))

def text_tile(txt, fnt, color, alpha=255, spacing=False):
    t = spaced(txt) if spacing else txt
    tmp = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    tw = ImageDraw.Draw(tmp).textlength(t, font=fnt)
    asc, desc = fnt.getmetrics()
    tile = Image.new("RGBA", (int(tw) + 8, asc + desc + 8), (0, 0, 0, 0))
    ImageDraw.Draw(tile).text((4, 4), t, font=fnt, fill=tuple(color) + (255,))
    if alpha < 255:
        tile.putalpha(tile.split()[3].point(lambda v: int(v * alpha / 255)))
    return tile

def stamp_center(base, y, txt, fnt, color, alpha=255, spacing=False):
    tile = text_tile(txt, fnt, color, alpha, spacing)
    base.alpha_composite(tile, (int((W - tile.width) / 2), int(y)))

# ---------------------------------------------------------------- fighter
def draw_fighter(base, s, core, glow, t, headband=False, scarf=False, ghost=0.0, cam=None):
    pts = skeleton(s)
    f = s["f"]
    P_ = {k: cam.pt(v) for k, v in pts.items()} if cam is not None else dict(pts)
    zoom = cam.z if cam is not None else 1.0

    layer = new_layer(); d = ImageDraw.Draw(layer)
    lw = lambda v: max(1, int(round(v * zoom)))
    def seg(a, b, w, col):
        d.line([a, b], fill=col, width=lw(w), joint="curve")
        r = lw(w) / 2.0
        for p in (a, b):
            d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=col)

    body = [(P_["hip"], P_["shoulder"], 8.0),
            (P_["shoulder"], P_["elbowF"], 5.6), (P_["elbowF"], P_["handF"], 5.2),
            (P_["shoulder"], P_["elbowB"], 5.6), (P_["elbowB"], P_["handB"], 5.2),
            (P_["hip"], P_["kneeF"], 6.4), (P_["kneeF"], P_["footF"], 6.0),
            (P_["hip"], P_["kneeB"], 6.4), (P_["kneeB"], P_["footB"], 6.0)]
    ga = int(66 * (1 - ghost))
    gcol = tuple(glow) + (ga,)
    # wide soft glow (heat around the body)
    for a, b, w in body:
        d.line([a, b], fill=gcol, width=lw(w * 3.4), joint="curve")
    hx, hy = P_["head"]; hr = lw(HEAD_R)
    d.ellipse([hx - hr - lw(9), hy - hr - lw(9), hx + hr + lw(9), hy + hr + lw(9)],
              outline=gcol, width=lw(14))
    # tight glow
    gcol2 = tuple(glow) + (int(120 * (1 - ghost)),)
    for a, b, w in body:
        d.line([a, b], fill=gcol2, width=lw(w * 1.9), joint="curve")
    d.ellipse([hx - hr - lw(4), hy - hr - lw(4), hx + hr + lw(4), hy + hr + lw(4)],
              outline=gcol2, width=lw(7))
    # core
    ccol = tuple(core) + (255,)
    for a, b, w in body:
        seg(a, b, w, ccol)
    d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], outline=ccol, width=lw(4.6))
    # rim light on the leading edge
    rim = (255, 255, 255, 120)
    d.arc([hx - hr, hy - hr, hx + hr, hy + hr], -70 if f > 0 else 110, 70 if f > 0 else 250,
          fill=rim, width=lw(2.4))
    # eye
    ex = hx + f * hr * 0.34
    d.ellipse([ex - lw(2.4), hy - lw(3.0), ex + lw(2.4), hy + lw(3.0)], fill=ccol)

    if headband:
        band = (255, 60, 74, 255)
        d.arc([hx - hr, hy - hr, hx + hr, hy + hr], 196, 344, fill=band, width=lw(5))
        ph = t * 9.0
        x0, y0 = hx - f * hr, hy - lw(3)
        for k in range(3):
            nx = x0 - f * lw(9) * (k + 1)
            ny = y0 + lw(3) * (k + 1) + math.sin(ph + k * 0.9) * lw(3.2) + lw(2)
            seg((x0, y0), (nx, ny), 4.2, band)
            x0, y0 = nx, ny
    if scarf:
        scol = (255, 54, 74, 235)
        sh = P_["shoulder"]; hd = P_["head"]
        ph = t * 7.0
        x0 = sh[0] - f * lw(2); y0 = lerp(sh[1], hd[1], 0.55)
        for k in range(4):
            nx = x0 - f * lw(13) + math.sin(ph + k * 1.1) * lw(2.4)
            ny = y0 + lw(3) + math.sin(ph * 0.8 + k) * lw(3.4)
            seg((x0, y0), (nx, ny), 4.6 - k * 0.75, scol)
            x0, y0 = nx, ny

    if ghost > 0:
        layer.putalpha(layer.split()[3].point(lambda v: int(v * (1 - ghost))))
    base.alpha_composite(layer)
    return P_

# ---------------------------------------------------------------- effects
def draw_impact(layer, cx, cy, age, strength, kind, s_scale=1.0):
    """Bright additive flash: hot core, radial spikes and a thin shock ring."""
    if age < 0 or age > 0.30: return
    u = age / 0.30
    hot = (1 - u) ** 1.8 * (0.6 + 0.4 * strength)
    R = (16 + 44 * ease_out(u)) * (0.75 + 0.22 * strength) * s_scale
    d = ImageDraw.Draw(layer)
    rng = random.Random(int(cx) * 7 + int(cy))
    # spikes
    n = 7 if strength < 3 else 11
    for i in range(n):
        ang = i * 2 * math.pi / n + rng.uniform(-0.22, 0.22)
        r1 = R * 0.30
        r2 = R * (0.95 + 0.5 * rng.random())
        w = max(1, int(round(3.2 * s_scale * (1 - u) ** 1.5)))
        d.line([(cx + math.cos(ang) * r1, cy + math.sin(ang) * r1),
                (cx + math.cos(ang) * r2, cy + math.sin(ang) * r2)],
               fill=SPARK + (int(255 * hot),), width=w)
    # expanding thin ring
    rr = R * (0.45 + 1.0 * ease_out(u))
    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
              outline=(255, 240, 205, int(70 * hot)), width=max(1, int(1.5 * s_scale)))
    # hot core
    cr = R * (0.42 * (1 - u) + 0.10)
    d.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=(255, 252, 240, int(255 * hot)))
    # debris
    for i in range(7):
        ang = rng.uniform(0, 2 * math.pi)
        sp = rng.uniform(0.6, 1.7)
        px = cx + math.cos(ang) * (R * 0.3 + 150 * u * sp)
        py = cy + math.sin(ang) * (R * 0.3 + 100 * u) + 320 * u * u * sp
        rad = max(1.0, 2.4 * (1 - u) * s_scale)
        d.ellipse([px - rad, py - rad, px + rad, py + rad],
                  fill=(255, 214, 150, int(235 * (1 - u) ** 1.5)))

def draw_dust(layer, cx, cy, age, s_scale=1.0):
    if age < 0 or age > 1.1: return
    u = age / 1.1
    d = ImageDraw.Draw(layer)
    for i in range(6):
        ox = (i - 2.5) * 26 * s_scale * (0.5 + u)
        oy = -abs(i - 2.5) * 7 * s_scale * u
        r = (14 + 46 * u) * s_scale
        a = int(70 * (1 - u) ** 2)
        d.ellipse([cx + ox - r, cy + oy - r * .6, cx + ox + r, cy + oy + r * .6],
                  fill=(176, 186, 214, a))

def draw_sparks(layer, cx, cy, age, s_scale=1.0):
    if age < 0 or age > 0.7: return
    rng = random.Random(int(cx) + 991)
    d = ImageDraw.Draw(layer)
    for i in range(14):
        ang = rng.uniform(-math.pi, math.pi)
        sp = rng.uniform(180, 520)
        u = age
        px = cx + math.cos(ang) * sp * u * s_scale
        py = cy + math.sin(ang) * sp * u * s_scale + 700 * u * u
        a = int(255 * clamp(1 - age / 0.7))
        rr = max(1.0, 2.6 * s_scale)
        d.line([(px, py), (px - math.cos(ang) * 12 * s_scale, py - math.sin(ang) * 12 * s_scale)],
               fill=(255, 218, 150, a), width=max(1, int(2 * s_scale)))

# ---------------------------------------------------------------- camera object
class Cam:
    def __init__(self, cx, cy, z, sx=0.0, sy=0.0):
        self.cx, self.cy, self.z, self.sx, self.sy = cx, cy, z, sx, sy
    def pt(self, p):
        return ((p[0] - self.cx) * self.z + W / 2 + self.sx,
                (p[1] - self.cy) * self.z + H / 2 + self.sy)
    def sc(self, v): return v * self.z


# ---------------------------------------------------------------- frame
def make_post():
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.72)) ** 2)
    vig = np.clip(1.0 - 0.75 * np.clip(r - 0.42, 0, 1) ** 1.5, 0, 1).astype(np.float32)[..., None]
    rng = np.random.default_rng(7)
    grain = rng.normal(0, 5.2, (H + 32, W + 32)).astype(np.float32)
    return vig, grain

VIG, GRAIN = make_post()

def render_frame(t_real, frame_idx=0):
    t = warp(t_real)
    sA = sample_keys(A_KEYS, t); sB = sample_keys(B_KEYS, t)
    cam = camera_state(frame_idx, t)

    # --- background crop
    vw, vh = W / cam.z, H / cam.z
    left = (cam.cx - vw / 2 + cam.sx / cam.z - BGX0) * SS
    top = (cam.cy - vh / 2 + cam.sy / cam.z - BGY0) * SS
    box = (left, top, left + vw * SS, top + vh * SS)
    box = (max(0, min(box[0], BGW * SS - vw * SS - 1)),
           max(0, min(box[1], BGH * SS - vh * SS - 1)),
           0, 0)
    box = (box[0], box[1], box[0] + vw * SS, box[1] + vh * SS)
    scene = BG.resize((W, H), Image.BILINEAR, box=box)

    # --- far rain
    amt = rain_amount(t)
    scene = draw_rain(scene, t, amt, cam, near=False)
    scene_rgba = scene.convert("RGBA")

    # --- neon halo: additive bloom pinned to each sign (clamped into frame)
    fl = new_layer()
    flick = 0.05 if (int(t * 13) % 23 == 0) else 0.26
    for (sx, sy, col, txt, size, anchor) in [
            (232, 236, MAGENTA, "DOJO", 36, "left"),
            (1074, 214, CYAN, "BAR", 42, "right")]:
        px, py = cam.pt((sx, sy))
        fnt = font(max(10, size * cam.z), bold=True)
        tile = text_tile(txt, fnt, col, 255)
        # keep the sign on screen during push-ins
        x = int(px - tile.width / 2)
        x = max(24, min(W - tile.width - 24, x))
        y = int(py)
        y = max(BAR + 14, min(H - BAR - tile.height - 14, y))
        fl.alpha_composite(tile, (x, y))
    fl = fl.filter(ImageFilter.GaussianBlur(max(3.0, float(7 * cam.z))))
    fl.putalpha(fl.split()[3].point(lambda v: int(v * flick)))
    scene_rgba = Image.alpha_composite(scene_rgba, fl)

    # --- contact shadows first so fighters read as grounded
    shadow = new_layer()
    for key, s_ in (("A", sA), ("B", sB)):
        pp = skeleton(s_)
        cp = cam.pt((pp["hip"][0], GROUND + s_["dy"]))
        draw_contact_shadow(shadow, cp[0], cp[1] + 2, 46 * cam.z, 120 if s_["pose"] != "down" else 170)
    scene_rgba = Image.alpha_composite(scene_rgba, shadow)

    # --- fighters into their own layer
    flayer = new_layer()
    spdA = abs(sA["x"] - sample_keys(A_KEYS, t - 0.06)["x"]) * 16
    spdB = abs(sB["x"] - sample_keys(B_KEYS, t - 0.06)["x"]) * 16
    for s, col, gl, hb, sf, spd in [(sA, A_CORE, A_GLOW, True, False, spdA),
                                    (sB, B_CORE, B_GLOW, False, True, spdB)]:
        if s["pose"] in ("jab", "cross", "hook", "upperHit", "frontKick",
                         "roundhouse", "spinKick", "jumpKick", "wallHit", "flip"):
            n = 3 if spd > 6 else 2
            for gi in range(n, 0, -1):
                gs = dict(s); gs["x"] = s["x"] - s["f"] * 15 * gi / n
                draw_fighter(flayer, gs, col, gl, t, hb, sf, ghost=0.62 - 0.1 * gi, cam=cam)
    ptsA = draw_fighter(flayer, sA, A_CORE, A_GLOW, t, True, False, 0.0, cam)
    ptsB = draw_fighter(flayer, sB, B_CORE, B_GLOW, t, False, False, 0.0, cam)

    # --- reflection on the wet ground
    gy = cam.pt((640, GROUND))[1]
    if gy < H + 260:
        band_top = int(clamp(gy, 0, H))
        band = flayer.crop((0, band_top, W, min(H, band_top + int(250 * cam.z))))
        if band.height > 2:
            refl = band.transpose(Image.FLIP_TOP_BOTTOM)
            refl = refl.filter(ImageFilter.GaussianBlur(4))
            refl = refl.resize((W, band.height), Image.BILINEAR)
            mask = Image.new("L", (W, band.height), 0)
            md = ImageDraw.Draw(mask)
            for yy in range(band.height):
                v = int(80 * (1 - yy / band.height) ** 1.6)
                md.line([(0, yy), (W, yy)], fill=v)
            refl.putalpha(Image.composite(refl.split()[3], Image.new("L", refl.size, 0), mask))
            scene_rgba.alpha_composite(refl, (0, band_top))

    # --- composite fighters + bloom
    base_rgb = scene_rgba.convert("RGB")
    bloom = flayer.filter(ImageFilter.GaussianBlur(11))
    base_rgb = screen_over(base_rgb, bloom, 0.55)
    base_rgb = screen_over(base_rgb, flayer.filter(ImageFilter.GaussianBlur(2.5)), 0.25)
    scene_rgba = Image.alpha_composite(base_rgb.convert("RGBA"), flayer)

    # --- impacts / dust / sparks (screen space)
    fx = new_layer()
    for (it, victim, s, kind) in IMPACTS:
        age = t - it
        if not (-0.06 <= age < 1.2): continue
        pts = ptsA if victim == "A" else ptsB
        if age < 0.3:
            cx = (pts["head"][0] + pts["shoulder"][0]) / 2
            cy = (pts["head"][1] + pts["shoulder"][1]) / 2 + 10 * cam.z
        else:
            cx = (pts["head"][0] + pts["shoulder"][0]) / 2
            cy = (pts["head"][1] + pts["shoulder"][1]) / 2 + 10 * cam.z
        draw_impact(fx, cx, cy, age, s, kind, cam.z)
        draw_sparks(fx, cx, cy, age, cam.z)
    for (dt, dx) in DUST:
        p = cam.pt((dx, GROUND))
        draw_dust(fx, p[0], p[1], t - dt, cam.z)
    scene_rgba.alpha_composite(fx)

    # --- speed lines
    if 49.3 <= t <= 50.2 or 28.4 <= t <= 28.9 or 31.2 <= t <= 31.8:
        sl = new_layer(); sd = ImageDraw.Draw(sl)
        for i in range(14):
            yy = 120 + i * 34
            xx = int((i * 173 + t * 1500) % (W + 300)) - 150
            sd.line([(xx, yy), (xx + 150, yy)], fill=(255, 255, 255, 26), width=2)
        scene_rgba.alpha_composite(sl)

    # --- ground splashes, near rain, foreground bokeh
    spl = new_layer()
    draw_splashes(spl, t, amt, cam, 110)
    scene_rgba = Image.alpha_composite(scene_rgba, spl)
    scene_rgba = draw_rain(scene_rgba, t, amt, cam, near=True)
    scene_rgba = draw_bokeh(scene_rgba, t, cam)

    # --- lightning
    flash = 0.0
    for lt in LIGHTNING:
        age = t_real - lt
        if 0 <= age < 0.30:
            flash = max(flash, 0.30 * (1 - age / 0.30))
            if age < 0.10:
                bl = new_layer(); bd = ImageDraw.Draw(bl)
                rng = random.Random(int(lt * 100))
                x, y = 980, 60
                path = [(x, y)]
                while y < 420:
                    x += rng.randint(-26, 26); y += rng.randint(24, 46)
                    path.append((x, y))
                bd.line(path, fill=(226, 236, 255, 235), width=3, joint="curve")
                bd.line([(p[0] + 2, p[1]) for p in path], fill=(150, 200, 255, 90), width=9)
                scene_rgba.alpha_composite(bl.filter(ImageFilter.GaussianBlur(0.6)))

    for (it, victim, s, kind) in IMPACTS:
        age = t - it
        if 0 <= age < 0.22 and s >= 3:
            flash = max(flash, 0.16 * (1 - age / 0.22))

    img = scene_rgba.convert("RGB")
    if flash > 0:
        f = np.asarray(img, np.float32)
        # screen-style lift: brightens without flattening to white
        f = 255 - (255 - f) * (1 - flash * 0.55)
        img = Image.fromarray(np.clip(f, 0, 255).astype(np.uint8), "RGB")

    # --- post
    arr = np.asarray(img, np.float32)
    arr *= VIG
    # grain
    ox, oy = (frame_idx * 7) % 32, (frame_idx * 11) % 32
    arr += GRAIN[oy:oy + H, ox:ox + W][..., None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")

    # chromatic aberration on big hits
    ab = 0
    for (it, v, s, kind) in IMPACTS:
        age = t - it
        if 0 <= age < 0.18 and s >= 3: ab = max(ab, 3 * (1 - age / 0.18))
    if ab >= 1:
        a = np.asarray(img)
        r = np.roll(a[..., 0], int(ab), axis=1)
        b = np.roll(a[..., 2], -int(ab), axis=1)
        img = Image.fromarray(np.dstack([r, a[..., 1], b]).astype(np.uint8), "RGB")

    dr = ImageDraw.Draw(img, "RGBA")
    # --- chapter title cards (full-frame inserts)
    for (ct, num, title) in CHAPTERS:
        age = t_real - ct
        if 0 <= age < 2.9:
            a = clamp(min(age / 0.35, (2.9 - age) / 0.55))
            layer = new_layer()
            ld = ImageDraw.Draw(layer)
            # black band + thin rules
            cy0 = 176
            band = int(66 * a)
            ld.rectangle([0, cy0 - band, W, cy0 + band], fill=(2, 3, 8, int(232 * a)))
            ld.rectangle([0, cy0 - band, W, cy0 - band + 2], fill=(255, 70, 90, int(170 * a)))
            ld.rectangle([0, cy0 + band - 2, W, cy0 + band], fill=(255, 70, 90, int(170 * a)))
            stamp_center(layer, cy0 - 46, "CHAPTER " + num, font(15, mono=True), (255, 120, 120), int(235 * a), spacing=True)
            stamp_center(layer, cy0 - 20, title, font(50), (255, 255, 255), int(255 * a), spacing=True)
            img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
            dr = ImageDraw.Draw(img, "RGBA")

    if 1.1 <= t_real < 4.4:
        a = int(255 * min(1, (t_real - 1.1) / 0.6, (4.4 - t_real) / 0.6))
        layer = new_layer()
        stamp_center(layer, 108, "NEON ALLEY  —  2:47 AM", font(16, mono=True), (188, 198, 230), a, spacing=True)
        img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
        dr = ImageDraw.Draw(img, "RGBA")

    if 0.5 <= t_real < 2.6:
        a = int(255 * min(1, (t_real - 0.5) / 0.5, (2.6 - t_real) / 0.5))
        layer = new_layer()
        stamp_center(layer, 168, "STICKMAN", font(58), (255, 255, 255), a, spacing=True)
        stamp_center(layer, 236, "L A S T   S T A N D", font(17, mono=True), (255, 170, 150), a)
        img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
        dr = ImageDraw.Draw(img, "RGBA")

    # finale title
    if t_real >= 53.0:
        u = clamp((t_real - 53.0) / 1.4)
        a = int(255 * u)
        ov = Image.new("RGBA", (W, H), (4, 5, 12, int(168 * u)))
        img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
        layer = new_layer()
        stamp_center(layer, 226, "STICKMAN", font(76), (255, 255, 255), a, spacing=True)
        ld = ImageDraw.Draw(layer)
        wbar = int(150 * u)
        ld.rectangle([W // 2 - wbar, 332, W // 2 + wbar, 335], fill=(255, 84, 74, a))
        stamp_center(layer, 350, "LAST STAND", font(40), (255, 206, 190), a, spacing=True)
        stamp_center(layer, 424, "A 60-SECOND CINEMATIC FIGHT", font(15, mono=True),
                     (176, 188, 222), int(a * 0.85), spacing=True)
        stamp_center(layer, 622, "OPENMOTION   •   1280 x 720   •   30 FPS", font(12, mono=True),
                     (110, 120, 158), int(a * 0.8))
        img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")

    # letterbox + fades
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, 0, W, BAR], fill=(0, 0, 0))
    dr.rectangle([0, H - BAR, W, H], fill=(0, 0, 0))
    if t_real < 1.0:
        ov = Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (1 - t_real / 1.0))))
        img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
    if t_real > 58.0:
        ov = Image.new("RGBA", (W, H), (0, 0, 0, int(255 * clamp((t_real - 58.0) / 2.0))))
        img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
    return img

# ---------------------------------------------------------------- rain
RAIN_SEED = random.Random(1234)
DROPS = [(RAIN_SEED.random(), RAIN_SEED.random(), RAIN_SEED.random(),
          RAIN_SEED.random()) for _ in range(520)]

def draw_rain(img, t, amt, cam, near=False):
    if amt <= 0.01: return img
    layer = new_layer(); d = ImageDraw.Draw(layer)
    if near:
        n = int(70 * amt); cols = (176, 200, 240); alpha = 74; wdt = 2; spd = 1500
        xoff = cam.sx * 0.9
    else:
        n = int(260 * amt); cols = (150, 175, 220); alpha = 58; wdt = 1; spd = 1050
        xoff = cam.sx * 0.4
    for i in range(n):
        rx, ry, rs, rl = DROPS[i]
        x = (rx * (W + 300) + t * 130 * (0.6 + rs) + xoff) % (W + 300) - 150
        y = (ry * (H + 400) + t * spd * (0.55 + rs * 0.9)) % (H + 300) - 150
        ln = (34 if near else 17) * (0.6 + rl * 0.9) * (1.0 + (cam.z - 1) * 0.35)
        d.line([(x, y), (x - ln * 0.16, y + ln)], fill=cols + (alpha,), width=wdt)
    return Image.alpha_composite(img.convert("RGBA"), layer)

BOKEH = [(random.Random(9).random(), random.Random(i).random(), random.Random(i * 3).random())
         for i in range(14)]

def draw_contact_shadow(layer, cx, cy, w, a=110):
    """Soft ellipse under a fighter so they sit on the ground."""
    if a <= 0: return
    d = ImageDraw.Draw(layer)
    for k, mul in enumerate((1.0, 0.7, 0.42)):
        ww = w * mul
        hh = max(3.0, ww * 0.16)
        d.ellipse([cx - ww, cy - hh, cx + ww, cy + hh],
                  fill=(0, 0, 0, int(a * (0.5 if k else 0.7))))

def draw_splashes(layer, t, amt, cam, n=90):
    """Rings where raindrops land on the wet ground."""
    if amt <= 0.02: return
    d = ImageDraw.Draw(layer)
    for i in range(int(n * amt)):
        rng = random.Random(i * 31 + 5)
        period = 0.42 + rng.random() * 0.5
        phase = rng.random() * period
        age = (t + phase) % period
        x = rng.uniform(-60, W + 60)
        z = rng.uniform(0.0, 1.0) ** 2            # more near the lens
        y = cam.pt((640, GROUND))[1] + z * (H - cam.pt((640, GROUND))[1]) * 1.15
        if y > H - BAR: continue
        u = age / period
        r = (2 + 9 * u) * (1.0 + z * 1.6) * cam.z
        a = int(80 * (1 - u) ** 2 * (0.4 + amt * 0.6))
        if a <= 2: continue
        d.ellipse([x - r, y - r * 0.34, x + r, y + r * 0.34],
                  outline=(176, 198, 235, a), width=1)

def draw_bokeh(img, t, cam):
    layer = new_layer(); d = ImageDraw.Draw(layer)
    for i, (bx, by, bs) in enumerate(BOKEH):
        x = (bx * (W + 400) + t * 90 * (0.5 + bs)) % (W + 400) - 200 + cam.sx * 1.4
        y = (by * (H + 500) + t * 2100 * (0.4 + bs)) % (H + 400) - 200
        r = 8 + bs * 20
        d.ellipse([x - r, y - r * 2.6, x + r, y + r * 2.6], fill=(190, 210, 245, 12))
    layer = layer.filter(ImageFilter.GaussianBlur(9))
    return Image.alpha_composite(img.convert("RGBA"), layer)

# ---------------------------------------------------------------- audio
SR = 44100

def _env(n, a=0.01, d=0.2, s=0.0, r=0.1):
    e = np.zeros(n, np.float32)
    na, nd, nr = int(a * SR), int(d * SR), int(r * SR)
    na = min(na, n); nd = min(nd, max(0, n - na)); nr = min(nr, max(0, n - na - nd))
    e[:na] = np.linspace(0, 1, na, endpoint=False) if na else 0
    if nd: e[na:na + nd] = np.linspace(1, 0.25, nd, endpoint=False)
    e[na + nd:] = np.linspace(0.25, 0, n - na - nd) if n - na - nd > 0 else 0
    return e

def build_audio(path, n_frames):
    n = int(DUR * SR)
    rng = np.random.default_rng(3)
    out = np.zeros(n, np.float32)
    tt = np.arange(n) / SR

    # rain bed: filtered noise, rising through the storm
    noise = rng.standard_normal(n).astype(np.float32)
    k = np.ones(40, np.float32) / 40
    rain = np.convolve(noise, k, mode="same")
    rain *= (0.06 + 0.10 * np.clip((tt - 34) / 8, 0, 1)) * (1 - np.clip((tt - 52) / 6, 0, 1) * 0.6)
    out += rain

    # low drone that swells
    for f, amp in [(55, 0.05), (82.5, 0.03), (110, 0.02)]:
        sw = 0.6 + 0.4 * np.sin(2 * np.pi * tt / 17)
        out += amp * sw * np.sin(2 * np.pi * f * tt) * np.clip(tt / 4, 0, 1) * (1 - np.clip((tt - 55) / 5, 0, 1))
    # tension pulse
    for b in np.arange(6, 52, 1.2):
        i0 = int(b * SR); ln = int(0.18 * SR)
        if i0 + ln < n:
            e = np.exp(-np.linspace(0, 6, ln))
            out[i0:i0 + ln] += 0.05 * e * np.sin(2 * np.pi * 60 * np.arange(ln) / SR)

    def add(sig, at, gain=1.0):
        i0 = int(at * SR)
        if i0 >= n: return
        ln = min(len(sig), n - i0)
        out[i0:i0 + ln] += gain * sig[:ln]

    for (it, victim, s, kind) in IMPACTS:
        # low thump
        ln = int(0.45 * SR)
        f0, f1 = (150, 45) if kind != "finish" else (110, 32)
        fr = np.linspace(f0, f1, ln)
        thump = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-np.linspace(0, 5, ln))
        add(thump.astype(np.float32), it, 0.30 + 0.10 * s)
        # crack
        ln2 = int(0.18 * SR)
        crack = rng.standard_normal(ln2).astype(np.float32) * np.exp(-np.linspace(0, 9, ln2))
        if kind in ("punch", "slam", "finish"):
            add(crack, it, 0.22 + 0.06 * s)
        # whoosh before the hit
        lw = int(0.22 * SR)
        w = rng.standard_normal(lw).astype(np.float32)
        w = np.convolve(w, np.ones(9) / 9, mode="same")
        w *= np.sin(np.linspace(0, np.pi, lw)) ** 2
        add(w, it - 0.20, 0.10)

    for lt in LIGHTNING:
        ln = int(0.9 * SR)
        rum = rng.standard_normal(ln).astype(np.float32)
        rum = np.convolve(rum, np.ones(120) / 120, mode="same")
        rum *= np.exp(-np.linspace(0, 3.2, ln))
        add(rum, lt + 0.12, 0.30)

    # finisher slow-motion riser
    ln = int(3.2 * SR)
    ris = np.sin(2 * np.pi * np.cumsum(np.linspace(80, 480, ln)) / SR).astype(np.float32)
    ris *= np.linspace(0, 1, ln) ** 2 * 0.05
    add(ris, 46.0, 1.0)

    out = np.tanh(out * 1.25)
    out *= 0.92 / max(1e-6, np.max(np.abs(out)))
    fade = np.ones(n, np.float32)
    fi = int(0.6 * SR)
    fade[:fi] = np.linspace(0, 1, fi); fade[-int(2.2 * SR):] = np.linspace(1, 0, int(2.2 * SR))
    out *= fade
    st = np.stack([out, np.roll(out, 26) * 0.96], axis=1)
    pcm = (np.clip(st, -1, 1) * 32767).astype(np.int16)
    import wave
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

# ---------------------------------------------------------------- cli
def main():
    global CAM
    ap = argparse.ArgumentParser()
    ap.add_argument("--mp4", default=None)
    ap.add_argument("--frame", type=float, default=None)
    ap.add_argument("--out", default="frame.png")
    ap.add_argument("--sheet", default=None)
    ap.add_argument("--audio", action="store_true")
    args = ap.parse_args()

    if args.frame is not None:
        CAM = build_camera(int(DUR * FPS) + 2)
        render_frame(args.frame, int(args.frame * FPS)).save(args.out)
        print("saved", args.out); return

    if args.sheet:
        CAM = build_camera(int(DUR * FPS) + 2)
        times = [1.5, 3.5, 5.5, 9.4, 11.6, 13.4, 16.2, 18.9, 21.9, 24.5,
                 28.6, 31.9, 35.2, 39.0, 42.0, 45.9, 49.5, 50.8, 54.5, 58.0]
        cols = 5; rows = (len(times) + cols - 1) // cols
        tw, th = 400, 225
        sheet = Image.new("RGB", (cols * tw, rows * th), (0, 0, 0))
        for i, t in enumerate(times):
            fr = render_frame(t, int(t * FPS)).resize((tw, th), Image.LANCZOS)
            sheet.paste(fr, ((i % cols) * tw, (i // cols) * th))
        sheet.save(args.sheet); print("saved", args.sheet); return

    if args.mp4:
        import imageio.v2 as imageio
        n = int(DUR * FPS)
        CAM = build_camera(n + 2)
        tmp = tempfile.mkdtemp()
        silent = os.path.join(tmp, "silent.mp4")
        writer = imageio.get_writer(silent, fps=FPS, codec="libx264", quality=8,
                                    macro_block_size=None,
                                    ffmpeg_params=["-pix_fmt", "yuv420p", "-crf", "18",
                                                   "-preset", "medium", "-movflags", "+faststart"])
        for i in range(n):
            writer.append_data(np.asarray(render_frame(i / FPS, i)))
            if i % 120 == 0: print(f"frame {i}/{n}  t={i/FPS:.1f}s", flush=True)
        writer.close()
        print("video done, muxing audio…", flush=True)
        wav = os.path.join(tmp, "audio.wav")
        build_audio(wav, n)
        import imageio_ffmpeg
        ff = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([ff, "-y", "-i", silent, "-i", wav, "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "192k", "-shortest",
                        "-movflags", "+faststart", args.mp4],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("saved", args.mp4); return
    ap.print_help()

if __name__ == "__main__":
    main()
