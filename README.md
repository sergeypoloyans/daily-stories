# Daily Stories

Every day 40 new short stories → 15-second Facebook videos with music → posts on https://blogig.site.

- `posts/YYYY-MM-DD/NN_slug/` — story.json, video.mp4, thumb.jpg, published.json (after posting)
- `generator/render.py` — renders videos
- `publisher/publish.py` — uploads to WordPress (runs in GitHub Actions)

Settings → Secrets and variables → Actions:
- Secrets: `WP_URL` (https://blogig.site), `WP_USER`, `WP_APP_PASSWORD`
- Variables (optional): `WP_STATUS` = `draft` or `publish`, `WP_CATEGORY` = category ID
