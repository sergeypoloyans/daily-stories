"""Render 15-second vertical story videos (notebook-card design, slow piano).

usage: python3 generator/render.py posts/2026-10-17
Renders video.mp4 + thumb.jpg for every story.json below the given paths that has no video.mp4.
"""
import glob, json, math, os, random, subprocess, sys, tempfile, zlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.io import wavfile
from scipy.signal import fftconvolve

W, H, FPS, DUR = 1080, 1920, 30, 15
SITE = "blogig.site"
FONT_DIR = "/usr/share/fonts/truetype/liberation/"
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


def make_music(seed, path):
    rng = random.Random(seed)
    SR = 44100
    out = np.zeros(int(SR * DUR))

    def piano(freq, start, length, vol):
        n, s = int(length * SR), int(start * SR)
        if s >= len(out): return
        t = np.arange(n) / SR
        env = np.exp(-t * 1.1) * (1 - np.exp(-t * 120))
        tone = (np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(4 * np.pi * freq * t) * np.exp(-t * 2.2)
                + 0.12 * np.sin(6 * np.pi * freq * t) * np.exp(-t * 4) + 0.05 * np.sin(8 * np.pi * freq * t) * np.exp(-t * 6))
        e = min(len(out), s + n); out[s:e] += (tone * env * vol)[: e - s]

    prog = PROGS[seed % len(PROGS)]
    tr = rng.choice([-3, -2, 0, 0, 2, 3])
    step = DUR / 4
    for i, (root, minor) in enumerate(prog):
        root += tr
        ch = [root, root + (3 if minor else 4), root + 7]
        t0 = i * step + 0.2
        piano(m2f(root - 24), t0, step + 1.5, 0.30)
        piano(m2f(root - 12), t0 + 0.02, step + 1.5, 0.18)
        pattern = rng.choice([[0, 1, 2, 1], [0, 2, 1, 2], [0, 1, 2, 3]])
        notes = ch + [root + 12]
        for j, p in enumerate(pattern):
            piano(m2f(notes[p] + 12), t0 + j * step / 4 + rng.uniform(-0.03, 0.03), 3.0, 0.16)
        if rng.random() < 0.8:  # gentle melody note
            mel = rng.choice([ch[2] + 12, root + 24, ch[1] + 24])
            piano(m2f(mel), t0 + step / 2 + 0.1, 3.0, 0.13)
    ir_t = np.arange(int(SR * 2.6)) / SR
    ir = np.random.default_rng(seed).standard_normal(len(ir_t)) * np.exp(-ir_t * 2.4); ir[0] = 1
    wet = fftconvolve(out, ir)[: len(out)]
    mix = out * 0.65 + wet / np.max(np.abs(wet)) * np.max(np.abs(out)) * 0.55
    fi, fo = int(0.6 * SR), int(2.2 * SR)
    mix[:fi] *= np.linspace(0, 1, fi); mix[-fo:] *= np.linspace(1, 0, fo)
    mix = mix / np.max(np.abs(mix)) * 0.75
    st = np.stack([mix, np.roll(mix, 400)], axis=1)
    wavfile.write(path, SR, (st * 32767).astype(np.int16))


# ---------------------------------------------------------------- layout
# text appended after the hook on the card
TAIL = [["Continue", "n"], ["Reading...", "n"], ["FULL", "r"], ["STORY", "r"], ["IN", "r"], ["THE", "r"], ["COMMENT", "r"]]
TAIL_RED = 5   # last N words are the red call-to-action (underlined)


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


def background(theme, rng):
    top, bot = np.array(theme["top"], float), np.array(theme["bot"], float)
    g = np.linspace(0, 1, H)[:, None, None]
    arr = (top * (1 - g) + bot * g).repeat(W, axis=1)
    bg = Image.fromarray(arr.astype(np.uint8))
    d = ImageDraw.Draw(bg)
    for _ in range(14):   # soft cloud / dune shapes
        y = rng.randint(200, H); r = rng.randint(200, 520); x = rng.randint(-200, W + 200)
        j = rng.randint(-12, 20)
        c = tuple(max(0, min(255, int(v + j))) for v in bg.getpixel((min(max(x, 0), W - 1), min(y, H - 1))))
        d.ellipse([x - r * 2, y - r // 2, x + r * 2, y + r // 2], fill=c)
    return bg.filter(ImageFilter.GaussianBlur(60))


def paper(theme, w, h, rng):
    p = Image.new("RGB", (w, h), theme["paper"])
    noise = np.random.default_rng(rng.randint(0, 9999)).normal(0, 5, (h // 4, w // 4))
    n = Image.fromarray(np.clip(128 + noise, 0, 255).astype(np.uint8)).resize((w, h), Image.BILINEAR)
    p = Image.composite(Image.new("RGB", (w, h), theme["edge"]), p, n.point(lambda v: max(0, v - 120) * 6))
    vg = Image.new("L", (w, h), 0)
    ImageDraw.Draw(vg).rounded_rectangle([30, 30, w - 30, h - 30], 40, fill=255)
    vg = vg.filter(ImageFilter.GaussianBlur(40))
    return Image.composite(p, Image.new("RGB", (w, h), theme["edge"]), vg)


# ---------------------------------------------------------------- render
def render(folder):
    s = json.load(open(os.path.join(folder, "story.json"), encoding="utf-8"))
    seed = zlib.crc32((folder + s["slug"]).encode())
    rng = random.Random(seed)
    theme = THEMES[seed % len(THEMES)]
    name, gender, age = pick_author(s, rng)
    hours = rng.randint(2, 23)

    words = tokens(s["hook"])
    words += [list(w) for w in TAIL]

    CX, CW = 54, W - 108
    PAD = 58
    TW = CW - 2 * PAD
    HEADER = 230
    size = 52
    while True:
        font = ImageFont.truetype(F_BOLD, size)
        LH = int(size * 1.36)
        pos, text_h = layout(words, font, TW, LH)
        CH = HEADER + text_h + 90
        if CH <= H - 230 or size <= 34: break
        size -= 1
    CY = max(120, (H - CH) // 2 + 20)

    base = background(theme, rng)
    # shadow
    sh = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh).rounded_rectangle([CX + 10, CY + 16, CX + CW + 10, CY + CH + 16], 34, fill=110)
    base = Image.composite(Image.new("RGB", (W, H), (60, 45, 30)), base, sh.filter(ImageFilter.GaussianBlur(18)))
    # paper card
    pc = paper(theme, CW, CH, rng)
    m = Image.new("L", (CW, CH), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, CW - 1, CH - 1], 34, fill=255)
    base.paste(pc, (CX, CY), m)
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([CX, CY, CX + CW, CY + CH], 34, outline=theme["border"], width=9)
    d.rounded_rectangle([CX + 14, CY + 14, CX + CW - 14, CY + CH - 14], 26, outline=theme["edge"], width=3)
    # spiral rings
    nring = 4
    for i in range(nring):
        rx = CX + 110 + i * 92
        d.rounded_rectangle([rx - 9, CY - 34, rx + 9, CY + 40], 9, fill=(70, 70, 74))
        d.rounded_rectangle([rx - 4, CY - 30, rx + 2, CY + 34], 3, fill=(160, 160, 166))
        d.ellipse([rx - 12, CY + 30, rx + 12, CY + 52], fill=(90, 70, 50))
    # corner tabs
    for i, c in enumerate(theme["tabs"]):
        x0 = CX + CW - 190 + i * 50
        d.polygon([(x0, CY + 2), (x0 + 34, CY + 2), (x0 + 74, CY - 70), (x0 + 40, CY - 70)], fill=c)
    # header
    av, am = make_avatar(gender, age, rng, 150)
    ax, ay = CX + PAD - 6, CY + 60
    d.ellipse([ax - 5, ay - 5, ax + 155, ay + 155], fill=(255, 255, 255))
    base.paste(av, (ax, ay), am)
    nf = ImageFont.truetype(F_BOLD, 48)
    mf = ImageFont.truetype(F_REG, 34)
    tx = ax + 185
    d.text((tx, ay + 22), name, font=nf, fill=(25, 25, 25))
    d.text((tx, ay + 88), f"{hours} hours ago  ·  {SITE}", font=mf, fill=(105, 105, 105))
    TX, TY = CX + PAD, CY + HEADER

    n_words = len(words)
    hook_n = n_words - len(TAIL)
    START, END = 0.0, 0.0   # full text is visible from the very first frame
    hl_pad = 6

    wav = os.path.join(tempfile.gettempdir(), f"music_{seed}.wav")
    make_music(seed, wav)
    out = os.path.join(folder, "video.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
                          "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out],
                         stdin=subprocess.PIPE)
    last = None
    cache_n, cache_img = -1, None
    for fi in range(FPS * DUR):
        t = fi / FPS
        shown = n_words if t >= END else (0 if t < START else min(hook_n, int((t - START) / (END - START) * hook_n) + 1))
        if shown != cache_n:
            img = base.copy(); dd = ImageDraw.Draw(img)
            for k in range(shown):   # highlight backgrounds first
                w, st = words[k]
                if st == "y":
                    x, y, ww = pos[k]
                    ext = font.getlength(" ") if k + 1 < shown and words[k + 1][1] == "y" and pos[k + 1][1] == y else 0
                    dd.rectangle([TX + x - hl_pad, TY + y - 2, TX + x + ww + ext + hl_pad, TY + y + size + 6], fill=theme["hl"])
            for k in range(shown):
                w, st = words[k]
                x, y, ww = pos[k]
                dd.text((TX + x, TY + y), w, font=font, fill=theme["red"] if st == "r" else theme["text"])
            cache_n, cache_img = shown, img
        frame = cache_img
        if t >= END:   # pulse underline under "FULL STORY IN THE COMMENT" (each line separately)
            a = 0.5 + 0.5 * math.sin((t - END) * 5)
            frame = frame.copy(); fd = ImageDraw.Draw(frame)
            col = tuple(int(c * a + 255 * (1 - a)) for c in theme["red"])
            lines = {}
            for k in range(n_words - TAIL_RED, n_words):
                x, y, ww = pos[k]
                lo, hi = lines.get(y, (x, x + ww))
                lines[y] = (min(lo, x), max(hi, x + ww))
            for y, (lo, hi) in lines.items():
                fd.line([TX + lo, TY + y + size + 4, TX + hi, TY + y + size + 4], fill=col, width=5)
        z = 1 + 0.03 * (t / DUR)
        zw, zh = int(W * z), int(H * z)
        fr = frame.resize((zw, zh), Image.BILINEAR).crop(((zw - W) // 2, (zh - H) // 2, (zw - W) // 2 + W, (zh - H) // 2 + H))
        p.stdin.write(fr.tobytes())
        last = fr
    p.stdin.close(); p.wait()
    if p.returncode != 0:
        raise SystemExit("ffmpeg failed for " + folder)
    last.save(os.path.join(folder, "thumb.jpg"), quality=88)
    try: os.remove(wav)
    except OSError: pass
    print(f"rendered {folder}  author={name}  font={size}", flush=True)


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
