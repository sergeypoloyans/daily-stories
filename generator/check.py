"""Validate story.json files without rendering videos (rendering happens on GitHub).

usage: python3 generator/check.py posts/2026-11-04
Prints one line per story and exits with code 1 if anything must be fixed.
"""
import glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import ImageFont
import render

TERMINAL = re.compile(r'[.!?…]["”\']?$')
ELLIPSIS = re.compile(r'(\.\.\.|…)\.*["\u201d\']?$')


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


def font_size_for(folder, story):
    P = render.plan(folder, story)
    return P["size"], P["fits"] and P["size"] >= 36


def story_problems(d, s):
    """Content/layout rules for one story (everything except author uniqueness)."""
    problems = []
    styles = [st for _, st in s["hook"]]
    if any(st not in ("n", "y", "r", "b") for st in styles):
        problems.append("hook style must be n, y or r")
    hook_text = " ".join(t for t, _ in s["hook"]).strip()
    hw = len(hook_text.split())
    if not 85 <= hw <= 150:
        problems.append(f"hook has {hw} words (need 90-140)")
    if TERMINAL.search(hook_text) and not ELLIPSIS.search(hook_text):
        problems.append("hook must end with a cliffhanger: mid-sentence or with '...'")
    if styles.count("r") < 2:
        problems.append("hook needs 3-6 short 'r' (red) key phrases")
    red_words = sum(len(t.split()) for t, st in s["hook"] if st == "r")
    if red_words > 40:
        problems.append(f"too much red ({red_words} words) - keep 'r' to short key phrases")
    if not s["ending"].lstrip().startswith("..."):
        problems.append("ending must start with '...'")
    ew = len(s["ending"].split())
    total = hw + ew
    if not 2700 <= total <= 3300:
        problems.append(f"full story (hook+ending) has {total} words (need 2700-3300; ending ~2600-3150)")
    size, fits = font_size_for(d, s)
    if not fits:
        problems.append(f"hook too long for the card (font {size}px) - shorten it")
    return problems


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
        problems += story_problems(d, s)
        if problems:
            errors += 1
            print(f"ERROR {d}: " + "; ".join(problems))
        else:
            hw = len(" ".join(t for t, _ in s["hook"]).split()); ew = len(s["ending"].split())
            print(f"ok    {d}  hook={hw}w ending={ew}w total={hw + ew}w author={a['name']}")
    return errors


if __name__ == "__main__":
    dirs = sys.argv[1:]
    if not dirs:
        sys.exit("usage: python3 generator/check.py posts/YYYY-MM-DD")
    total = sum(check_folder(d) for d in dirs)
    print("ALL OK" if not total else f"{total} story(ies) need fixing")
    sys.exit(1 if total else 0)
