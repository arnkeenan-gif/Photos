# Slideshow autopilot: setup

Four things only you can do. Each takes a few minutes.

## 1. Posting service (Upload-Post)

1. Sign up at upload-post.com and choose the **Basic** plan. It is the cheapest plan with TikTok, about $16-24/month, and includes 5 profiles and unlimited uploads. The free plan has no TikTok.
2. In **Manage Users**, create a profile, e.g. `myapp`. That name goes in `config.json` → `posting.accounts.main`.
3. Connect your TikTok account to that profile. If it was connected before, reconnect it so it uses the newer connection, which has no shared daily cap.
4. Under **API Keys**, create a key. Give it to Claude only through the secure credential form. Never paste it into chat or into a file.

## 2. Tell Claude about the app

Fill in the `TODO`s in `config.json`, or just tell Claude in chat:

- the app's name, what it does, and who it's for
- `true_facts`: everything a slideshow may claim (price, platforms, features). Nothing else gets claimed.
- `topics`: what your audience wants to learn about
- posting days and times (`posting.times`, in `posting.timezone`)

## 3. Photos

Put at least 15-30 of your own photos and app screenshots in `library/`, commit and push. Then ask Claude to "tag my slideshow photos". Varied, moody, real photos work best: desks, hands, phones, cafés, outdoors, your app in use.

## 4. Test, then switch on autopilot

1. Ask Claude: "make one slideshow and post it privately as a test". It runs `post.py check`, renders a slideshow and sends it as SELF_ONLY.
2. Check it on TikTok: the text, the music, the caption.
3. Ask Claude to "turn on the weekly slideshow autopilot". That creates a scheduled task. Every week it writes, renders and schedules the next 7 days of posts, then commits the plan to this repo so you can see what's coming.

To pause: ask Claude to disable the scheduled task, or cancel individual posts with `post.py cancel`.
