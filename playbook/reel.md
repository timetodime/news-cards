# Reels (short-form video): used by ALL four daily runs

From 2026-12-13 every run makes one 9:16 reel instead of a card carousel: news batch 1 (10:00 AM), news batch 2 (1:00 PM), history / fun fact afternoon (3:00 PM) and evening (6:00 PM).
Read playbook/common.md first: story/fact verification, the 2-source rule, time slots, channel IDs and state/posted.json all still apply. Then news.md or history.md for how to pick the topic.

## What it looks like (matches the owner's reference, GAMES.GG style)
- Top (0-820 px): one official photo. On it, a BIG condensed all-caps headline (Anton font) and a yellow tag box under it (usually the game's name).
- A rounded white card sits on the seam between photo and video: yellow header bar "DIME PLAYS GAMES", then the story in bold dark text (2-3 sentences). Footage credit in small grey text at the bottom of the card.
- Bottom (820-1920 px): official trailer footage of the game with its own sound (fades in/out). If no footage can be had, a slow pan/zoom over 2-4 official screenshots instead.

## On-screen copy
- headline: the hook in 2-4 words, 22 characters max, shown in caps: a number, deadline, stake or bold claim. Examples: "570,000 PLAYERS", "FREE THIS WEEK", "DELAYED TO 2027", "22 YEARS AGO TODAY", "IT WAS A BUG". Follow anthropic-skills:gaming-news-carousel-hooks (slide 1 rules) for what makes a strong hook.
- tag: the game's name (or console/franchise), 26 characters max.
- body: the card. 2-3 sentences, 140-240 characters, written like you are telling a friend: what happened, the key number, and one detail people act on (platforms, date, price) or, for history, the year and why it matters. Wrap at most ONE key number or phrase in *asterisks* for a yellow marker highlight. No opinion here; the take and the question go in the caption.
- The renderer shrinks text to fit. If the manifest warns "text still too long", shorten and push again.

## Footage (the bottom video): official trailers only
Allowed: the publisher's or platform holder's OFFICIAL trailer / gameplay video for the game (rights "official-trailer"), plus own, licensed, press-kit, creative-commons or public-domain footage. Never other creators' videos: no reviews, streams, let's plays, compilations, fan edits or re-uploads, even of an official trailer.
Order of preference:
1. Steam store trailer (works every time from GitHub): find the game's Steam app id (WebSearch "<game> steam", the id is the number in store.steampowered.com/app/<id>/) and set "video":{"steam_appid": <id>}. For a DLC/expansion/update with its own Steam page, use that page's id first; you can also pick a trailer by part of its name with "trailer":"Sea of Sorrow" (or by index, 0 = first). The credit "Footage: <publisher>" is filled in automatically.
2. Not on Steam (Nintendo or PlayStation exclusives, console hardware, mobile): the official trailer on the publisher's or platform's own YouTube channel (Nintendo, PlayStation, Xbox, Capcom, ...): "video":{"url":"https://www.youtube.com/watch?v=...","rights":"official-trailer","credit":"Footage: <channel name>"}. YouTube often blocks GitHub's servers unless the repo has a YT_COOKIES secret; if the manifest says the download failed, try a Steam trailer of the same game (or a re-release/collection) before giving up.
3. History / old games: use the official trailer of a re-release, remaster or collection of that game on Steam (e.g. a 30th Anniversary Collection), or the official channel's trailer. If nothing official exists, leave "video" out and the screenshots are used.
- Leave out "start" and the renderer picks the liveliest stretch of the trailer (skips logos and end cards). Set "start" ("1:05") only if you know a better moment from the trailer's description or chapters. "duration" defaults to "seconds" (15).
- If the footage fails, the reel still renders with screenshots (manifest video_source "stills", clip_error says why). That is fine; say so in the report.

## Job file -> reel
Write reels/<YYYY-MM-DD>-<kind>-<short-slug>.json (kind = news or history), commit and push to main. The "Render news reels" Action (about 1-4 min) renders the MP4, attaches it to the `reels` GitHub release and commits reels-out/<slug>.json (manifest) plus reels-out/<slug>.jpg (preview frame). Poll with `git pull` until the manifest appears (up to 8 min; `gh run list -R timetodime/news-cards -L 3`).
{"story":{"sources":[{"name":"Outlet","url":"short-url-text"}]},
 "script":{"headline":"570,000 players","tag":"Path of Exile 2","body":"2-3 sentences with *one* highlight."},
 "photo":"https://direct-url-of-the-best-official-key-art",
 "images":["https://official-screenshot-1","https://official-screenshot-2","https://official-screenshot-3"],
 "video":{"steam_appid":2694490},
 "seconds":15}
- photo: landscape official key art or screenshot, as large as possible (sourcing rules in common.md "Images"). It is cropped to 1080x820 and the headline sits on its upper half, so pick art with the subject in the middle and not too busy at the top.
- images: 2-4 DIFFERENT official screenshots (not the photo again). Only used if the footage fails, but always include them.
- seconds: 12-18 (default 15).

## Check the render
Read the manifest: status must be "ok". Open reels-out/<slug>.jpg with the Read tool and check: the headline and tag are readable and correct, the card text is complete, the photo shows the game, the bottom shows the right game (video_source "footage" means real trailer footage). If something is off, fix the job and push again; the Action re-renders on every change.
If the reel fails twice, fall back to a normal card carousel for this slot (jobs/, playbook/common.md) so the slot is not left empty, and say so in the report.

## Buffer posts for a reel
1. upload_asset with url = the manifest "url" (name "<slug>.mp4"). If status is "processing", poll list_assets every ~20 s until "ready" (up to 5 min). If it fails, retry once, then fall back to the carousel.
2. Create 3 posts (Instagram, Facebook, TikTok), mode customScheduled, the run's identical dueAt from common.md "Posting time slots", saveToDraft false, assets [{"video":{"id":"<asset id>"}}]:
   - Instagram dimeplaysgames 6b1637285ead0a865d3e7d17: schedulingType "notification" (the owner can swap in a trending sound in the app before posting), metadata {"instagram":{"type":"reel","shouldShareToFeed":true,"isAiGenerated":true}}. Caption: hook restated, 2 short lines of detail, the take, a question, 4-6 hashtags.
   - Facebook Dime MLB 6b1636495ead0a865d3e769b: schedulingType "automatic", metadata {"facebook":{"type":"reel"}}. 2-3 conversational sentences ending with a question, no hashtags.
   - TikTok time_to_dime 67c2d2f73b85969eafd66ccf: schedulingType "notification", metadata {"tiktok":{"title":"<under 90 chars>"}}. Short caption + question + 2-3 hashtags.
   Never write identical captions across platforms. When video_source is "footage", end every caption with the credit line (e.g. "Footage: Team Cherry"). Credit the outlets in the caption ("via PC Gamer, Gematsu").
3. Check each returned post: status scheduled, identical dueAt, Instagram and TikTok schedulingType "notification", Facebook "automatic" (edit_post back if a reschedule reset it).
4. Append {date, kind, format:"reel", slug, game, angle, slot, video_source, buffer:{instagram, facebook, tiktok}} to state/posted.json, commit, push.
Final report (short): topic, what was verified, video_source (and trailer name), Buffer post IDs and scheduled times, anything weak.
