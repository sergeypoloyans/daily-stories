"""Compact list of recent story titles and all author names, to avoid repeats cheaply.

usage: python3 generator/titles.py [days=30]
"""
import glob, json, os, sys
from datetime import date, timedelta

days = int(sys.argv[1]) if len(sys.argv) > 1 else 30
cutoff = (date.today() - timedelta(days=days)).isoformat()
titles, authors = [], []
for sj in sorted(glob.glob("posts/*/*/story.json")):
    day = sj.split("/")[1]
    try:
        s = json.load(open(sj, encoding="utf-8"))
    except Exception:
        continue
    name = (s.get("author") or {}).get("name")
    if name:
        authors.append(name)
    if day >= cutoff:
        titles.append(s.get("title", ""))
print(f"RECENT TITLES ({len(titles)}): " + " | ".join(titles))
print(f"USED AUTHOR NAMES ({len(authors)}): " + ", ".join(sorted(set(authors))))
