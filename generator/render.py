"""Render 15-second vertical story videos (notebook-card design, slow piano).

usage: python3 generator/render.py posts/2026-10-17
Renders video.mp4 + thumb.jpg for every story.json below the given paths that has no video.mp4.
"""
import glob, json, math, os, random, re, subprocess, sys, tempfile, zlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.io import wavfile
from scipy.signal import fftconvolve

W, H, FPS, DUR = 1080, 1920, 30, 15
SITE = "blogig.site"
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts") + "/"
F_BOLD = FONT_DIR + "LiberationSans-Bold.ttf"
F_REG = FONT_DIR + "LiberationSans-Regular.ttf"

# ---------------------------------------------------------------- palettes
THEMES = [
    # page top, page bottom, paper, paper edge, border, text, red, highlight, tabs
    dict(top=(236, 230, 218), bot=(214, 190, 150), paper=(246, 240, 228), edge=(232, 222, 202),
         border=(150, 98, 60), text=(22, 22, 22), red=(190, 30, 30), hl=(255, 236, 80),
         tabs=[(214, 92, 160), (240, 140, 40), (140, 100, 220)]),
    dict(top=(226, 234, 242), bot=(170, 192, 214), paper=(250, 251, 253), edge=(228, 234, 242),
         border=(70, 96, 130), text=(20, 24, 30), red=(196, 28, 44), hl=(255, 232, 90),
         tabs=[(60, 150, 220), (240, 90, 90), (250, 190, 50)]),
    dict(top=(244, 230, 232), bot=(214, 168, 176), paper=(253, 246, 246), edge=(240, 224, 226),
         border=(140, 70, 86), text=(26, 20, 22), red=(186, 24, 52), hl=(255, 234, 100),
         tabs=[(120, 190, 130), (230, 120, 160), (250, 200, 80)]),
    dict(top=(232, 238, 226), bot=(178, 196, 160), paper=(248, 249, 240), edge=(230, 234, 216),
         border=(84, 110, 70), text=(22, 26, 20), red=(184, 34, 28), hl=(255, 230, 70),
         tabs=[(230, 110, 60), (90, 160, 210), (200, 90, 170)]),
    dict(top=(238, 232, 244), bot=(186, 172, 206), paper=(250, 248, 253), edge=(232, 226, 242),
         border=(96, 74, 130), text=(24, 20, 30), red=(192, 26, 60), hl=(255, 236, 96),
         tabs=[(250, 160, 60), (90, 190, 170), (230, 90, 120)]),
]

# ---------------------------------------------------------------- names (fallback)
F_OLD = "Margaret Helen Dorothy Linda Patricia Barbara Carol Judith Nancy Sandra Joan Ruth Evelyn Marilyn Shirley Diane Gloria Janet Martha Beverly Peggy Loretta Rosemary Irene Phyllis".split()
F_MID = "Jennifer Lisa Michelle Amanda Rachel Laura Karen Megan Sarah Emily Heather Nicole Rebecca Melissa Stephanie".split()
M_OLD = "Robert William Richard Thomas George Harold Walter Frank Raymond Gerald Arthur Eugene Howard Leonard Dennis".split()
M_MID = "Michael David James Daniel Brian Kevin Mark Steven Chris Jason Eric Ryan Scott Gregory Matthew".split()
LAST = "Foster Mitchell Harper Collins Bennett Reynolds Whitaker Sullivan Caldwell Hughes Porter Lawson Brooks Fletcher Morgan Dawson Spencer Holloway Garrett Ellison Carver Prescott Delaney Monroe Hayes Barlow Kendall Wheeler Thornton Pierce".split()


def pick_author(s, rng):
    a = s.get("author") or {}
    gender = a.get("gender") or rng.choice("fff m".replace(" ", ""))
    age = a.get("age") or rng.choice(["old", "old", "mid"])
    name = a.get("name")
    if not name:
        pool = {("f", "old"): F_OLD, ("f", "mid"): F_MID, ("m", "old"): M_OLD, ("m", "mid"): M_MID}[(gender, age)]
        name = f"{rng.choice(pool)} {rng.choice(LAST)}"
    return name, gender, age


# ---------------------------------------------------------------- avatar
SKINS = [(247, 220, 196), (240, 205, 172), (226, 184, 146), (198, 150, 110), (160, 112, 78), (120, 84, 60)]
HAIR_OLD = [(232, 232, 232), (205, 205, 210), (176, 176, 180), (220, 214, 200), (150, 140, 135)]
HAIR_MID = [(60, 40, 28), (110, 72, 40), (30, 26, 24), (190, 150, 90), (150, 70, 40), (88, 60, 44)]
CLOTH = [(70, 90, 140), (150, 60, 70), (60, 110, 90), (120, 90, 150), (190, 120, 60), (60, 60, 70), (170, 80, 110), (90, 120, 160)]
BGS = [(200, 186, 170), (170, 190, 205), (190, 205, 180), (215, 190, 190), (185, 175, 205), (160, 150, 140)]


def make_avatar(gender, age, rng, size=150):
    S = 600
    im = Image.new("RGB", (S, S), rng.choice(BGS))
    d = ImageDraw.Draw(im)
    # soft background gradient / bokeh
    for _ in range(6):
        r = rng.randint(60, 160); x = rng.randint(0, S); y = rng.randint(0, S)
        c = tuple(min(255, v + rng.randint(10, 40)) for v in im.getpixel((min(x, S - 1), min(y, S - 1))))
        d.ellipse([x - r, y - r, x + r, y + r], fill=c)
    im = im.filter(ImageFilter.GaussianBlur(30)); d = ImageDraw.Draw(im)
    skin = rng.choice(SKINS)
    hair = rng.choice(HAIR_OLD if age == "old" else HAIR_MID)
    cloth = rng.choice(CLOTH)
    shade = tuple(int(v * 0.86) for v in skin)
    cx, cy = S // 2, 270
    hw, hh = 118, 145
    female = gender == "f"
    style = rng.choice(["bob", "bun", "long", "short_curly", "pixie"] if female else ["short", "short", "bald", "side"])
    # hair behind head
    if female and style in ("bob", "long", "short_curly"):
        bottom = cy + (230 if style == "long" else 95)
        d.rounded_rectangle([cx - hw - 34, cy - hh - 30, cx + hw + 34, bottom], 120, fill=hair)
    # clothes / shoulders
    d.ellipse([cx - 250, 470, cx + 250, 900], fill=cloth)
    # neck
    d.rectangle([cx - 46, cy + 100, cx + 46, 500], fill=shade)
    if female and rng.random() < 0.6:   # scarf / collar
        sc = rng.choice(CLOTH)
        d.ellipse([cx - 120, 450, cx + 120, 560], fill=sc)
        d.polygon([(cx - 30, 520), (cx + 30, 520), (cx + 10, 640), (cx - 40, 630)], fill=sc)
    elif not female:
        d.polygon([(cx - 70, 480), (cx, 560), (cx + 70, 480), (cx + 40, 470), (cx, 520), (cx - 40, 470)], fill=(240, 240, 240))
    # ears + head
    d.ellipse([cx - hw - 16, cy - 20, cx - hw + 22, cy + 45], fill=shade)
    d.ellipse([cx + hw - 22, cy - 20, cx + hw + 16, cy + 45], fill=shade)
    d.ellipse([cx - hw, cy - hh, cx + hw, cy + hh], fill=skin)
    # hair on top
    if female:
        if style == "bun":
            d.ellipse([cx - 60, cy - hh - 95, cx + 60, cy - hh + 15], fill=hair)
        if style == "short_curly":
            for a in range(0, 181, 20):
                rad = math.radians(180 + a)
                x = cx + math.cos(rad) * (hw + 5); y = cy - 30 + math.sin(rad) * (hh + 5)
                d.ellipse([x - 42, y - 42, x + 42, y + 42], fill=hair)
        d.chord([cx - hw - 8, cy - hh - 18, cx + hw + 8, cy + 40], 180, 360, fill=hair)
        if style == "pixie":
            d.chord([cx - hw - 4, cy - hh - 14, cx + hw + 4, cy + 10], 180, 360, fill=hair)
        d.pieslice([cx - hw - 10, cy - hh - 10, cx + 20, cy + 10], 180, 270, fill=hair)
    else:
        if style == "bald":
            d.chord([cx - hw - 6, cy - 70, cx - hw + 40, cy + 40], 90, 270, fill=hair)
            d.chord([cx + hw - 40, cy - 70, cx + hw + 6, cy + 40], 270, 90, fill=hair)
        else:
            d.chord([cx - hw - 6, cy - hh - 10, cx + hw + 6, cy - 10], 180, 360, fill=hair)
            if style == "side":
                d.polygon([(cx - hw, cy - 60), (cx + 30, cy - hh + 10), (cx - hw + 10, cy - hh + 40)], fill=hair)
        if rng.random() < 0.35:   # beard / moustache
            d.chord([cx - hw + 10, cy + 10, cx + hw - 10, cy + hh + 8], 0, 180, fill=hair)
            d.ellipse([cx - 60, cy + 70, cx + 60, cy + 110], fill=skin)
    # face
    ey = cy + 5
    d.line([cx - 72, ey - 34, cx - 30, ey - 38], fill=tuple(int(v * 0.6) for v in hair), width=9)
    d.line([cx + 30, ey - 38, cx + 72, ey - 34], fill=tuple(int(v * 0.6) for v in hair), width=9)
    for ex in (cx - 50, cx + 50):
        d.ellipse([ex - 13, ey - 10, ex + 13, ey + 14], fill=(45, 35, 30))
        d.ellipse([ex - 4, ey - 6, ex + 4, ey + 2], fill=(255, 255, 255))
    d.ellipse([cx - 92, ey + 30, cx - 52, ey + 60], fill=tuple(min(255, v + 4) if i == 0 else int(v * 0.95) for i, v in enumerate(skin)))
    d.ellipse([cx + 52, ey + 30, cx + 92, ey + 60], fill=tuple(min(255, v + 4) if i == 0 else int(v * 0.95) for i, v in enumerate(skin)))
    d.line([cx, ey + 10, cx - 10, ey + 52, cx + 6, ey + 56], fill=shade, width=6)
    d.arc([cx - 45, ey + 50, cx + 45, ey + 100], 15, 165, fill=(150, 70, 70), width=8)
    if age == "old":
        d.arc([cx - 100, ey - 6, cx - 70, ey + 20], 100, 200, fill=shade, width=4)
        d.arc([cx + 70, ey - 6, cx + 100, ey + 20], -20, 80, fill=shade, width=4)
    if rng.random() < (0.6 if age == "old" else 0.25):   # glasses
        gc = rng.choice([(40, 40, 40), (120, 70, 40), (150, 40, 60), (60, 60, 120)])
        for ex in (cx - 50, cx + 50):
            d.rounded_rectangle([ex - 40, ey - 30, ex + 40, ey + 32], 22, outline=gc, width=7)
        d.line([cx - 10, ey - 6, cx + 10, ey - 6], fill=gc, width=7)
    im = im.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size * 4 - 1, size * 4 - 1], fill=255)
    return im, mask.resize((size, size), Image.LANCZOS)


# ---------------------------------------------------------------- music (slow piano)
def m2f(k): return 440 * 2 ** ((k - 69) / 12)


PROGS = [
    [(57, 1), (53, 0), (48, 0), (55, 0)], [(52, 1), (48, 0), (55, 0), (50, 0)],
    [(50, 1), (58, 0), (53, 0), (48, 0)], [(48, 0), (52, 1), (53, 0), (55, 0)],
    [(55, 1), (51, 0), (58, 0), (53, 0)], [(57, 1), (55, 0), (53, 0), (52, 0)],
    [(53, 0), (48, 0), (50, 1), (58, 0)], [(52, 1), (55, 0), (50, 0), (57, 1)],
    [(50, 1), (55, 0), (48, 0), (57, 1)], [(48, 1), (56, 0), (51, 0), (58, 0)],
]


# chord progressions as scale degrees (0 = I ... 5 = vi); major or minor key, any of 12 keys
DEGREE_PROGS = [[0, 4, 5, 3], [5, 3, 0, 4], [0, 5, 3, 4], [3, 0, 4, 5], [0, 3, 5, 4], [5, 4, 3, 4],
                [0, 4, 3, 0], [3, 4, 0, 5], [0, 2, 3, 4], [5, 3, 4, 0], [0, 3, 0, 4], [1, 4, 0, 5]]
MAJOR = [0, 2, 4, 5, 7, 9, 11]
INSTRUMENTS = ["piano", "piano", "musicbox", "pad", "pluck", "marimba", "strings", "epiano"]


def make_music(seed, path, dur=DUR):
    """Original synthesized background music. Every seed gives a different instrument, key,
    tempo, progression, arpeggio and ambience, so videos do not share one soundtrack."""
    rng = random.Random(seed)
    SR = 44100
    out = np.zeros(int(SR * dur))
    inst = rng.choice(INSTRUMENTS)
    lead = rng.choice(INSTRUMENTS)

    def note(freq, start, length, vol, kind):
        n, s0 = int(length * SR), int(start * SR)
        if s0 >= len(out) or n <= 0: return
        t = np.arange(n) / SR
        w = 2 * np.pi * freq * t
        if kind == "piano":
            env = np.exp(-t * 1.1) * (1 - np.exp(-t * 120))
            tone = np.sin(w) + 0.35 * np.sin(2 * w) * np.exp(-t * 2.2) + 0.12 * np.sin(3 * w) * np.exp(-t * 4) + 0.05 * np.sin(4 * w) * np.exp(-t * 6)
        elif kind == "epiano":
            env = np.exp(-t * 1.6) * (1 - np.exp(-t * 200))
            tone = np.sin(w + 0.9 * np.sin(w) * np.exp(-t * 3)) + 0.2 * np.sin(2 * w)
        elif kind == "musicbox":
            env = np.exp(-t * 2.6) * (1 - np.exp(-t * 400))
            tone = np.sin(w) + 0.4 * np.sin(2.76 * w) * np.exp(-t * 5) + 0.2 * np.sin(5.4 * w) * np.exp(-t * 9)
        elif kind == "marimba":
            env = np.exp(-t * 3.2) * (1 - np.exp(-t * 300))
            tone = np.sin(w) + 0.25 * np.sin(4 * w) * np.exp(-t * 12)
        elif kind == "pluck":
            env = (1 - np.exp(-t * 300))
            tone = sum(np.sin(k * w) * np.exp(-t * (1.5 + 1.8 * k)) / k for k in range(1, 7))
        elif kind == "pad":
            env = np.minimum(1, t / 1.2) * np.exp(-t * 0.25)
            tone = np.sin(w) + np.sin(w * 1.004) * 0.8 + 0.3 * np.sin(2 * w * 0.997)
        else:   # strings
            env = np.minimum(1, t / 0.8) * np.exp(-t * 0.3)
            vib = 0.004 * np.sin(2 * np.pi * 5.2 * t)
            tone = sum(np.sin(k * w * (1 + vib)) / k ** 1.3 for k in range(1, 6))
        e = min(len(out), s0 + n); out[s0:e] += (tone * env * vol)[: e - s0]

    minor = rng.random() < 0.55
    key = 45 + rng.randrange(12)                       # A2..G#3
    scale = MAJOR if not minor else [0, 2, 3, 5, 7, 8, 10]
    degs = rng.choice(DEGREE_PROGS)
    if minor:
        degs = [(d0 + 5) % 7 for d0 in degs]           # relative minor feel
    n_ch = rng.choice([3, 4, 4, 5])
    degs = (degs * 2)[:n_ch]
    step = dur / n_ch
    pattern = rng.choice([[0, 1, 2, 1], [0, 2, 1, 2], [0, 1, 2, 3], [0, 2, 3, 2, 1, 2], [3, 2, 1, 0], [0, 1, 2, 3, 2, 1]])
    subdiv = rng.choice([1, 1, 2])                     # 1 = slow arpeggio, 2 = twice as many notes
    long = inst in ("pad", "strings")
    for i, dg in enumerate(degs):
        ch = [key + scale[(dg + k) % 7] + 12 * ((dg + k) // 7) for k in (0, 2, 4)]
        root = ch[0]
        t0 = i * step + 0.2
        note(m2f(root - 12), t0, step + 1.5, 0.30, "pad" if long else inst)
        note(m2f(root), t0 + 0.02, step + 1.5, 0.16, "pad" if long else inst)
        if long:
            for c in ch: note(m2f(c + 12), t0, step + 1.2, 0.08, inst)
        notes = ch + [root + 12]
        k = len(pattern) * subdiv
        for j in range(k):
            p = pattern[j % len(pattern)]
            note(m2f(notes[p] + 12), t0 + j * step / k + rng.uniform(-0.03, 0.03), 2.5, 0.12 if long else 0.15, lead if long else inst)
        if rng.random() < 0.7:  # gentle melody note
            mel = rng.choice([ch[2] + 12, root + 24, ch[1] + 24])
            note(m2f(mel), t0 + step / 2 + 0.1, 3.0, 0.12, lead)
    if rng.random() < 0.3:      # soft ambience: rain / room noise
        nz = np.random.default_rng(seed + 1).standard_normal(len(out))
        nz = fftconvolve(nz, np.ones(12) / 12)[: len(out)]
        out += nz * np.max(np.abs(out)) * rng.uniform(0.04, 0.09)
    ir_t = np.arange(int(SR * rng.uniform(1.6, 3.2))) / SR
    ir = np.random.default_rng(seed).standard_normal(len(ir_t)) * np.exp(-ir_t * rng.uniform(1.8, 3.0)); ir[0] = 1
    wet = fftconvolve(out, ir)[: len(out)]
    mix = out * 0.65 + wet / np.max(np.abs(wet)) * np.max(np.abs(out)) * rng.uniform(0.35, 0.65)
    fi, fo = int(0.6 * SR), int(2.2 * SR)
    mix[:fi] *= np.linspace(0, 1, fi); mix[-fo:] *= np.linspace(1, 0, fo)
    mix = mix / np.max(np.abs(mix)) * 0.75
    st = np.stack([mix, np.roll(mix, 400)], axis=1)
    wavfile.write(path, SR, (st * 32767).astype(np.int16))
    return inst


# ---------------------------------------------------------------- layout
# text appended after the hook on the card
# call-to-action appended after the hook: (normal words, red underlined words); one is picked per video
TAILS = [
    ("Continue Reading...", "FULL STORY IN THE COMMENT"),
    ("Continue Reading...", "FULL STORY IN THE COMMENTS"),
    ("To be continued...", "READ THE REST IN THE COMMENTS"),
    ("Keep reading...", "FULL STORY IN THE COMMENT"),
    ("Keep reading...", "THE ENDING IS IN THE COMMENTS"),
    ("Read more...", "FULL STORY IN THE COMMENT BELOW"),
    ("Continue Reading...", "STORY CONTINUES IN THE COMMENTS"),
]


def tail_words(i):
    n, r = TAILS[i % len(TAILS)]
    return [[w, "n"] for w in n.split()] + [[w, "r"] for w in r.split()]


def tokens(hook):
    out = []
    for text, st in hook:
        st = {"b": "y"}.get(st, st)          # legacy: bold -> highlight
        for w in text.split():
            out.append([w, st])
    return out


def layout(words, font, TW, LH):
    pos, x, y = [], 0, 0
    sp = font.getlength(" ")
    for w, st in words:
        ww = font.getlength(w)
        if x > 0 and x + ww > TW:
            x, y = 0, y + LH
        pos.append((x, y, ww)); x += ww + sp
    return pos, y + LH


# ================================================================ design system (v3)
# Every video gets its own random design: pastel colours, decorative pattern, card style,
# font, alignment, accent colour and optional big headline. Seeded by date+slug, so the
# same story always renders the same, but no two stories look alike.
import colorsys

FONTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
def _fs(bold, reg):
    return (os.path.join(FONTS_DIR, bold), os.path.join(FONTS_DIR, reg))


FONT_SETS = [
    # (bold body font, regular font for the header line) - all free licenses, see fonts/LICENSES.txt
    _fs("LiberationSans-Bold.ttf", "LiberationSans-Regular.ttf"),
    _fs("Inter-Bold.otf", "Inter-Regular.otf"),
    _fs("Poppins-Bold.ttf", "Poppins-Regular.ttf"),
    _fs("DejaVuSansCondensed-Bold.ttf", "DejaVuSansCondensed.ttf"),
    _fs("Montserrat-Bold.ttf", "Montserrat-Regular.ttf"),
    _fs("Nunito-Bold.ttf", "Nunito-Regular.ttf"),
    _fs("Lora-Bold.ttf", "Lora-Regular.ttf"),
    _fs("Rubik-Bold.ttf", "Rubik-Regular.ttf"),
    _fs("WorkSans-Bold.ttf", "WorkSans-Regular.ttf"),
    _fs("Raleway-Bold.ttf", "Raleway-Regular.ttf"),
    _fs("PlayfairDisplay-Bold.ttf", "PlayfairDisplay-Regular.ttf"),
    _fs("SourceSans3-Bold.ttf", "SourceSans3-Regular.ttf"),
    _fs("OpenSans-Bold.ttf", "OpenSans-Regular.ttf"),
    _fs("Mulish-Bold.ttf", "Mulish-Regular.ttf"),
    _fs("Lato-Bold.ttf", "Lato-Regular.ttf"),
]
_SCALE_CACHE = {}


def font_scale(path):
    """Size factor so every font sets roughly the same text width as Liberation Sans Bold."""
    if path not in _SCALE_CACHE:
        sample = "My husband of 34 years kept a storage unit I didn't know about. Then the doorbell rang."
        ref = ImageFont.truetype(FONT_SETS[0][0], 100).getlength(sample)
        _SCALE_CACHE[path] = max(0.82, min(1.12, ref / ImageFont.truetype(path, 100).getlength(sample)))
    return _SCALE_CACHE[path]
REDS = [(183, 28, 28), (198, 40, 40), (163, 21, 21), (142, 27, 27), (211, 47, 47), (176, 18, 52), (156, 39, 6)]
PATTERNS = ["leaves", "branches", "dots", "circles", "waves", "diagonal", "hearts", "stars", "flowers", "confetti",
            "grid", "bokeh", "stripes", "triangles", "paper", "rings", "petals", "zigzag"]
LAYOUTS = ["notebook", "card", "open", "framed"]


def hsv(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0, min(1, s)), max(0, min(1, v)))
    return (int(r * 255), int(g * 255), int(b * 255))


def seed_for(folder, slug):
    parts = os.path.normpath(folder).split(os.sep)
    key = "/".join(parts[-2:]) + "|" + slug
    return zlib.crc32(key.encode())


def make_design(seed):
    rng = random.Random(seed * 7919 + 17)
    h = rng.random()
    d = {
        "hue": h,
        "bg1": hsv(h, rng.uniform(0.10, 0.28), rng.uniform(0.93, 0.99)),
        "bg2": hsv(h + rng.uniform(-0.09, 0.09), rng.uniform(0.18, 0.38), rng.uniform(0.86, 0.96)),
        "grad": rng.choice(["v", "d", "radial"]),
        "pattern": rng.choice(PATTERNS),
        "pattern2": rng.random() < 0.25,
        "layout": rng.choice(LAYOUTS),
        "font": rng.randrange(len(FONT_SETS)),
        "align": "center" if rng.random() < 0.3 else "left",
        "red": rng.choice(REDS),
        "yellow": rng.random() < 0.5,
        "headline": rng.random() < 0.5,
        "card": hsv(h, rng.uniform(0.02, 0.07), 1.0) if rng.random() < 0.6 else (255, 255, 255),
        "accent": hsv(h, rng.uniform(0.35, 0.6), rng.uniform(0.55, 0.8)),
        "meta": rng.choice(["site", "text_story", "site", "date", "short"]),
        "motion": rng.choice(["zoom_in", "zoom_out", "pan_up", "pan_down", "still", "zoom_in", "pan_up"]),
        "dur": rng.choice([13, 14, 15, 15, 16, 17]),
        "tail": rng.randrange(len(TAILS)),
        "music": rng.randrange(1 << 30),
    }
    d["pat_col"] = hsv(h + rng.uniform(-0.05, 0.05), rng.uniform(0.25, 0.5), rng.uniform(0.55, 0.85))
    d["pat_alpha"] = rng.randint(45, 95)
    return d, rng


# ---------------------------------------------------------------- patterns
def _leaf(dr, cx, cy, length, width, ang, col):
    pts = []
    for i in range(24):
        t = i / 23 * math.pi
        x = math.cos(t) * length / 2
        y = math.sin(t) * width / 2
        pts.append((x, y))
    for i in range(24):
        t = math.pi + i / 23 * math.pi
        pts.append((math.cos(t) * length / 2, math.sin(t) * width / 2 * 0.9))
    ca, sa = math.cos(ang), math.sin(ang)
    dr.polygon([(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts], fill=col)


def _branch(dr, x0, y0, ang, length, col, rng, leaf_scale=1.0):
    steps = 7
    px, py = x0, y0
    for i in range(steps):
        a = ang + math.sin(i * 0.7) * 0.15
        nx, ny = px + math.cos(a) * length / steps, py + math.sin(a) * length / steps
        dr.line([px, py, nx, ny], fill=col, width=max(3, int(8 * leaf_scale)))
        for side in (-1, 1):
            la = a + side * rng.uniform(0.6, 1.0)
            L = rng.uniform(70, 120) * leaf_scale
            _leaf(dr, nx + math.cos(la) * L / 2, ny + math.sin(la) * L / 2, L, L * 0.38, la, col)
        px, py = nx, ny
    _leaf(dr, px + math.cos(ang) * 40 * leaf_scale, py + math.sin(ang) * 40 * leaf_scale, 90 * leaf_scale, 34 * leaf_scale, ang, col)


def _heart(dr, cx, cy, r, col):
    pts = []
    for i in range(40):
        t = i / 40 * 2 * math.pi
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * r / 16, cy + y * r / 16))
    dr.polygon(pts, fill=col)


def _star(dr, cx, cy, r, col, rot):
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.45
        a = rot + i * math.pi / 5 - math.pi / 2
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    dr.polygon(pts, fill=col)


def _flower(dr, cx, cy, r, col, center):
    for i in range(5):
        a = i * 2 * math.pi / 5
        _leaf(dr, cx + math.cos(a) * r * 0.55, cy + math.sin(a) * r * 0.55, r * 1.1, r * 0.6, a, col)
    dr.ellipse([cx - r * 0.25, cy - r * 0.25, cx + r * 0.25, cy + r * 0.25], fill=center)


def draw_pattern(img, kind, d, rng):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    col = d["pat_col"] + (d["pat_alpha"],)
    soft = d["pat_col"] + (max(25, d["pat_alpha"] - 30),)
    if kind == "leaves":
        for cx, cy, a in [(-40, 80, 0.5), (W + 40, 120, 2.6), (-60, H - 200, -0.5), (W + 60, H - 160, 3.7)]:
            for _ in range(4):
                L = rng.uniform(160, 300)
                aa = a + rng.uniform(-0.6, 0.6)
                _leaf(dr, cx + math.cos(aa) * L * 0.6, cy + math.sin(aa) * L * 0.6, L, L * 0.36, aa, col)
    elif kind == "branches":
        _branch(dr, -20, rng.randint(0, 200), rng.uniform(0.2, 0.6), 520, col, rng)
        _branch(dr, W + 20, rng.randint(H - 400, H - 150), rng.uniform(3.4, 3.8), 520, col, rng)
        if rng.random() < 0.6:
            _branch(dr, W + 20, rng.randint(40, 260), rng.uniform(2.5, 2.9), 420, soft, rng, 0.8)
    elif kind == "dots":
        step = rng.randint(70, 110); r = rng.randint(6, 12)
        for y in range(0, H + step, step):
            for x in range((y // step % 2) * step // 2, W + step, step):
                dr.ellipse([x - r, y - r, x + r, y + r], fill=soft)
    elif kind == "circles":
        for _ in range(rng.randint(5, 9)):
            r = rng.randint(120, 320); x = rng.randint(-100, W + 100); y = rng.randint(-100, H + 100)
            dr.ellipse([x - r, y - r, x + r, y + r], outline=col, width=rng.randint(6, 14))
    elif kind == "waves":
        amp = rng.randint(18, 40); per = rng.randint(220, 380); gap = rng.randint(90, 150)
        for k, y0 in enumerate(range(-50, H + 50, gap)):
            pts = [(x, y0 + amp * math.sin((x + k * 40) / per * 2 * math.pi)) for x in range(-10, W + 20, 12)]
            dr.line(pts, fill=soft, width=rng.randint(5, 9))
    elif kind == "diagonal":
        gap = rng.randint(60, 110); wdt = rng.randint(14, 30)
        for x in range(-H, W + H, gap):
            dr.line([x, 0, x + H, H], fill=soft, width=wdt)
    elif kind == "hearts":
        for _ in range(rng.randint(18, 30)):
            _heart(dr, rng.randint(0, W), rng.randint(0, H), rng.randint(18, 46), soft)
    elif kind == "stars":
        for _ in range(rng.randint(22, 40)):
            _star(dr, rng.randint(0, W), rng.randint(0, H), rng.randint(14, 36), soft, rng.random())
    elif kind == "flowers":
        center = hsv(d["hue"] + 0.12, 0.45, 0.95) + (d["pat_alpha"],)
        for _ in range(rng.randint(10, 18)):
            _flower(dr, rng.randint(0, W), rng.randint(0, H), rng.randint(40, 90), soft, center)
    elif kind == "confetti":
        for _ in range(rng.randint(60, 110)):
            c = hsv(rng.random(), 0.45, 0.92) + (rng.randint(70, 140),)
            x = rng.randint(0, W); y = rng.randint(0, H); a = rng.random() * math.pi
            l, w2 = rng.randint(14, 30), rng.randint(5, 10)
            ca, sa = math.cos(a), math.sin(a)
            dr.polygon([(x + ca * l - sa * w2, y + sa * l + ca * w2), (x - ca * l - sa * w2, y - sa * l + ca * w2),
                        (x - ca * l + sa * w2, y - sa * l - ca * w2), (x + ca * l + sa * w2, y + sa * l - ca * w2)], fill=c)
    elif kind == "grid":
        step = rng.randint(70, 120)
        for x in range(0, W + step, step):
            dr.line([x, 0, x, H], fill=soft, width=3)
        for y in range(0, H + step, step):
            dr.line([0, y, W, y], fill=soft, width=3)
    elif kind == "bokeh":
        for _ in range(rng.randint(14, 24)):
            r = rng.randint(40, 160); x = rng.randint(-50, W + 50); y = rng.randint(-50, H + 50)
            c = (255, 255, 255, rng.randint(50, 110)) if rng.random() < 0.6 else soft
            dr.ellipse([x - r, y - r, x + r, y + r], fill=c)
        layer = layer.filter(ImageFilter.GaussianBlur(14))
    elif kind == "stripes":
        gap = rng.randint(80, 160); wdt = rng.randint(20, 50)
        for y in range(0, H + gap, gap):
            dr.rectangle([0, y, W, y + wdt], fill=soft)
    elif kind == "triangles":
        for _ in range(rng.randint(16, 28)):
            x, y, r = rng.randint(0, W), rng.randint(0, H), rng.randint(30, 80); a = rng.random() * 6.28
            dr.polygon([(x + math.cos(a + k * 2.094) * r, y + math.sin(a + k * 2.094) * r) for k in range(3)], fill=soft)
    elif kind == "paper":
        noise = np.random.default_rng(rng.randrange(1 << 30)).integers(0, 255, (H // 4, W // 4), dtype=np.uint8)
        n = Image.fromarray(noise).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(2))
        layer = Image.new("RGBA", (W, H), d["pat_col"] + (0,))
        layer.putalpha(n.point(lambda v: int(v * d["pat_alpha"] / 300)))
        dr = ImageDraw.Draw(layer)
        for y in range(rng.randint(140, 200), H, rng.randint(60, 80)):   # faint ruled lines
            dr.line([0, y, W, y], fill=soft, width=2)
    elif kind == "rings":
        cx, cy = rng.choice([(0, 0), (W, 0), (0, H), (W, H), (W // 2, H // 2)])
        for r in range(60, 2400, rng.randint(70, 120)):
            dr.ellipse([cx - r, cy - r, cx + r, cy + r], outline=soft, width=rng.randint(4, 10))
    elif kind == "petals":
        for _ in range(rng.randint(25, 45)):
            L = rng.uniform(30, 70)
            _leaf(dr, rng.randint(0, W), rng.randint(0, H), L, L * 0.55, rng.random() * 6.28,
                  hsv(d["hue"] + rng.uniform(-0.08, 0.08), 0.35, 0.95) + (rng.randint(60, 120),))
    elif kind == "zigzag":
        amp = rng.randint(20, 40); per = rng.randint(50, 90); gap = rng.randint(100, 170)
        for y0 in range(-40, H + 40, gap):
            dr.line([(x, y0 + (amp if (x // per) % 2 else -amp)) for x in range(-per, W + per * 2, per)], fill=soft, width=rng.randint(5, 10))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def make_background(d, rng):
    c1, c2 = np.array(d["bg1"], float), np.array(d["bg2"], float)
    yy, xx = np.mgrid[0:H, 0:W]
    if d["grad"] == "v":
        g = yy / H
    elif d["grad"] == "d":
        g = (yy / H + xx / W) / 2
    else:
        g = np.sqrt(((xx - W / 2) / W) ** 2 + ((yy - H / 2) / H) ** 2) * 1.4
    g = np.clip(g, 0, 1)[..., None]
    img = Image.fromarray((c1 * (1 - g) + c2 * g).astype(np.uint8))
    img = draw_pattern(img, d["pattern"], d, rng)
    if d["pattern2"]:
        img = draw_pattern(img, rng.choice(["dots", "bokeh", "stars", "hearts"]), d, rng)
    return img


# ---------------------------------------------------------------- text layout
SENT_END = re.compile(r'[.!?]["”\']?$')


def split_headline(words, max_words=26):
    """First sentence of the hook as a headline (only if it is short enough)."""
    for i, (w, st) in enumerate(words[:max_words]):
        if SENT_END.search(w):
            return words[: i + 1], words[i + 1:]
    return [], words


def layout_lines(words, font, TW, LH, align, x_shift=0):
    sp = font.getlength(" ")
    lines, cur, x = [], [], 0
    for w, st in words:
        ww = font.getlength(w)
        if cur and x + ww > TW:
            lines.append(cur); cur, x = [], 0
        cur.append([w, st, x, ww]); x += ww + sp
    if cur:
        lines.append(cur)
    pos = []
    for li, line in enumerate(lines):
        width = line[-1][2] + line[-1][3]
        off = (TW - width) / 2 if align == "center" else 0
        for w, st, x, ww in line:
            pos.append((x + off + x_shift, li * LH, ww))
    return pos, len(lines) * LH


def plan(folder, story):
    """Choose design + font sizes. Used by render() and by check.py."""
    seed = seed_for(folder, story["slug"])
    d, rng = make_design(seed)
    tail = tail_words(d["tail"])
    words = tokens(story["hook"]) + tail
    head, body = split_headline(words) if d["headline"] else ([], words)
    if head and len(head) < 5:
        head, body = [], words

    if d["layout"] == "open":
        CX, CW, PAD, top_pad = 30, W - 60, 46, 40
    elif d["layout"] == "framed":
        CX, CW, PAD, top_pad = 50, W - 100, 62, 60
    else:
        CX, CW, PAD, top_pad = 54, W - 108, 58, 60
    TW = CW - 2 * PAD
    HEADER = 200
    bold, _ = FONT_SETS[d["font"]]
    scale = font_scale(bold)
    size = int(54 * scale)
    min_size = int(34 * scale)
    max_h = H - 210
    while True:
        bf = ImageFont.truetype(bold, size)
        LH = int(size * 1.34)
        hp, hh = [], 0
        if head:
            hsize = int(size * 1.32)
            hf = ImageFont.truetype(bold, hsize)
            hp, hh = layout_lines(head, hf, TW, int(hsize * 1.18), d["align"])
            hh += int(size * 0.5)
        bp, bh = layout_lines(body, bf, TW, LH, d["align"])
        CH = top_pad + HEADER + hh + bh + 80
        if CH <= max_h or size <= min_size:
            break
        size -= 1
    return {
        "seed": seed, "design": d, "rng": rng, "head": head, "body": body,
        "head_pos": hp, "head_h": hh, "head_size": int(size * 1.32) if head else 0,
        "body_pos": bp, "size": size, "fits": CH <= max_h, "tail_red": sum(1 for w in tail if w[1] == "r"),
        "CX": CX, "CW": CW, "PAD": PAD, "CH": CH, "HEADER": HEADER, "top_pad": top_pad, "bold": bold,
    }


def draw_card(base, P):
    d = P["design"]; CX, CW, CH = P["CX"], P["CW"], P["CH"]
    CY = max(90, (H - CH) // 2)
    P["CY"] = CY
    dr = ImageDraw.Draw(base)
    lay = d["layout"]
    if lay in ("notebook", "card", "framed"):
        sh = Image.new("L", (W, H), 0)
        ImageDraw.Draw(sh).rounded_rectangle([CX + 8, CY + 14, CX + CW + 8, CY + CH + 14], 34, fill=90)
        base.paste(Image.new("RGB", (W, H), tuple(int(c * 0.5) for c in d["bg2"])), (0, 0), sh.filter(ImageFilter.GaussianBlur(18)))
        dr = ImageDraw.Draw(base)
        radius = 34 if lay != "framed" else 22
        dr.rounded_rectangle([CX, CY, CX + CW, CY + CH], radius, fill=d["card"])
        if lay == "notebook":
            dr.rounded_rectangle([CX, CY, CX + CW, CY + CH], radius, outline=d["accent"], width=8)
            for i in range(4):
                rx = CX + 110 + i * 92
                dr.rounded_rectangle([rx - 9, CY - 34, rx + 9, CY + 40], 9, fill=(70, 70, 74))
                dr.rounded_rectangle([rx - 4, CY - 30, rx + 2, CY + 34], 3, fill=(160, 160, 166))
                dr.ellipse([rx - 12, CY + 30, rx + 12, CY + 52], fill=(90, 70, 50))
            for i in range(3):
                c = hsv(d["hue"] + 0.15 + i * 0.22, 0.55, 0.9)
                x0 = CX + CW - 190 + i * 50
                dr.polygon([(x0, CY + 2), (x0 + 34, CY + 2), (x0 + 74, CY - 70), (x0 + 40, CY - 70)], fill=c)
        elif lay == "framed":
            dr.rounded_rectangle([CX + 16, CY + 16, CX + CW - 16, CY + CH - 16], 14, outline=d["accent"], width=4)
        _card_corner_decor(base, P, d)
    else:   # open: soft translucent panel
        panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(panel).rounded_rectangle([CX, CY, CX + CW, CY + CH], 40, fill=(255, 255, 255, 120))
        base.paste(Image.alpha_composite(base.convert("RGBA"), panel).convert("RGB"))
    return base


def _card_corner_decor(base, P, d):
    """Light leaves/branches drawn over the card corners (like printed stationery)."""
    r = random.Random(P["seed"] + 99)
    style = r.choice(["leaves", "branch", "flowers", "none", "leaves", "branch"])
    if style == "none":
        return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    col = d["pat_col"] + (r.randint(40, 70),)
    CX, CY, CW, CH = P["CX"], P["CY"], P["CW"], P["CH"]
    corners = [(CX + CW - 10, CY + 10, 2.4), (CX + 10, CY + CH - 10, -0.8)]
    if r.random() < 0.5:
        corners.append((CX + CW - 10, CY + CH - 10, 3.9))
    for cx, cy, a in corners:
        if style == "branch":
            _branch(dr, cx, cy, a, 260, col, r, 0.6)
        elif style == "flowers":
            for _ in range(3):
                _flower(dr, cx + r.randint(-120, 120) * math.cos(a), cy + r.randint(-120, 120) * math.sin(a), r.randint(28, 50), col,
                        hsv(d["hue"] + 0.12, 0.4, 0.95) + (80,))
        else:
            for _ in range(4):
                L = r.uniform(90, 170); aa = a + r.uniform(-0.7, 0.7)
                _leaf(dr, cx + math.cos(aa) * L * 0.55, cy + math.sin(aa) * L * 0.55, L, L * 0.36, aa, col)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([CX, CY, CX + CW, CY + CH], 30, fill=255)
    layer.putalpha(Image.fromarray(np.minimum(np.array(layer.split()[3]), np.array(mask))))
    base.paste(Image.alpha_composite(base.convert("RGBA"), layer).convert("RGB"))


def draw_header(base, P, name, gender, age, hours, rng):
    d = P["design"]
    bold, reg = FONT_SETS[d["font"]]
    CX, CY, PAD = P["CX"], P["CY"], P["PAD"]
    dr = ImageDraw.Draw(base)
    av, am = make_avatar(gender, age, rng, 140)
    ax, ay = CX + PAD - 6, CY + P["top_pad"] - 10
    dr.ellipse([ax - 5, ay - 5, ax + 145, ay + 145], fill=(255, 255, 255))
    base.paste(av, (ax, ay), am)
    nf = ImageFont.truetype(bold, 46)
    mf = ImageFont.truetype(reg, 32)
    tx = ax + 172
    dr.text((tx, ay + 20), name, font=nf, fill=(25, 25, 25))
    r2 = random.Random(P["seed"] + 5)
    meta = {
        "site": f"{hours} hrs ago  ·  {SITE}",
        "text_story": f"{hours} hrs ago  ·  A Text Story",
        "date": f"{r2.choice(['Yesterday', 'Monday', 'Tuesday', 'Sunday', 'Friday'])} at {r2.randint(1, 12)}:{r2.randint(0, 59):02d} {r2.choice(['AM', 'PM'])}  ·  {SITE}",
        "short": f"{r2.randint(2, 23)}h  ·  True story  ·  {SITE}",
    }[d["meta"]]
    dr.text((tx, ay + 84), meta, font=mf, fill=(110, 110, 110))


# ---------------------------------------------------------------- render
def compose(folder, s):
    """Build the static frame. Returns (image, plan, tail underline lines, author name)."""
    P = plan(folder, s)
    d, rng, seed = P["design"], P["rng"], P["seed"]
    name, gender, age = pick_author(s, rng)
    hours = rng.randint(2, 23)

    base = make_background(d, rng)
    base = draw_card(base, P)
    draw_header(base, P, name, gender, age, hours, rng)

    TX = P["CX"] + P["PAD"]
    TY_head = P["CY"] + P["top_pad"] + P["HEADER"] - 30
    TY_body = TY_head + P["head_h"]
    size, hsize = P["size"], P["head_size"]
    bf = ImageFont.truetype(P["bold"], size)
    hf = ImageFont.truetype(P["bold"], hsize) if hsize else None
    text_col = (20, 20, 22)
    red = d["red"]
    yellow = hsv(0.14, 0.62, 1.0)

    img = base.copy(); dd = ImageDraw.Draw(img)
    groups = []
    if P["head"]:
        groups.append((P["head"], P["head_pos"], hf, hsize, TY_head))
    groups.append((P["body"], P["body_pos"], bf, size, TY_body))
    tail_boxes = []
    n_body = len(P["body"])
    for words, pos, font, fs, ty in groups:
        if d["yellow"]:
            for k, (w, st) in enumerate(words):
                if st == "y":
                    x, y, ww = pos[k]
                    ext = font.getlength(" ") if k + 1 < len(words) and words[k + 1][1] == "y" and pos[k + 1][1] == y else 0
                    dd.rectangle([TX + x - 6, ty + y - 2, TX + x + ww + ext + 6, ty + y + fs + 6], fill=yellow)
        for k, (w, st) in enumerate(words):
            x, y, ww = pos[k]
            colr = red if st == "r" else text_col
            dd.text((TX + x, ty + y), w, font=font, fill=colr)
    for k in range(n_body - P["tail_red"], n_body):
        x, y, ww = P["body_pos"][k]
        tail_boxes.append((TX + x, TY_body + y, ww))
    lines = {}
    for x, y, ww in tail_boxes:
        lo, hi = lines.get(y, (x, x + ww))
        lines[y] = (min(lo, x), max(hi, x + ww))
    return img, P, lines, name


def render(folder, out=None):
    s = json.load(open(os.path.join(folder, "story.json"), encoding="utf-8"))
    static, P, lines, name = compose(folder, s)
    d, seed, size, red = P["design"], P["seed"], P["size"], P["design"]["red"]
    dur, motion = d["dur"], d["motion"]

    wav = os.path.join(tempfile.gettempdir(), f"music_{seed}_{os.getpid()}.wav")
    inst = make_music(d["music"], wav, dur)
    out = out or os.path.join(folder, "video.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", out],
                         stdin=subprocess.PIPE)
    n = FPS * dur
    Z = 1.04                                   # pan / still: scale once, then move a crop window
    if motion in ("pan_up", "pan_down", "still"):
        big = static.resize((int(W * Z), int(H * Z)), Image.BILINEAR)
    first = None
    for fi in range(n):
        t = fi / FPS
        a = 0.5 + 0.5 * math.sin(t * 5)
        col = tuple(int(c * a + 255 * (1 - a)) for c in red)
        if motion in ("zoom_in", "zoom_out"):
            frame = static.copy(); fd = ImageDraw.Draw(frame)
            for y, (lo, hi) in lines.items():
                fd.line([lo, y + size + 4, hi, y + size + 4], fill=col, width=5)
            z = 1 + 0.035 * ((t / dur) if motion == "zoom_in" else (1 - t / dur))
            zw, zh = int(W * z), int(H * z)
            fr = frame.resize((zw, zh), Image.BILINEAR).crop(((zw - W) // 2, (zh - H) // 2, (zw - W) // 2 + W, (zh - H) // 2 + H))
        else:
            frame = big.copy(); fd = ImageDraw.Draw(frame)
            for y, (lo, hi) in lines.items():
                yy = (y + size + 4) * Z
                fd.line([lo * Z, yy, hi * Z, yy], fill=col, width=5)
            mx, my = (frame.width - W) // 2, frame.height - H
            if motion == "pan_up":
                oy = int(my * (1 - t / dur))
            elif motion == "pan_down":
                oy = int(my * t / dur)
            else:
                oy = my // 2
            fr = frame.crop((mx, oy, mx + W, oy + H))
        p.stdin.write(fr.tobytes())
        if first is None:
            first = fr
    p.stdin.close(); p.wait()
    if p.returncode != 0:
        raise SystemExit("ffmpeg failed for " + folder)
    thumb = os.path.join(os.path.dirname(out), "thumb.jpg") if os.path.basename(out) == "video.mp4" else os.path.splitext(out)[0] + ".jpg"
    first.save(thumb, quality=88)
    try: os.remove(wav)
    except OSError: pass
    print(f"rendered {folder}  author={name}  font={size}px  design={d['layout']}/{d['pattern']}/f{d['font']}/{d['align']}"
          f"{'/headline' if P['head'] else ''}  motion={motion}  {dur}s  music={inst}", flush=True)


def find_pending(paths):
    todo = []
    for pth in paths:
        for sj in sorted(glob.glob(os.path.join(pth, "**", "story.json"), recursive=True)):
            dd = os.path.dirname(sj)
            if not os.path.exists(os.path.join(dd, "video.mp4")):
                todo.append(dd)
    return todo


if __name__ == "__main__":
    todo = find_pending(sys.argv[1:] or ["posts"])
    if not todo:
        print("nothing to render")
    for dd in todo:
        render(dd)
