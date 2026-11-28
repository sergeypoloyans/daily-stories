"""Bulk render: videos + hook text files for downloading (no publishing).

usage: python3 generator/bulk.py --out out --shard 0 --of 20 [--limit 3000] [posts ...]

Takes every story.json below the given folders (default: posts), numbers them 0001, 0002, ...
in a stable order and renders this shard's share (every N-th story) as:
  out/0001.mp4  - the video
  out/0001.txt  - title, author, the hook as plain text and the caption
"""
import argparse, glob, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render  # noqa: E402


def hook_text(hook):
    text = " ".join(part for part, _ in hook)
    text = re.sub(r"\s+([.,!?;:])", r"\1", text)      # "word ." -> "word."
    return re.sub(r"\s+", " ", text).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*", default=["posts"])
    ap.add_argument("--out", default="out")
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--of", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()

    stories = []
    for p in a.paths:
        stories += sorted(glob.glob(os.path.join(p, "**", "story.json"), recursive=True))
    if a.limit:
        stories = stories[: a.limit]
    os.makedirs(a.out, exist_ok=True)
    mine = [(i, sj) for i, sj in enumerate(stories) if i % a.of == a.shard]
    print(f"{len(stories)} stories in total, shard {a.shard + 1}/{a.of} renders {len(mine)}", flush=True)
    t0 = time.time()
    for k, (i, sj) in enumerate(mine, 1):
        num = f"{i + 1:04d}"
        mp4 = os.path.join(a.out, num + ".mp4")
        if os.path.exists(mp4):
            continue
        s = json.load(open(sj, encoding="utf-8"))
        render.render(os.path.dirname(sj), out=mp4)
        try:
            os.remove(os.path.join(a.out, num + ".jpg"))
        except OSError:
            pass
        a_ = s.get("author") or {}
        with open(os.path.join(a.out, num + ".txt"), "w", encoding="utf-8") as f:
            f.write(f"{s.get('title', '')}\n")
            f.write(f"Author: {a_.get('name', '')}\n\n")
            f.write(hook_text(s["hook"]) + "\n\n")
            if s.get("caption"):
                f.write(s["caption"] + "\n")
        print(f"  {k}/{len(mine)} done, {(time.time() - t0) / k:.1f} s per video", flush=True)


if __name__ == "__main__":
    main()
