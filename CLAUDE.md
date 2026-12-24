# Daily Stories — instructions for Claude

This repo produces short, intriguing family-drama stories for Facebook:
a 15-second vertical video (notebook-card design, slow piano; the "hook", ending mid-sentence) plus a written
continuation that is published to the WordPress site https://blogig.site.

Pipeline (50 stories per day, written by OpenAI gpt-6-luna via .github/workflows/generate.yml, hourly schedule; the first run of the day writes all 50):
1. Claude (scheduled run, 4 times a day) writes 10 new stories as
   `posts/YYYY-MM-DD/NN_slug/story.json` (text only) and pushes them.
2. GitHub Actions (`.github/workflows/publish.yml`) renders each `video.mp4` (15 s, 1080x1920,
   slow piano, drawn avatar) + `thumb.jpg` on the runner with `generator/render.py`, uploads them
   to WordPress (video attached to the post, NOT shown in it) and creates a draft post whose
   content is only the full story text (hook + ending, 2700–3300 words). It commits only `published.json`.
   Videos are NEVER committed to git (see .gitignore) — do not render or commit videos yourself.
3. The WordPress plugin "FB Reels Poster" imports the drafts and posts them to 20 Facebook pages
   (2 per page per day).

## Batch run procedure (10 stories per run, max 40 per day)

1. `git pull` on `main`.
2. Today = current date in Asia/Yerevan (YYYY-MM-DD). Count story folders in `posts/<today>/`.
   If there are already 40 or more, stop — today is done.
3. Run `python3 generator/titles.py` (cheap list of recent titles and all used author names).
   Do NOT open old story.json files — use this list to avoid repeating plots and author names.
4. Write the next 10 stories (or fewer if that reaches 40), continuing the numbering
   (e.g. 11–20 if 01–10 exist), slug format `NN_short_snake_case_title`.
5. Run `python3 generator/check.py posts/<today>`. Fix every ERROR line (too long hook,
   repeated author, hook not ending mid-sentence, ...) and re-run until it prints ALL OK.
   Do not render videos and do not view images — the checker already verifies the card layout.
6. `git add posts && git commit -m "Stories for <today> (NN-NN)" && git pull --rebase && git push`.

## story.json format

```json
{
  "title": "The Earring",
  "slug": "01_the_earring",
  "author": {"name": "Ellen Brooks", "gender": "f", "age": "old"},
  "hook": [
    ["My husband of 34 years kept a storage unit I didn't know about.", "n"],
    ["I found the key", "n"], ["taped under his desk drawer", "r"],
    [". I drove there alone. Inside was a crib. A rocking chair. And boxes of birthday cards — all addressed to a girl named Lily. The last one was dated", "n"],
    ["two weeks ago", "r"],
    [". When I showed him the key at dinner, he didn't deny it. He just said,", "n"],
    ["\"I was going to tell you after the holidays.\"", "r"],
    ["Then the doorbell rang. A young woman stood there holding a photo of me. Not of him.", "n"],
    ["Of me.", "y"],
    ["And what she said next made my knees give out...", "n"]
  ],
  "ending": "...\"You're my mother,\" she said quietly...",
  "caption": "34 years of marriage. One hidden key. 💔 Full story in the comments 👇"
}
```

Hook styles: `n` = normal text, `r` = dark-red emphasis, `y` = yellow highlighter (optional, 0–2 per hook).
Use `r` for 3–6 SHORT key words or phrases only (e.g. "died", "a second will", "$1.2 million",
the villain's cruel line) — never for long sentences. The renderer appends
a call-to-action such as "Continue Reading... FULL STORY IN THE COMMENT" (several variants). The card design (colours, pattern, font,
layout, headline) is chosen automatically per story — nothing to do for you.

`author`: an invented full name (first + last), different for every story and never reused;
`gender` `f`/`m` and `age` `old`/`mid` must match the narrator so the drawn avatar fits.
Mix per batch: about 7 of 10 older women, the rest older men and middle-aged narrators.

## Writing rules — the HOOK (what's on the video)

Modelled on the best-performing posts in this niche. Follow these patterns:

1. FIRST SENTENCE = a complete, shocking, concrete event with a number/time and close family:
   "Fifteen years ago I walked into my bedroom and found my husband in my bed — with my sister."
   "My husband of 31 years had a heart attack and died. I was holding his hand."
   "I was cleaning out my husband's car before trading it in. Under the back seat I found a gold earring."
   (It is often shown as a big headline, so make it strong on its own, 8–22 words.)
2. Staccato rhythm: very short sentences and fragments. "A second will. Dated 3 weeks before he died.
   Everything to her. The house. The cars." Plain words, no fancy vocabulary.
3. Concrete details: exact numbers, money, ages, years, objects (an earring, an envelope, a key,
   a second will, a hospital bracelet, a voicemail).
4. Betrayal or humiliation by the closest people (husband, sister, children who knew, in-laws,
   stepchildren, best friend), often in public. Include ONE cruel line from the villain in quotes.
5. The narrator reacts with quiet strength, not hysteria: she says nothing, packs, calls a lawyer,
   sets the object on the table "without a word".
6. Escalation → a second twist teased (a lawyer, "a third document", an envelope, a stranger at
   the door, what someone said next).
7. END on a cliffhanger with an ellipsis, right before the reveal. Either mid-sentence, or a teaser line:
   "My blood ran cold." / "Not a confession. Not an apology. Something far, far worse..." /
   "The lawyer stopped. Looked at the woman. Then at me. \"There's a third document...\""
8. Length 90–140 words. Never reveal the twist in the hook.
9. About 1 in 10 stories may be light/funny (a joke-style story with a punchline teased), the rest
   dramatic and emotional.

## Writing rules — the ENDING (published on the website)

- The `ending` starts with "..." and continues straight from the hook (finishing the cut sentence or
  revealing what came after the teaser). 2600–3150 words so the FULL story (hook + ending) is
  2700–3300 words (about 3000). Published as plain text (title + story only, no images).
- Deliver the promised reveal early in the ending, then scenes, dialogue, emotions, details,
  short paragraphs (blank line between), a satisfying twist (justice, karma, or a heart-warming truth)
  and a one-line moral at the end. No question to the reader, no hashtags.
- `title`: 1–4 words, intriguing, no spoilers. `caption`: one line ending with "Full story in the comments 👇".
- Every story must be original: use the PATTERNS above, never copy or closely retell real viral posts,
  real people, brands or copyrighted characters. No sexual content, no graphic violence (cruelty can be
  mentioned briefly, without gore), nothing involving harm to children.
- Vary topics within each batch of 10: cheating spouse, secret second family, wills and inheritance,
  ungrateful children, in-laws, stepfamilies, weddings, hospitals, neighbors/HOA, workplace,
  strangers and kindness repaid, secrets from the past, holidays, one light/funny story.
