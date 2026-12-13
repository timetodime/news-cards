# News reel (short-form video): photo on top, one block of info, video at the bottom

Used by BOTH news runs (batch 1 at 10:00 AM, batch 2 at 1:00 PM). History / fun fact runs still make card carousels.
Read playbook/common.md first: story verification, the 2-source rule, time slots, channel IDs and state/posted.json all still apply.
Only the format changes: one 1080x1920 MP4 instead of a 4:5 carousel.

## What it looks like
- Top (0-660 px): one official photo (key art or the best screenshot), full width.
- Middle (660-1112 px): ONE block of info: yellow kicker tag, a bold headline, then 2-3 short sentences.
- Bottom (1112-1720 px): 16:9 video. Real footage when it passes the rights gate below, otherwise a slow pan/zoom over 2-4 official screenshots. A yellow progress bar runs under it.
- Footer: @dimeplaysgames and the source names (sits under the platforms' caption overlay, so nothing important goes there).

## On-screen copy (the info block)
- headline: the hook, 9 words or fewer. Needs a number, deadline, stake or bold claim (anthropic-skills:gaming-news-carousel-hooks, slide 1 rules). Wrap the key number or phrase in *asterisks* to make it yellow, at most once.
- body: 2-3 sentences, 260 characters max. Say the payoff first (the single most important fact), then the details people act on: platforms, date, price, version number. No opinion here; the take and the question go in the caption.
- kicker: NEWS, PATCH NOTES, DEMO, PRICE CHANGE, ESPORTS, FREE DLC, TRAILER, DELAY, etc.
- The renderer shrinks text to fit, but if the manifest warns "info text still too long", shorten `body` and push again.

## Job file -> reel
Write reels/<YYYY-MM-DD>-news-<short-slug>.json, commit and push to main. The "Render news reels" Action (about 1-3 min) renders the MP4, attaches it to the `reels` GitHub release and commits reels-out/<slug>.json (manifest) plus reels-out/<slug>.jpg (preview frame). Poll with `git pull` until the manifest appears (up to 8 min; `gh run list -R timetodime/news-cards -L 3`).
Format:
{"story":{"sources":[{"name":"Outlet","url":"short-url-text"}]},
 "script":{"kicker":"PATCH NOTES","headline":"Hook with *one* highlight","body":"2-3 sentences, 260 chars max."},
 "photo":"https://direct-url-of-the-best-official-key-art",
 "images":["https://official-screenshot-1","https://official-screenshot-2","https://official-screenshot-3"],
 "seconds":15}
- photo: landscape official key art or screenshot, as large as possible (same sourcing rules as common.md "Images"). It is cropped to 1080x660, so pick art whose subject sits in the middle.
- images: 2-4 DIFFERENT official screenshots, not the photo again. They make the bottom video when there is no clip.
- seconds: 12-18 (default 15). Long enough to read the block twice.
- Optional real footage: add "video":{"url":"...","start":"0:12","duration":14,"rights":"press-kit","credit":"Footage: <Publisher>"}. The rights gate in playbook/shorts.md applies word for word: only own, licensed, press-kit (the publisher's press page offers the footage for media use), creative-commons or public-domain. A trailer merely being public on YouTube or Steam is NOT enough. If the clip fails or is refused, the reel still renders with screenshots (manifest: video_source "stills", clip_error says why).

## Check the render
Read the manifest. status must be "ok". Open reels-out/<slug>.jpg with the Read tool and check: the photo shows the game (not a logo cut in half), the headline and body are readable and complete, the bottom video shows the game. If something is off, fix the job (different photo, shorter body, other screenshots) and push again; the Action re-renders on every change.
If the reel fails twice, fall back to a normal card carousel for this slot (jobs/, playbook/common.md) so the slot is not left empty, and say so in the report.

## Buffer posts for a reel
1. upload_asset with url = the manifest "url" (name "<slug>.mp4"). If status is "processing", poll list_assets every ~20 s until "ready" (up to 5 min). If it fails, retry the upload once, then fall back to the carousel.
2. Create 3 posts (Instagram, Facebook, TikTok), mode customScheduled, the batch's identical dueAt from common.md (10:00 AM batch 1, 1:00 PM batch 2), saveToDraft false, assets [{"video":{"id":"<asset id>"}}]:
   - Instagram dimeplaysgames 6b1637285ead0a865d3e7d17: schedulingType "notification" (the owner adds a trending sound in the app before posting), metadata {"instagram":{"type":"reel","shouldShareToFeed":true,"isAiGenerated":true}}. Caption: hook restated, 2 short lines of detail, the take, a question, 4-6 hashtags.
   - Facebook Dime MLB 6b1636495ead0a865d3e769b: schedulingType "automatic", metadata {"facebook":{"type":"reel"}}. 2-3 conversational sentences ending with a question, no hashtags.
   - TikTok time_to_dime 67c2d2f73b85969eafd66ccf: schedulingType "notification" (owner adds a trending sound), metadata {"tiktok":{"title":"<under 90 chars>"}}. Short caption + question + 2-3 hashtags.
   Never write identical captions across platforms. Put the footage credit in every caption when video_source is "clip". Credit the outlets in the caption ("via PC Gamer, Gematsu").
3. Check each returned post: status scheduled, identical dueAt, Instagram and TikTok schedulingType "notification", Facebook "automatic" (edit_post back if a reschedule reset it).
4. Append {date, kind:"news", format:"reel", slug, game, angle, slot, video_source, buffer:{instagram, facebook, tiktok}} to state/posted.json, commit, push.
Final report (short): story, what was verified, video_source, Buffer post IDs and scheduled times, anything weak.
