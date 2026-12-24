"""Write new stories with the OpenAI API (gpt-6-luna by default) - no Claude subscription needed.

usage: python3 generator/ai_generate.py --count 50 [--max-day 250] [--model gpt-6-luna] [--out posts]

Env: OPENAI_API_KEY (GitHub secret).
Every story is validated with the same rules as generator/check.py; a story that fails is sent
back to the model with the list of problems (up to 3 tries). Author names are chosen here, from
name lists, so they are always unique. Stories are written to posts/<today Yerevan>/NN_slug/story.json.
"""
import argparse, glob, json, os, random, re, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check  # noqa: E402

API = "https://api.openai.com/v1/responses"
YEREVAN = timezone(timedelta(hours=4))

TOPICS = [
    "a cheating spouse", "a secret second family", "a will and an inheritance fight", "ungrateful adult children",
    "cruel in-laws", "a stepfamily", "a wedding gone wrong", "a hospital", "a neighbor or the HOA",
    "the workplace / a cruel boss", "a stranger's kindness repaid years later", "a secret from the past",
    "a holiday family dinner", "a best friend's betrayal", "a sister or brother's betrayal",
    "a retirement / pension / savings betrayal", "a house sold or taken behind her back", "a family business",
    "an adoption secret", "a grandchild who stands up for grandma", "a first love who returns",
    "a restaurant / diner and a generous customer", "a lottery or sudden money", "a reading of a will at a lawyer's office",
]
FUNNY = "a light, funny story (a joke-style family story with a punchline teased, no cruelty)"

F_OLD = "Margaret Dorothy Helen Betty Joan Shirley Patricia Barbara Carol Judith Linda Sandra Nancy Donna Sharon Brenda Janet Diane Gloria Martha Evelyn Frances Ruth Lois Marilyn Beverly Phyllis Doris Irene Norma Peggy Jean Marion Rosemary Eleanor Louise Agnes Edith Harriet Mildred Vivian Constance Lorraine Bernice Geraldine Elaine Maureen Rita Darlene Wanda Arlene Audrey Gwendolyn Rosalind Imogen Beatrice Clara Hazel Ida Josephine Lillian Mabel Opal Pearl Sylvia Thelma Vera Winifred Yvonne Annette Colleen Delores Eileen Florence Georgia Hilda Iris Jacqueline Kathleen Lucille Myrtle Nadine Ophelia Paulette Roberta Stella Teresa Verna Wilma".split()
F_MID = "Jennifer Michelle Amanda Melissa Stephanie Rebecca Laura Heather Nicole Angela Rachel Christina Kelly Erin Megan Lindsay Tara Natalie Vanessa Holly Monica Kristen Andrea Leah Allison Brooke Courtney Danielle Hannah Jasmine Kendra Lauren Molly Paige Shannon Tiffany Whitney Alicia Bethany Carmen Diana Felicia Gina Hailey Jillian Kara Lacey Marissa Nadia Olivia Renee Sabrina Tamara Valerie".split()
M_OLD = "Harold Walter Frank Raymond George Arthur Eugene Ralph Howard Albert Kenneth Donald Gerald Roger Dennis Leonard Stanley Herbert Clarence Vernon Lloyd Wallace Douglas Norman Russell Bernard Theodore Calvin Earl Floyd Gordon Harvey Irving Lester Martin Melvin Morris Otis Percy Roland Sidney Victor Wendell".split()
M_MID = "Michael David Jason Brian Kevin Eric Ryan Justin Brandon Adam Nathan Derek Travis Marcus Shane Trevor Grant Kyle Dustin Caleb Colin Evan Garrett Jared Logan Mitchell Owen Preston Reid Spencer Tyler Wesley".split()
LAST = "Anderson Baker Barnes Bennett Brooks Bryant Butler Campbell Carter Coleman Collins Cooper Crawford Davidson Dawson Dixon Douglas Edwards Ellis Evans Fisher Fleming Foster Gardner Gibson Gordon Graham Grant Griffin Hamilton Hansen Harper Hawkins Hayes Henderson Holland Holmes Howard Hudson Hughes Hunter Jensen Jordan Kelley Kennedy Knight Lawson Lindgren Lowe Marshall Mason Matthews McCarthy McKenzie Meyer Mills Mitchell Morgan Murphy Nash Nelson Newman Norris Olsen Owens Palmer Parker Patterson Payne Perkins Porter Powell Quinn Reynolds Richards Riley Robertson Russell Sanders Shaw Sherman Simmons Spencer Stanley Stevens Stewart Sullivan Sutton Thornton Tucker Turner Wagner Walsh Warren Watkins Weaver Webb Wells Wheeler Whitaker Willis Woods Wyatt Yates Abbott Ashford Beckett Blackwell Calloway Danforth Ellsworth Fairbanks Galloway Hargrove Holloway Kingsley Langford Merriweather Prescott Radcliffe Sinclair Thatcher Underwood Whitfield Winslow".split()

RULES = open(os.path.join(HERE, "..", "CLAUDE.md"), encoding="utf-8").read()
RULES = RULES[RULES.index("## Writing rules — the HOOK"):]

SYSTEM = f"""You write short, gripping, ORIGINAL family-drama stories for a Facebook storytelling page.
Each story has a HOOK (shown on a 15-second video card, ending on a cliffhanger) and an ENDING
(the rest of the story, published on a website). Write in simple, natural American English.

{RULES}

Output format notes:
- `hook` is a list of segments {{"text", "style"}}; style "n" normal, "r" dark-red emphasis for 3-6 SHORT key
  phrases, "y" yellow highlight (0-2 per hook). Segments are joined with spaces when shown, so start a segment
  with punctuation like ". " only when the previous segment ended mid-sentence.
- LENGTH IS CHECKED BY A PROGRAM. The hook MUST be 100-125 words in total (about 10-14 short sentences,
  count them) and MUST end mid-sentence or with "..." - never reveal the twist.
- The ending MUST start with "..." and be 2700-3000 words: about 110-150 short paragraphs of dialogue and action
  separated by blank lines ("\\n\\n"). Too short is the most common mistake - keep telling scenes until the end.
- `caption`: one SHORT line (max 15 words), no names, ending with "Full story in the comments 👇".
"""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["title", "hook", "ending", "caption"],
    "properties": {
        "title": {"type": "string"},
        "hook": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["text", "style"],
            "properties": {"text": {"type": "string"}, "style": {"type": "string", "enum": ["n", "r", "y"]}}}},
        "ending": {"type": "string"},
        "caption": {"type": "string"},
    },
}


TITLE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["title"],
                "properties": {"title": {"type": "string"}}}
SEEN_TITLES = set()          # lower-case titles of the last weeks + this run
TITLES_LOCK = threading.Lock()


def claim_title(title):
    with TITLES_LOCK:
        k = re.sub(r"[^a-z0-9 ]", "", title.lower()).strip()
        if k in SEEN_TITLES:
            return False
        SEEN_TITLES.add(k)
        return True


HOOK_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["hook"],
    "properties": {"hook": SCHEMA["properties"]["hook"]},
}


def used_authors():
    out = set()
    for sj in glob.glob("posts/*/*/story.json"):
        try:
            n = (json.load(open(sj, encoding="utf-8")).get("author") or {}).get("name")
            if n:
                out.add(n.strip().lower())
        except Exception:
            pass
    return out


def recent_titles(n=150):
    t = []
    for sj in sorted(glob.glob("posts/*/*/story.json"))[-n:]:
        try:
            t.append(json.load(open(sj, encoding="utf-8")).get("title", ""))
        except Exception:
            pass
    return [x for x in t if x]


def pick_author(rng, used):
    r = rng.random()
    gender, age, pool = ("f", "old", F_OLD) if r < 0.7 else ("m", "old", M_OLD) if r < 0.82 else \
        ("f", "mid", F_MID) if r < 0.94 else ("m", "mid", M_MID)
    for _ in range(500):
        name = f"{rng.choice(pool)} {rng.choice(LAST)}"
        if name.lower() not in used:
            used.add(name.lower())
            return {"name": name, "gender": gender, "age": age}
    raise SystemExit("ran out of unique author names - extend the name lists")


def call_openai(model, messages, key, schema=None, name="story"):
    body = {
        "model": model,
        "reasoning": {"effort": "low"},
        "input": messages,
        "max_output_tokens": 20000,
        "text": {"format": {"type": "json_schema", "name": name, "schema": schema or SCHEMA, "strict": True}},
    }
    req = urllib.request.Request(API, data=json.dumps(body).encode(), method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                res = json.load(r)
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:500]
            if e.code in (401, 403):
                raise SystemExit(f"OpenAI rejected the API key ({e.code}): {msg}")
            if e.code == 429 and "quota" in msg.lower():
                raise SystemExit(f"OpenAI: no credit left on the account (insufficient_quota). Top up the balance. {msg}")
            if e.code == 404:
                raise SystemExit(f"OpenAI: model '{model}' not available for this key: {msg}")
            if attempt == 5:
                raise RuntimeError(f"OpenAI HTTP {e.code}: {msg}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == 5:
                raise RuntimeError(f"OpenAI network error: {e}")
        time.sleep(min(60, 5 * 2 ** attempt))
    usage = res.get("usage") or {}
    for item in res.get("output", []):
        if item.get("type") == "message":
            for c in item.get("content", []):
                if c.get("type") == "output_text":
                    return c["text"], usage
                if c.get("type") == "refusal":
                    raise RuntimeError("model refused: " + c.get("refusal", ""))
    raise RuntimeError(f"no text in OpenAI response (status {res.get('status')}): {json.dumps(res)[:300]}")


def slugify(title):
    s = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
    return "_".join(s.split("_")[:5]) or "story"


def unique_title(story, num, model, key, tokens):
    """Make the title unique among recent stories: ask only for a new title (cheap)."""
    for _ in range(3):          # unique title: ask only for a new title (cheap)
        if claim_title(story["title"]):
            break
        q = [{"role": "user", "content": "Give this story a NEW intriguing title, 1-4 words, no spoilers, different from: "
              + story["title"] + ". Hook: " + " ".join(t for t, _ in story["hook"])[:600] + ' Return {"title": "..."}.'}]
        try:
            t3, u3 = call_openai(model, q, key, TITLE_SCHEMA, "title")
            tokens[0] += u3.get("input_tokens", 0); tokens[1] += u3.get("output_tokens", 0)
            story["title"] = json.loads(t3)["title"].strip()
            story["slug"] = f"{num:02d}_{slugify(story['title'])}"
        except (RuntimeError, json.JSONDecodeError, KeyError):
            break


def write_one(job, model, key):
    """Returns (story_dict | None, log_line, usage_totals)."""
    num, author, topic, avoid, day_dir = job
    user = (f"Write ONE new story.\nTopic: {topic}.\nNarrator: {author['name']} "
            f"({'woman' if author['gender'] == 'f' else 'man'}, {'in their 60s-70s' if author['age'] == 'old' else 'in their 30s-40s'}), "
            f"first person. Use this narrator's name nowhere in the hook.\n"
            f"Invent fresh names for every other character (spouse, children, lawyer...); start them with the letters "
            f"{', '.join(random.sample('ABCDEGHJKLMNRSTVW', 4))}. Never use the overused names Frank, Peter, Elaine, Claire, "
            f"Daniel, Owen, Mr. Bell, Mr. Harris, Lily, Margaret.\n"
            f"Do NOT reuse these recent titles or their plots: {' | '.join(avoid)}\nReturn only the JSON.")
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    tokens = [0, 0]
    problems = []
    for attempt in range(3):
        try:
            text, usage = call_openai(model, messages, key)
        except RuntimeError as e:
            problems = [str(e)]
            continue
        tokens[0] += usage.get("input_tokens", 0); tokens[1] += usage.get("output_tokens", 0)
        try:
            raw = json.loads(text)
        except json.JSONDecodeError:
            problems = ["invalid JSON"]; continue
        story = {
            "title": raw["title"].strip(),
            "slug": f"{num:02d}_{slugify(raw['title'])}",
            "author": author,
            "hook": [[h["text"].strip(), h["style"]] for h in raw["hook"] if h["text"].strip()],
            "ending": raw["ending"].strip(),
            "caption": raw["caption"].strip(),
        }
        folder = os.path.join(day_dir, story["slug"])
        problems = check.story_problems(folder, story)
        # only the hook is wrong -> cheap fix: rewrite just the hook (the long ending is kept)
        for _ in range(3):
            if not problems or not all(p.startswith(("hook", "too much red")) for p in problems):
                break
            hw = len(" ".join(t for t, _ in story["hook"]).split())
            fix = [{"role": "system", "content": SYSTEM},
                   {"role": "user", "content": "Here is a story hook that breaks the rules: " + json.dumps(story["hook"], ensure_ascii=False)
                    + f"\nProblems: {'; '.join(problems)}. It has {hw} words.\nRewrite ONLY the hook: 100-120 words, same events, "
                    "same last words / cliffhanger (the ending continues from them: " + json.dumps(story["ending"][:200], ensure_ascii=False)
                    + "), 3-6 short 'r' phrases. Return {\"hook\": [...]}."}]
            try:
                t2, u2 = call_openai(model, fix, key, HOOK_SCHEMA, "hook")
            except RuntimeError:
                break
            tokens[0] += u2.get("input_tokens", 0); tokens[1] += u2.get("output_tokens", 0)
            try:
                story["hook"] = [[h["text"].strip(), h["style"]] for h in json.loads(t2)["hook"] if h["text"].strip()]
            except (json.JSONDecodeError, KeyError):
                break
            problems = check.story_problems(folder, story)
        if not problems:
            unique_title(story, num, model, key, tokens)
            return story, f"ok    {story['slug']} ({author['name']}) after {attempt + 1} try (hook fixed)", tokens
        hw = len(" ".join(t for t, _ in story["hook"]).split())
        ew = len(story["ending"].split())
        if problems:
            problems.append(f"(your hook now has {hw} words - target 110; your ending has {ew} words - target 2850)")
        if not problems:
            unique_title(story, num, model, key, tokens)
            return story, f"ok    {story['slug']} ({author['name']}) after {attempt + 1} try", tokens
        messages += [{"role": "assistant", "content": text},
                     {"role": "user", "content": "Fix these problems and return the full corrected JSON: " + "; ".join(problems)}]
    return None, f"FAIL  #{num} ({author['name']}): " + "; ".join(problems), tokens


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=50)
    ap.add_argument("--max-day", type=int, default=250, help="stop when today's folder has this many stories")
    ap.add_argument("--model", default=os.environ.get("OPENAI_MODEL") or "gpt-6-luna")
    ap.add_argument("--out", default="posts")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()

    key = (os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key:
        raise SystemExit("ERROR: GitHub secret OPENAI_API_KEY is missing or empty "
                         "(Settings -> Secrets and variables -> Actions -> New repository secret).")
    today = datetime.now(YEREVAN).strftime("%Y-%m-%d")
    day_dir = os.path.join(a.out, today)
    existing = sorted(glob.glob(os.path.join(day_dir, "*", "story.json")))
    have = len(existing)
    n = min(a.count, a.max_day - have)
    if n <= 0:
        print(f"{today}: already {have} stories (limit {a.max_day}) - nothing to do"); return
    start = max([int(os.path.basename(os.path.dirname(p)).split("_")[0]) for p in existing] or [0]) + 1

    rng = random.Random()
    used = used_authors()
    avoid = recent_titles()
    for t in recent_titles(4000):
        SEEN_TITLES.add(re.sub(r"[^a-z0-9 ]", "", t.lower()).strip())
    topics = TOPICS[:]
    rng.shuffle(topics)
    def make_job(i):
        topic = FUNNY if rng.random() < 0.1 else topics[i % len(topics)]
        return (start + i, pick_author(rng, used), topic, rng.sample(avoid, min(60, len(avoid))), day_dir)

    print(f"{today}: writing {n} stories with {a.model} (have {have}, limit {a.max_day})", flush=True)
    ok, tin, tout, tried, nxt = 0, 0, 0, 0, 0
    max_jobs = int(n * 1.6) + 2                    # failed stories are replaced, within a budget
    with ThreadPoolExecutor(a.workers) as ex:
        while ok < n and tried < max_jobs:
            batch = [make_job(nxt + k) for k in range(min(n - ok, max_jobs - tried))]
            nxt += len(batch); tried += len(batch)
            for story, line, tok in ex.map(lambda j: write_one(j, a.model, key), batch):
                print(line, flush=True)
                tin += tok[0]; tout += tok[1]
                if story and ok < n:
                    d = os.path.join(day_dir, story["slug"])
                    os.makedirs(d, exist_ok=True)
                    json.dump(story, open(os.path.join(d, "story.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                    ok += 1
    cost = tin / 1e6 * 0.10 + tout / 1e6 * 0.50
    print(f"DONE: {ok}/{n} stories written ({tried} attempted). Tokens in={tin} out={tout}, approx cost ${cost:.3f} (gpt-6-luna prices)")
    if ok == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
