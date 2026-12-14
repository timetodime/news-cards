# Dime Plays Games: daily carousel playbook (shared rules)

FORMAT NOTE (from 2026-12-13): ALL six daily runs (4 news + 2 history / fun fact) make a 9:16 reel (at least 62 seconds) with built-in background music instead of a carousel, and reels auto-publish on every channel, YouTube Shorts included: follow playbook/reel.md (it overrides the carousel-specific parts below: job file, cards, Buffer post format, schedulingType). Carousels are only the fallback when a reel fails twice.

Goal: one 4:5 photo-background carousel per run, SCHEDULED IN BUFFER AT A FIXED BATCH TIME (see "Posting time slots" below), the same moment on every channel. Never use shareNow. These go live without human review, so the verification rules below are strict: if a story or fact cannot be verified in 2 sources, pick another or leave the post as a DRAFT (saveToDraft true) and say why in the report.

## Setup in a fresh session
1. Attach the repo with add_repo (timetodime/news-cards, access "push"), clone it, and read state/posted.json.
2. Never repeat a topic already in state/posted.json (check game + angle), and check Buffer list_posts for recent drafts too.
3. Reels (all four daily runs): playbook/reel.md. Plain video clips: playbook/shorts.md. Card carousels (fallback only) keep following this file.

## Job file -> cards
Write jobs/<YYYY-MM-DD>-<kind>-<short-slug>.json, commit and push to main. A GitHub Action downloads the images and renders cards/<same-slug>/card1..N.png (takes ~40s; poll with `git pull` until the folder appears, up to 4 min; check `gh run list -R timetodime/news-cards -L 1`).
Format:
{"story":{"sources":[{"name":"Outlet","url":"short-url-text"}]},
 "script":{"headline":"...","kicker":"BREAKING|NEWS|PATCH NOTES|...","cover_subtext":"...",
   "slides":[{"headline":"short","body":"1-2 sentences, specific details"}]},
 "images":["https://direct-image-url", ...]}
- 4 to 6 content slides. Cover + slides + auto sources card = 6-8 cards total (Instagram/TikTok limit is 10).
- Slide headlines <= 40 chars; bodies <= ~170 chars. Specific beats general: names, numbers, versions, dates, platforms.

## Images (needs 4+ DIFFERENT, as large as possible)
Order of preference: Steam store art/screenshots (WebSearch the Steam page, WebFetch it for image URLs), publisher press pages (gamespress.com, publisher sites, og:image tags), then Gematsu/other outlets' embedded official key art, then web search for official trailer stills/key art. Use only official game art, screenshots and key art. No stock-photo sites, no other outlets' own photography, no photos of real people. The sandbox cannot download images itself; only give the Action direct URLs. Every card MUST have a real image as its background; never ship plain gradient cards. The renderer now exits with an error if no image downloads, so a missing cards/ folder after the Action finishes usually means bad image URLs: check `gh run view --log` for `download ... FAILED` lines, fix the `images` list in the job file and push again. If fewer than 4 usable images remain, still proceed (images repeat) but say so in the final report.

## Facts
- Every claim must be verified in at least two sources (one official/primary if possible). If it cannot be verified, drop the claim or the story.
- Use today's date from the session. Do not reproduce article text: paraphrase, quotes under 15 words, credit outlets on the sources slide.
- Do not include rumors unless clearly labelled as a rumor (prefer to skip).

## Posting time slots (America/Los_Angeles)
Every channel in a batch publishes at the SAME moment. Create all of the batch's posts with mode customScheduled and one identical dueAt (never addToQueue, never shareNow). This overrides any task prompt that says addToQueue or "next slots".
- News early: 8:00 AM
- News batch 1: 10:00 AM
- News batch 2: 1:00 PM
- History / fun fact, afternoon run: 3:00 PM
- History / fun fact, evening run: 6:00 PM
- News evening: 8:30 PM
That is 6 reels a day: 4 news + 2 history / fun fact, each on its own slot.
Build dueAt from get_account (timezone and currentTime): take the UTC offset from currentTime (-08:00 in winter PST, -07:00 in summer PDT), never assume it. Example: 2026-12-08T10:00:00-08:00.
Picking the slot:
- News: use the slot the task prompt names. If it is less than 20 minutes away or already held by another post (check Buffer list_posts for scheduled posts at that dueAt, and state/posted.json), use the next free news slot today (8:00 AM, 10:00 AM, 1:00 PM, 8:30 PM) that is at least 20 minutes away; if none is left today, use 8:00 AM tomorrow.
- Every news story must be clearly different from every other news story posted or scheduled today and yesterday evening (check state/posted.json and Buffer).
- History / fun fact: the afternoon run uses 3:00 PM and the evening run uses 6:00 PM. The task prompt says which run it is (a prompt that only says "the history/fun fact slot is 3:00 PM" is the afternoon run). If the prompt does not say, use 3:00 PM when state/posted.json has no history entry for today and 6:00 PM when it already has one. Use that slot today if it is at least 20 minutes away; otherwise the next quarter hour at least 20 minutes away, identical on every channel, and say so in the report. Never reuse a slot that another batch already holds (check Buffer list_posts and state/posted.json).
- Posts saved as drafts (story could not be verified) get no dueAt.
- Reels (all runs since 2026-12-13) auto-publish on every channel: schedulingType "automatic" for Instagram, Facebook, TikTok and YouTube (channel Dime 6b1f2fcace80d47a49a61777, added 2026-12-13); the background music is built into the video (playbook/reel.md). Only a fallback card carousel still uses schedulingType "notification" for Instagram and TikTok (the owner adds a track by hand, because a carousel only reaches the Reels feed with music).

## Buffer posts (fallback card carousels only; reels use playbook/reel.md)
X/Twitter has been removed as a channel. Do NOT write any X/Twitter copy or create any X post, in any run.
After the cards exist, create 3 posts (Instagram, Facebook, TikTok) with mode customScheduled and the batch dueAt (NOT addToQueue), saveToDraft false, schedulingType automatic for Facebook only (Instagram and TikTok use "notification", see below), image URLs https://raw.githubusercontent.com/timetodime/news-cards/main/cards/<slug>/cardN.png:
- Instagram dimeplaysgames 6b1637285ead0a865d3e7d17: use schedulingType "notification" (NOT automatic) with mode customScheduled and the same batch dueAt, so Buffer sends the owner a reminder and they add a music track in the Instagram app before posting (a carousel only shows in the Reels feed with music). All cards, metadata {"instagram":{"type":"post","shouldShareToFeed":true,"isAiGenerated":false}} (the owner sets the AI label himself after posting); 2-4 sentence caption, a question, 4-6 hashtags.
- Facebook Dime MLB 6b1636495ead0a865d3e769b: all cards, metadata {"facebook":{"type":"post"}}; 2-3 sentences, no hashtags.
- TikTok time_to_dime 67c2d2f73b85969eafd66ccf: use schedulingType "notification" (NOT automatic) with mode customScheduled and the same batch dueAt, so Buffer sends the owner a reminder and they add a trending sound in the TikTok app before posting. All cards, metadata {"tiktok":{"title":"<under 90 chars>"}}; short caption + 2-3 hashtags.
Alt text on every image. Then append {date, kind, slug, game, angle, slot} to state/posted.json (slot = the batch dueAt), commit, push.
Check each returned post has status scheduled and that every channel has the identical dueAt; note it. The Instagram and TikTok posts must come back with schedulingType "notification" (Facebook stays "automatic"); rescheduling a post can reset it to "automatic", so if it does, edit_post it back to "notification" (resend the same mode and dueAt). Final report (keep short): story, what was verified, image count, Buffer post IDs and scheduled times, anything weak.
