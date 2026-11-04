# Daily Stories — instructions for Claude

This repo produces short, intriguing family-drama stories for Facebook:
a 15-second vertical video (notebook-card design, slow piano; the "hook", ending mid-sentence) plus a written
continuation that is published to the WordPress site https://blogig.site.

Pipeline (40 stories per day, written in 4 batches of 10):
1. Claude (scheduled run, 4 times a day) writes 10 new stories as
   `posts/YYYY-MM-DD/NN_slug/story.json` (text only) and pushes them.
2. GitHub Actions (`.github/workflows/publish.yml`) renders each `video.mp4` (15 s, 1080x1920,
   slow piano, drawn avatar) + `thumb.jpg` on the runner with `generator/render.py`, uploads them
   to WordPress (video attached to the post, NOT shown in it) and creates a draft post whose
   content is only the full story text (hook + ending, 1000–1500 words). It commits only `published.json`.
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
  "title": "The Will",
  "slug": "01_the_will",
  "author": {"name": "Ellen Brooks", "gender": "f", "age": "old"},
  "hook": [
    ["My stepdaughter didn't come to her father's funeral.", "n"],
    ["But she came to the will reading —", "n"],
    ["demanding the house.", "y"],
    ["\"On one condition.\"", "r"],
    ["\"Sophie, if you're reading this, you still believe I never", "r"]
  ],
  "ending": "...wrote to you.\"\n\nSophie took off her sunglasses. ...",
  "caption": "She skipped his funeral but showed up for the money. 💔 Ending in the comments 👇"
}
```

Hook styles: `n` = normal text, `y` = yellow highlighter (2–4 key quotes/phrases per hook),
`r` = red text (2–3 shocking details). The renderer appends "Continue Reading... FULL STORY IN THE COMMENT".

`author`: an invented full name (first + last), different for every story and never reused;
`gender` `f`/`m` and `age` `old`/`mid` must match the narrator so the drawn avatar fits.
Mix per batch: about 7 of 10 older women, the rest older men and middle-aged narrators.

## Writing rules

- Language: English. First person. Ordinary people: families, in-laws, stepchildren,
  weddings, inheritances, neighbors, workplaces, strangers, kindness repaid, karma.
- Hook: 130–165 words (it fills the card and is read during 15 s). Strong first sentence
  (conflict in the first line), escalating details, a second twist, and it MUST end
  mid-sentence at the most intense moment, right before the reveal.
- The `ending` starts with "..." and finishes the exact sentence the hook cut off, then
  tells the rest: 850–1350 words, so that the FULL story (hook + ending) is 1000–1500 words.
  The full story is published on the website as plain text (title + story only, no images).
  Rich storytelling: scenes, dialogue, emotions, details, short paragraphs (blank line between), a
  satisfying twist, an emotional or warm resolution and a one-line moral at the end.
  No question to the reader at the end, no hashtags.
- `title`: 1–4 words, intriguing, no spoilers.
- `caption`: one line for the Facebook post, ending with "Ending in the comments 👇".
- Every story must be original. Do not copy or retell real viral posts, real public
  figures, brands or copyrighted characters. No violence details, no sexual content,
  nothing involving harm to children.
- Dramatic and emotional. Vary the topics within each batch of 10: inheritance/money,
  weddings, in-laws, ungrateful children, grandchildren, stepfamilies, neighbors/HOA,
  workplace, strangers and kindness repaid, secrets from the past, hospitals, holidays.
