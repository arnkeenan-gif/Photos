---
name: tiktok-slideshows
description: Writes, renders and schedules TikTok photo-mode slideshows that market the user's app, using their own photos and screenshots, and posts them through a posting-service API with no manual step. Use when the user asks to make, write, render, post or schedule a TikTok slideshow or carousel, to plan or fill the week's slideshow posts, to run the slideshow autopilot, to check what's scheduled or how posts went, or to tag new photos added to the slideshow library.
---

# TikTok slideshows

This skill is a home-built equivalent of a slideshow-marketing app. Claude writes each slideshow, matches it to the user's own photos, and renders it to 1080x1920 JPEG slides with TikTok-native text. The posting service publishes it to TikTok at a scheduled time, so no phone or computer has to be on. The autopilot is a weekly scheduled run of Workflow B.

## Files

| Path | What it is |
|---|---|
| `slideshows/config.json` | App facts, voice, banned words, accounts, posting times, style defaults. **Source of truth for every claim about the app.** |
| `slideshows/library/` | The user's photos and screenshots. |
| `slideshows/library.json` | Description, tags and usage for each library image (maintained by `library.py`). |
| `slideshows/posts/<YYYY-MM-DD>-<slug>/spec.json` | One slideshow: slides, caption, title, account, scheduled time. |
| `slideshows/posts/<…>/post.json` | Posting record written by `post.py` (service id, status, TikTok URL). |
| `references/formats.md` | Formats, hook rules, caption rules, visual rules. **Read it before writing any slideshow.** |
| `scripts/render.py` | spec.json → `slide-NN.jpg` + `preview.jpg` (contact sheet with safe-zone lines). |
| `scripts/library.py` | `scan` / `set` / `list` the image library. |
| `scripts/post.py` | `check` / `submit` / `status` / `upcoming` / `cancel` against the posting service. |

Scripts live in `.claude/skills/tiktok-slideshows/scripts/`. Run everything from the repo root. Below, `$S` stands for that scripts folder.

## Before anything: setup check

1. Read `slideshows/config.json`. If `app.name`, `app.what_it_does` or `app.audience` still say `TODO`, stop and ask the user for them. Don't make up facts about the app.
2. Run `python3 $S/library.py scan`. If `untagged` is not empty, do Workflow C first. If the library has fewer than about 15 tagged images, tell the user that posts will repeat images and ask for more.
3. Before the first post, run `python3 $S/post.py check`. It confirms the API key works and lists the connected TikTok accounts.

## Workflow A: one slideshow

1. **Choose a format.** Read `references/formats.md`. List `slideshows/posts/` and read the specs from the last 14 days so you don't repeat a format back-to-back or reuse a hook angle. If the user gave a topic or brief, follow it.
2. **Write.** Draft 3 hooks, pick the strongest, then write every slide, the title and the caption. Check them against the rules in `formats.md` and the `banned_words` list. Every statement about the app must come from `config.json`.
3. **Pick images.** Run `python3 $S/library.py list --unused-days 7` and match each slide to an image by description and mood. Use screenshots only with layout `device`.
4. **Write the spec** to `slideshows/posts/<date>-<slug>/spec.json` (format below). `<date>` is the planned posting date.
5. **Render.** Run `python3 $S/render.py slideshows/posts/<…>/spec.json`, then **Read `preview.jpg` and look at it.** Fix every warning, plus anything that looks wrong: text over a face, unreadable text on a busy area, a mismatched image. Re-render until it is clean.
6. **Post.** Run `python3 $S/post.py submit slideshows/posts/<…>`. It uses `scheduled_at` from the spec. Add `--now` to post immediately. If the user asked to see it first, show the preview and wait for approval instead of submitting.

## Workflow B: autopilot week (the scheduled run)

The weekly scheduled task runs this unattended. Nobody is there to answer questions, so never block on one.

1. Run `git fetch origin` and check out the branch named in the task prompt, so you work from the latest state.
2. Do the setup check. If config still has TODOs, the API check fails, or there are fewer than 8 tagged images, do not post anything. Write the reason to `slideshows/AUTOPILOT_BLOCKED.md`, commit, push and stop.
3. Run `python3 $S/post.py upcoming` to see what is already scheduled. Before writing anything new, handle every entry in `planned` with status `draft` (rendered but never submitted) or `failed`. Fix and submit it if its slot is still ahead; otherwise give it a new slot. Then fill every slot in `free_slots`. Slots come from `posting.times` × `posting.days` in config, per account, and are capped by `posting.max_per_day`.
4. For each empty slot, run Workflow A steps 1-6 with `scheduled_at` set to the slot. Use a different format for each post in the week.
5. Run `python3 $S/library.py scan` to refresh usage counts.
6. Commit `slideshows/` (specs, post.json files, library.json) with a message like `slideshows: schedule week of 2026-12-07 (7 posts)`, then push.
7. End with a short summary: each post's slot, format, hook and service status, plus any problems.

## Workflow C: tag new photos

1. Run `python3 $S/library.py scan`. It writes contact sheets of untagged images to `slideshows/.contact/`.
2. Read each contact sheet. For anything you can't make out, Read the image itself.
3. For each image, run `python3 $S/library.py set <path> --desc "<what's in it, mood, colours, where text can go>" --tags <3-6 tags> [--kind screenshot]`. Note in `desc` where there is calm space for text, e.g. "sky in top third is empty". It decides text position later.
4. Commit and push.

## Spec format

```json
{
  "account": "main",
  "scheduled_at": "2026-12-03T18:30:00+01:00",
  "format": "value-listicle",
  "title": "5 hooks that stopped my scroll",
  "caption": "number 4 works on literally any niche 👀 #contentcreator #tiktoktips #hooks",
  "disclose_brand": true,
  "style": { "text_style": "outline", "size": 62, "position": 0.30 },
  "slides": [
    { "image": "library/cafe.jpg", "text": "5 hooks that stopped my scroll this week", "size": 72, "position": 0.28 },
    { "image": "library/desk.jpg", "text": "1. \"nobody talks about this but...\"", "dim": 0.2 },
    { "image": "library/app/editor.png", "layout": "device", "crop": [0, 0.05, 0, 0], "background": "#101418", "text": "I keep all of mine in YourApp", "position": 0.15, "text_style": "label" }
  ]
}
```

`style` sets defaults for the post. Any slide can override any key.

| Key | Values | Default |
|---|---|---|
| `layout` | `cover` (fill + crop), `contain` (whole image on its own blurred copy), `device` (screenshot in a rounded frame on `background`); slides without `image` are plain colour | `cover` |
| `text_style` | `outline` (white text, black outline: the classic slideshow look), `shadow`, `plain`, `label` (text on rounded boxes) | `outline` |
| `font` | `medium`, `bold`, `extrabold`, `black` (TikTok Sans) | `bold` |
| `size` | font px at 1080 wide; auto-shrinks to fit (`min_size` 38) | 64 |
| `position` | vertical centre of the text block, 0 = top, 1 = bottom | 0.30 |
| `width` | max text width as a fraction of the slide | 0.82 |
| `color`, `stroke_color`, `label_color`, `label_text_color`, `background` | hex colours | white / black / white / black / `#111111` |
| `dim` | 0-1 black overlay on the image | 0 |
| `crop` | `[left, top, right, bottom]` fractions trimmed off the source | `[0,0,0,0]` |
| `focus` | `[x, y]` 0-1 crop focus for `cover` | `[0.5, 0.5]` |
| `align` | `center`, `left` | `center` |
| `device_height`, `device_y` | screenshot height and vertical centre (fractions) for `device` | 0.66, 0.62 |

Image paths resolve relative to the spec folder, then the repo root, then `slideshows/`, then each library dir.

## Posting service: Upload-Post

`post.py` talks to Upload-Post (`api.upload-post.com`). Upload-Post states that it runs an approved TikTok Content Posting API integration, so posts can be public. The account setup lives in `slideshows/SETUP.md`.

- **Auth.** The `Authorization: Apikey …` header is a network secret on the cloud environment, and the proxy injects it, so the script sends a placeholder. Outside the cloud, set `UPLOAD_POST_API_KEY`. If `check` returns 401, the key is missing or wrong. Tell the user; don't hunt for a key.
- **Accounts.** One Upload-Post *profile* holds one TikTok account. `config.posting.accounts` maps a short name (`main`) to the profile username. A spec picks one with `"account"`.
- **What `submit` sends:**
  - photos as a multipart upload
  - `tiktok_title` (the spec's `title`) and `tiktok_description` (the spec's `caption`)
  - `privacy_level`, plus `post_mode=DIRECT_POST` (or `MEDIA_UPLOAD` with `--draft`)
  - `auto_add_music`, `disable_comment`, `photo_cover_index` and `tiktok_is_ai_generated`
  - `disable_inbox_fallback=true`, so hitting the daily cap fails loudly instead of silently landing in the TikTok inbox
  - the "your brand" disclosure (`disclose_commercial` + `brand_organic_toggle`) when `disclose_brand` is set
  - `scheduled_date` in UTC
  - an `Idempotency-Key`, so a retried request can't double-post
- **First post on a new account.** Send it with `--private` (SELF_ONLY), check it in the TikTok app, then delete it and schedule public posts.
- **Status.** `submit` stores `job_id` (scheduled) or `request_id` (immediate) in `post.json`. `status` fills in `tiktok_url` once the post is live. To change a scheduled post: `cancel`, edit, re-render, `submit`.
- **Limits.** Upload-Post allows 6 posts per minute and 15 per day per TikTok account. Keep well under that.

## Posting rules

- TikTok photo posts take 1-35 JPEG images, at most 1080x1920 each. The renderer always produces exactly that.
- Keep to `posting.max_per_day` per account (default 2). Accounts that post in bursts get throttled.
- Set `disclose_brand: true` on every slideshow that mentions the user's own app. It maps to TikTok's "your brand" commercial-content disclosure.
- Never post another person's or company's images, logos or screenshots. Never fabricate reviews, stats, comments or personal stories.
- If a submit fails, don't loop retries. Run `post.py status` once, record the error in `post.json` (the script does this) and report it.
