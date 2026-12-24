"""Render (if needed) and publish every story that has not been published yet to WordPress.

Videos are rendered here, on the GitHub runner, and are never committed to git.

Env vars (set in GitHub: Settings -> Secrets and variables -> Actions):
  WP_URL           e.g. https://blogig.site            (secret or variable)
  WP_USER          WordPress username                   (secret)
  WP_APP_PASSWORD  Application password                 (secret)
  WP_STATUS        draft | publish   (optional variable, default: draft)
  WP_CATEGORY      category ID       (optional variable)
  DRY_RUN          1 = only render (no WordPress), to test the runner
"""
import base64, glob, html, json, os, re, sys, time, traceback, urllib.error, urllib.request
from datetime import datetime, timezone

WP_URL = (os.environ.get("WP_URL") or "https://blogig.site").rstrip("/")
USER = os.environ.get("WP_USER") or ""
PASS = (os.environ.get("WP_APP_PASSWORD") or "").strip()
STATUS = (os.environ.get("WP_STATUS") or "draft").strip() or "draft"
CATEGORY = (os.environ.get("WP_CATEGORY") or "").strip()
DRY_RUN = (os.environ.get("DRY_RUN") or "").strip().lower() in ("1", "true", "yes")
MAX_PER_RUN = int(os.environ.get("MAX_PER_RUN") or "160")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "generator"))

missing = [k for k, v in (("WP_URL", WP_URL), ("WP_USER", USER), ("WP_APP_PASSWORD", PASS)) if not v]
if missing and not DRY_RUN:
    print("ERROR: these GitHub secrets are missing or empty: " + ", ".join(missing))
    print("Add them in Settings -> Secrets and variables -> Actions -> 'Secrets' tab -> New repository secret.")
    sys.exit(1)

AUTH = "Basic " + base64.b64encode(f"{USER}:{PASS}".encode()).decode()
UA = "Mozilla/5.0 (daily-stories publisher)"


class WPError(Exception):
    pass


def api(path, data=None, headers=None, method=None, tries=5):
    url = f"{WP_URL}/wp-json/wp/v2/{path}"
    h = {"Authorization": AUTH, "User-Agent": UA, "Accept": "application/json"}
    h.update(headers or {})
    last = ""
    attempt, limit = 0, tries
    while attempt < limit:
        attempt += 1
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        throttled = False
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")[:800]
            last = f"HTTP {e.code} on {path}: {body}"
            if e.code in (401, 403):
                raise WPError("WordPress rejected the login (check WP_USER / WP_APP_PASSWORD). " + last)
            if e.code not in (408, 429, 500, 502, 503, 504, 520, 522, 524):
                raise WPError(last)
            if e.code == 429:          # host rate limit (EasyWP): wait longer, try more often
                throttled = True
                limit = max(limit, 6)
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            last = f"{type(e).__name__} on {path}: {e}"
        wait = 60 * attempt if throttled else 20 * attempt
        if attempt >= limit:
            break
        print(f"  attempt {attempt}/{limit} failed ({last[:160]}), retrying in {wait}s", flush=True)
        time.sleep(wait)
    raise WPError(last)


def upload(path, mime, name, parent=None):
    with open(path, "rb") as f:
        data = f.read()
    return api("media" + (f"?post={parent}" if parent else ""), data=data, headers={
        "Content-Type": mime,
        "Content-Disposition": f'attachment; filename="{name}"',
    }, method="POST")


def full_story_text(story):
    """Hook (plain text) + ending joined into one continuous story."""
    hook = " ".join(t.strip() for t, _ in story["hook"]).strip()
    ending = story["ending"].strip()
    if ending.startswith("..."):
        ending = ending[3:].lstrip()
    elif ending.startswith("\u2026"):
        ending = ending[1:].lstrip()
    # teaser hook ("...something far worse...") -> end it with a period and start a new paragraph;
    # mid-sentence hook ("...a note she") -> continue the same sentence
    m = re.search(r'(\.\.\.|\u2026)\.*(["\u201d\']?)$', hook)
    if m:
        hook = hook[:m.start()].rstrip() + "." + m.group(2)
        return hook + "\n\n" + ending
    return hook + " " + ending


def build_content(story):
    """Post content: only the story text, no images, no video."""
    paras = [p.strip() for p in full_story_text(story).split("\n") if p.strip()]
    return "\n\n".join(
        f"<!-- wp:paragraph -->\n<p>{html.escape(p, quote=False)}</p>\n<!-- /wp:paragraph -->" for p in paras)


def ensure_rendered(d):
    if os.path.exists(f"{d}/video.mp4") and os.path.exists(f"{d}/thumb.jpg"):
        return
    import render  # generator/render.py
    t0 = time.time()
    render.render(d)
    print(f"  rendered in {time.time() - t0:.0f}s", flush=True)


def main():
    folders = sorted(os.path.dirname(p) for p in glob.glob("posts/*/*/story.json"))
    pending = [d for d in folders if not os.path.exists(f"{d}/published.json")]
    if len(pending) > MAX_PER_RUN:
        print(f"{len(pending)} pending, this run handles the first {MAX_PER_RUN}.")
        pending = pending[:MAX_PER_RUN]
    print(f"{len(pending)} story(ies) to {'render (dry run)' if DRY_RUN else 'render + publish as ' + repr(STATUS)}.")
    if DRY_RUN:
        if not pending:
            pending = folders[-2:]   # nothing pending: test-render the 2 latest stories
            print("dry run: test-rendering " + ", ".join(pending))
        for d in pending:
            ensure_rendered(d)
        return
    me = api("users/me?context=edit")
    print(f"Logged in to {WP_URL} as {me.get('name')}")
    errors = 0
    for i, d in enumerate(pending):
        try:
            had_video = os.path.exists(f"{d}/video.mp4")
            ensure_rendered(d)
            if i:
                time.sleep(15)   # be gentle with the host (EasyWP answers 429 when requests come too fast)
            publish_one(d)
            if os.path.exists(f"{d}/publish_error.txt"):
                os.remove(f"{d}/publish_error.txt")
        except Exception as e:
            errors += 1
            msg = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')}\n{e}\n\n{traceback.format_exc()}"
            open(f"{d}/publish_error.txt", "w").write(msg)
            print(f"FAIL {d}: {e}", flush=True)
    print(f"done: {len(pending) - errors} published, {errors} failed")
    if errors:
        sys.exit(1)


def publish_one(d):
    """1) create the post as 'pending' (the plugin only imports drafts, so it can't grab it half-done),
    2) upload the video attached to that post (not shown in the content),
    3) switch the post to its final status (draft by default)."""
    story = json.load(open(f"{d}/story.json", encoding="utf-8"))
    date = d.split("/")[1]
    base = f"{date}-{story['slug']}".replace("_", "-")
    prog_path = f"{d}/upload_progress.json"
    prog = json.load(open(prog_path)) if os.path.exists(prog_path) else {}
    if "post" not in prog:
        # never create the same story twice: look for a post with this story's unique slug first
        try:
            found = api(f"posts?slug={base}&status=draft,pending,publish,future,private&context=edit", tries=3)
        except WPError:
            found = []
        if found:
            prog["post"] = {"id": found[0]["id"]}
            print(f"  already on the site as post {found[0]['id']} - reusing it", flush=True)
            try:
                vids = api(f"media?parent={found[0]['id']}&media_type=video&context=edit", tries=3)
            except WPError:
                vids = []
            if vids:
                prog["video"] = {"id": vids[0]["id"]}
            json.dump(prog, open(prog_path, "w"))
    if "post" not in prog:
        post = {
            "title": story["title"],
            "slug": base,
            "content": build_content(story),
            "status": "pending",
            "excerpt": "",
        }
        if CATEGORY.isdigit():
            post["categories"] = [int(CATEGORY)]
        created = api("posts", data=json.dumps(post).encode(),
                      headers={"Content-Type": "application/json"}, method="POST", tries=2)
        prog["post"] = {"id": created["id"]}
        json.dump(prog, open(prog_path, "w"))
    post_id = prog["post"]["id"]
    if "video" not in prog:
        v = upload(f"{d}/video.mp4", "video/mp4", base + ".mp4", parent=post_id)
        prog["video"] = {"id": v["id"]}
        json.dump(prog, open(prog_path, "w"))
    # cover image (first frame of the video) = featured image: preview picture for the story link
    # (YieldStudio article / Facebook). Optional - a failure here never blocks the story.
    if "thumb" not in prog and os.path.exists(f"{d}/thumb.jpg"):
        try:
            t = upload(f"{d}/thumb.jpg", "image/jpeg", base + ".jpg", parent=post_id)
            prog["thumb"] = {"id": t["id"]}
            json.dump(prog, open(prog_path, "w"))
        except Exception as e:  # noqa: BLE001
            print(f"  thumb upload failed (ignored): {e}", flush=True)
    final_data = {"status": STATUS}
    if "thumb" in prog:
        final_data["featured_media"] = prog["thumb"]["id"]
    final = api(f"posts/{post_id}", data=json.dumps(final_data).encode(),
                headers={"Content-Type": "application/json"}, method="POST", tries=3)
    json.dump({
        "post_id": post_id, "link": final.get("link"), "status": final.get("status"),
        "video_id": prog["video"]["id"],
        "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }, open(f"{d}/published.json", "w"), indent=2)
    os.remove(prog_path)
    print(f"OK  {d}  ->  post {post_id} ({final.get('status')}), {len(full_story_text(story).split())} words", flush=True)

if __name__ == "__main__":
    main()
