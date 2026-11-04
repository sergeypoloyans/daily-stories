"""Validate story.json files without rendering videos (rendering happens on GitHub).

usage: python3 generator/check.py posts/2026-11-04
Prints one line per story and exits with code 1 if anything must be fixed.
"""
import glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import ImageFont
import render

TERMINAL = re.compile(r'[.!?…]["”\']?$')


def all_authors(exclude_dir):
    names = {}
    for sj in glob.glob("posts/*/*/story.json"):
        d = os.path.dirname(sj)
        if d.startswith(exclude_dir.rstrip("/") + "/"):
            continue
        try:
            a = (json.load(open(sj, encoding="utf-8")).get("author") or {}).get("name")
        except Exception:
            continue
        if a:
            names[a.strip().lower()] = d
    return names


def font_size_for(story):
    words = render.tokens(story["hook"]) + [list(w) for w in render.TAIL]
    CW = render.W - 108
    TW = CW - 2 * 58
    size = 52
    while True:
        font = ImageFont.truetype(render.F_BOLD, size)
        LH = int(size * 1.36)
        _, text_h = render.layout(words, font, TW, LH)
        CH = 230 + text_h + 90
        if CH <= render.H - 230 or size <= 34:
            return size, CH <= render.H - 230
        size -= 1


def check_folder(day_dir):
    errors, seen_authors = 0, {}
    used = all_authors(day_dir)
    for sj in sorted(glob.glob(os.path.join(day_dir, "*", "story.json"))):
        d = os.path.dirname(sj)
        problems = []
        try:
            s = json.load(open(sj, encoding="utf-8"))
        except Exception as e:
            print(f"ERROR {d}: invalid JSON: {e}")
            errors += 1
            continue
        for k in ("title", "slug", "author", "hook", "ending", "caption"):
            if not s.get(k):
                problems.append(f"missing '{k}'")
        if problems:
            print(f"ERROR {d}: " + "; ".join(problems)); errors += 1; continue
        if s["slug"] != os.path.basename(d):
            problems.append(f"slug '{s['slug']}' != folder name")
        a = s["author"]
        if a.get("gender") not in ("f", "m") or a.get("age") not in ("old", "mid"):
            problems.append("author gender/age must be f|m and old|mid")
        key = (a.get("name") or "").strip().lower()
        if len(key.split()) < 2:
            problems.append("author needs first and last name")
        if key in used:
            problems.append(f"author '{a['name']}' already used in {used[key]}")
        if key in seen_authors:
            problems.append(f"author '{a['name']}' repeated in {seen_authors[key]}")
        seen_authors[key] = d
        styles = [st for _, st in s["hook"]]
        if any(st not in ("n", "y", "r", "b") for st in styles):
            problems.append("hook style must be n, y or r")
        hook_text = " ".join(t for t, _ in s["hook"]).strip()
        hw = len(hook_text.split())
        if not 115 <= hw <= 180:
            problems.append(f"hook has {hw} words (need 130-165)")
        if TERMINAL.search(hook_text):
            problems.append("hook must end mid-sentence (no final . ! ?)")
        if styles.count("y") < 1 or styles.count("r") < 1:
            problems.append("hook needs at least one 'y' and one 'r' part")
        if not s["ending"].lstrip().startswith("..."):
            problems.append("ending must start with '...'")
        ew = len(s["ending"].split())
        total = hw + ew
        if not 1000 <= total <= 1550:
            problems.append(f"full story (hook+ending) has {total} words (need 1000-1500; ending ~850-1350)")
        size, fits = font_size_for(s)
        if not fits or size < 38:
            problems.append(f"hook too long for the card (font {size}px) - shorten it")
        if problems:
            errors += 1
            print(f"ERROR {d}: " + "; ".join(problems))
        else:
            print(f"ok    {d}  hook={hw}w ending={ew}w total={hw + ew}w font={size}px author={a['name']}")
    return errors


if __name__ == "__main__":
    dirs = sys.argv[1:]
    if not dirs:
        sys.exit("usage: python3 generator/check.py posts/YYYY-MM-DD")
    total = sum(check_folder(d) for d in dirs)
    print("ALL OK" if not total else f"{total} story(ies) need fixing")
    sys.exit(1 if total else 0)
