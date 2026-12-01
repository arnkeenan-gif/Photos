# Slideshow formats and writing rules

Photo-mode slideshows win on two numbers: how many people stop on slide 1, and how many swipe to the end. Each swipe is an engagement signal, so every slide has one job: make the next swipe feel necessary. Promotion rides on value. The viewer should feel they got something even if they never download the app.

## Formats

Rotate formats. Never post the same format twice in a row, and check `posts/` for what ran in the last 14 days before choosing. Slide counts include the hook and the closing slide.

| # | Format | Hook pattern (slide 1) | Body | Where the app goes | Slides |
|---|---|---|---|---|---|
| 1 | Hidden-gem list | "apps that feel illegal to know about" / "N apps I'd pay for but they're free" | One real, genuinely useful app or tool per slide | One item, usually #3 or last ("saved the best for last") | 5-7 |
| 2 | Value listicle | "N [specific things] that [specific outcome]" | One tip per slide, concrete and usable on its own | Last slide: "I keep all of these in {app}" | 6-8 |
| 3 | Relatable POV | "POV: you [painfully specific moment]" | 3-4 escalating relatable beats | Last beat: the fix is the app | 4-6 |
| 4 | Mistakes | "stop doing this if you want [outcome]" / "N mistakes killing your [x]" | Mistake → what to do instead, one per slide | Last slide, or as the "instead" on one slide | 5-7 |
| 5 | Wish I knew | "things I wish I knew before [starting x]" | Lessons, each with a concrete detail | Last lesson or closing slide | 5-7 |
| 6 | How-to with screenshots | "how to [result] in [short time]" | Steps shown on app screenshots (layout `device`) | The whole post is the app; keep the hook about the result, not the app | 4-7 |
| 7 | Before / after | "my [x] before vs after [change]" | Before slides, turn, after slides | The change is using the app | 4-6 |
| 8 | Ranking | "ranking [category] from worst to best" | One item per slide with a one-line verdict | The app ranks honestly, near the top only if it earns it | 6-8 |
| 9 | Hot take | "unpopular opinion: [claim people will argue with]" | Argument in 3-4 short beats | Closing slide, lightly | 4-6 |
| 10 | Experiment | "I [did x] every day for N days, here's what happened" | Day-by-day or week-by-week beats | The tool used | 5-8 |

Use format 10 and any "I"/"my" story only when it is true for the account owner. If the config has no true story to tell, pick another format.

## Slide 1: the hook

- One idea, 4-12 words. Specific numbers and concrete nouns beat adjectives ("5 hooks" beats "great hooks").
- Open a loop the later slides close. The payoff must exist in the slideshow.
- Talk to one person in their own words. Lowercase is fine and often reads more native.
- No clickbait the slides don't pay off. TikTok's swipe-through data punishes it anyway.
- Write 3 candidate hooks, then pick the one that is most specific and most surprising.

## Body slides

- One idea per slide, 6-20 words. Slides that need more are two slides.
- Number list items ("1.", "2.") so the viewer knows how far they've got and keeps swiping.
- Give the payoff now, not "more on the next slide". Each slide should be screenshot-worthy on its own.
- The second-last slide is the strongest item. People who reach it are the ones who save and share.

## The closing slide and the app mention

- One call to action per slideshow, soft and specific: "the app is called {name}, free on the app store", "{name} does this for you, link in bio", or "save this for later". Never "download now!!".
- Never invent results, user counts, reviews, testimonials, press mentions or comments. Only claim what `config.json` states as true.
- A slideshow that promotes your own app is branded content. Post it with the "your brand" disclosure on (`disclose_brand: true` in the config). TikTok requires this.

## Caption and title

- **Title** (bold line above the caption, at most 90 characters): restate the hook, or add a twist to it.
- **Caption**: one or two sentences that add to the slides, not repeat them, then 3-5 hashtags. Mix one or two broad tags (#studytok, #productivity) with two or three niche ones. No #fyp/#viral spam.
- Emoji belong in the caption, not on slides (the renderer strips them from slide text).

## Voice and banned words

Write like a person texting a friend who asked for advice. Cut any word in `config.json` → `app.banned_words`. The default list covers words that make copy sound AI-written: game-changer, unlock, elevate, seamless, revolutionize, delve, journey, embark, supercharge, unleash, effortlessly, "in today's fast-paced world", "let's dive in".

## Visual rules

- **Hook slide**: full-bleed photo (`cover`), `outline` text, size 66-76, position 0.26-0.34.
- **Body slides**: keep one text style and size across the post so it reads as one piece. Size 56-66.
- **Screenshots**: layout `device`, text above at position 0.12-0.18 in `label` or `outline` style. Crop the iPhone status bar with `"crop": [0, 0.05, 0, 0]`.
- **Busy or bright photos**: add `"dim": 0.15`-`0.3`, or switch to the `shadow` style with dim.
- **Safe zone**: keep text between 9% and 78% of the height. Below that, TikTok's caption covers it. The renderer warns when text strays out of it. Fix every warning before posting.
- **Image choice**: pick photos whose mood matches the slide text. Don't reuse an image used in the last 7 days (`library.py list --unused-days 7`). Never use another company's screenshots, logos or brand imagery in a post.
