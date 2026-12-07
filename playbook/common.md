# Dime Plays Games: daily carousel playbook (shared rules)

Goal: one 4:5 photo-background carousel per run, ADDED TO THE BUFFER QUEUE (scheduled automatically in each channel's next posting slot). Never use shareNow. These go live without human review, so the verification rules below are strict: if a story or fact cannot be verified in 2 sources, pick another or leave the post as a DRAFT (saveToDraft true) and say why in the report.

## Setup in a fresh session
1. Attach the repo with add_repo (timetodime/news-cards, access "push"), clone it, and read state/posted.json.
2. Never repeat a topic already in state/posted.json (check game + angle), and check Buffer list_posts for recent drafts too.

## Job file -> cards
Write jobs/<YYYY-MM-DD>-<kind>-<short-slug>.json, commit and push to main. A GitHub Action downloads the images and renders cards/<same-slug>/card1..N.png (takes ~40s; poll with `git pull` until the folder appears, up to 4 min; check `gh run list -R timetodime/news-cards -L 1`).
Format:
{"story":{"sources":[{"name":"Outlet","url":"short-url-text"}]},
 "script":{"headline":"...","kicker":"BREAKING|NEWS|PATCH NOTES|...","cover_subtext":"...",
   "slides":[{"headline":"short","body":"1-2 sentences, specific details"}]},
 "images":["https://direct-image-url", ...]}
- 4 to 6 content slides. Cover + slides + auto sources card = 6-8 cards total (Instagram/TikTok limit is 10, X shows 4).
- Slide headlines <= 40 chars; bodies <= ~170 chars. Specific beats general: names, numbers, versions, dates, platforms.

## Images (needs 4+ DIFFERENT, as large as possible)
Order of preference: Steam store art/screenshots (WebSearch the Steam page, WebFetch it for image URLs), publisher press pages (gamespress.com, publisher sites, og:image tags), then Gematsu/other outlets' embedded official key art, then web search for official trailer stills/key art. Use only official game art, screenshots and key art. No stock-photo sites, no other outlets' own photography, no photos of real people. The sandbox cannot download images itself; only give the Action direct URLs. If fewer than 3 usable images, still proceed (images repeat) but say so in the final report.

## Facts
- Every claim must be verified in at least two sources (one official/primary if possible). If it cannot be verified, drop the claim or the story.
- Use today's date from the session. Do not reproduce article text: paraphrase, quotes under 15 words, credit outlets on the sources slide.
- Do not include rumors unless clearly labelled as a rumor (prefer to skip).

## Buffer posts
After the cards exist, create 4 posts with mode addToQueue, saveToDraft false, schedulingType automatic (except TikTok, see below), image URLs https://raw.githubusercontent.com/timetodime/news-cards/main/cards/<slug>/cardN.png:
- Instagram dimeplaysgames 6b1637285ead0a865d3e7d17: all cards, metadata {"instagram":{"type":"post","shouldShareToFeed":true,"isAiGenerated":true}}; 2-4 sentence caption, a question, 4-6 hashtags.
- Facebook Dime MLB 6b1636495ead0a865d3e769b: all cards, metadata {"facebook":{"type":"post"}}; 2-3 sentences, no hashtags.
- X Time_To_Dime 67c2d32f3b85969eafd939e8: first 4 cards, metadata {"twitter":{"isAiGenerated":true}}; under 250 chars, 1-2 hashtags.
- TikTok time_to_dime 67c2d2f73b85969eafd66ccf: use schedulingType "notification" (NOT automatic) with mode addToQueue, so Buffer sends the owner a reminder and they add a trending sound in the TikTok app before posting. All cards, metadata {"tiktok":{"title":"<under 90 chars>"}}; short caption + 2-3 hashtags.
Alt text on every image. Then append {date, kind, slug, game, angle} to state/posted.json, commit, push.
Check each returned post has status scheduled and note its dueAt. Final report (keep short): story, what was verified, image count, Buffer post IDs and scheduled times, anything weak.
