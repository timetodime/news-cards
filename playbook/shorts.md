# Short-form video clips (yt-dlp -> 9:16 MP4 -> Buffer)

Read playbook/common.md first (verification rules, Buffer channel IDs, time zone and slot handling all still apply).
This module turns a source video URL plus a time window into a ready-to-post 1080x1920 MP4. It runs in GitHub Actions
(the sandbox cannot reach YouTube/TikTok etc.; the Action can). The sandbox never downloads video itself.

## Rights gate (do this before anything else)
Only render footage the account can legitimately reuse. Every clip in a job MUST carry a `rights` value, and the renderer
refuses a clip without one:
- `own`: footage the owner shot or uploaded.
- `licensed`: the owner has a licence or written permission.
- `press-kit`: the publisher's own press page or press kit offers that footage for media use (check the terms; a trailer merely being public on YouTube is NOT enough).
- `creative-commons`: CC-licensed (credit is added to the manifest automatically; keep the credit line in the caption).
- `public-domain`.
Never rip other creators' gameplay videos, reviews, streams, clips or music-bearing videos to repost. If rights cannot be established, do not make a video; make a card carousel instead (playbook/common.md) and say so in the report.

## Job file -> clips
Write videos/<YYYY-MM-DD>-<kind>-<short-slug>.json, commit and push to main. The "Render clips" Action (about 1-5 min) downloads each clip with the latest yt-dlp, trims it, renders 9:16, attaches the MP4s to the `clips` GitHub release, and commits clips/<same-slug>.json (the manifest). Poll with `git pull` until the manifest appears (up to 8 min; check `gh api repos/timetodime/news-cards/actions/runs?per_page=3`). The manifest is written even when every clip fails, so a missing manifest means the workflow itself broke.
Format:
{"mode":"fit","max_seconds":59,
 "clips":[{"url":"https://...","start":"0:42","end":"0:58","rights":"press-kit","credit":"optional","mode":"crop","focus":0.5}]}
- `url`: anything yt-dlp supports (YouTube, direct .mp4, ...). `start`/`end` take seconds, mm:ss or hh:mm:ss; use `duration` instead of `end` if easier; default length 30s, default cap 59s.
- `mode`: `fit` (default) keeps the whole frame over a blurred backdrop; `crop` fills the vertical frame (set `focus` 0..1 to slide the crop left to right). Portrait sources are passed through automatically.
- 1 to 3 clips per job. Prefer one tight clip of 15-45 seconds with sound.

## Reading the manifest (clips/<slug>.json)
Each clip has status `ok` or `failed`. For `ok`: `url` (public MP4), `duration`, `credit`, `rights`, `title`, `uploader`, `warnings` (low resolution, no audio, source ended early). For `failed`: `error`.
- YouTube often blocks GitHub's servers ("Sign in to confirm you're not a bot"). If so, try another official source for the same footage (publisher press page, direct .mp4 link). The repo owner can also add a `YT_COOKIES` secret (Netscape cookie file text) to make YouTube work; mention this in the report instead of retrying the same URL.
- If every clip failed, fall back to a normal card carousel or save nothing, and say why.

## Buffer posts for a video
Upload the manifest `url` with upload_asset (url parameter; wait with list_assets until status is "ready"), then create the posts with `assets: [{"video":{"id":"<id>"}}]`. Same three channels and IDs as common.md (no X/Twitter):
- Instagram: metadata {"instagram":{"type":"reel","shouldShareToFeed":true,"isAiGenerated":false}}, schedulingType "notification" (owner adds music), 1-3 sentence caption + question + 4-6 hashtags.
- Facebook: metadata {"facebook":{"type":"reel"}}, schedulingType "automatic", 1-3 sentences, no hashtags.
- TikTok: metadata {"tiktok":{"title":"<under 90 chars>"}}, schedulingType "notification", short caption + 2-3 hashtags.
Put the clip's `credit` line in every caption when `rights` is creative-commons, and whenever the source is a third party.
Shorts have no fixed time slot. Use the customScheduled time the task prompt gives (identical dueAt on every channel, never addToQueue or shareNow); if the prompt gives none, save as drafts (saveToDraft true) and say so.
Then append {date, kind:"short", slug, game, angle, slot, clips:[source urls], buffer:{...}} to state/posted.json, commit, push.
