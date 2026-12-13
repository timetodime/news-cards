# News runs (batch 1 at 10:00 AM, batch 2 at 1:00 PM)
Read playbook/common.md first, then playbook/reel.md.
FORMAT (from 2026-12-13): every news run makes a REEL (9:16 video: photo with a big headline on top, rounded info card, official trailer footage at the bottom) following playbook/reel.md, NOT a card carousel. Use a carousel only as the fallback reel.md describes.
Find ONE gaming news story from the last ~24 hours.
- Niche and specific is preferred over broad headlines: a patch's exact changes, a balance update, an engine/mod/tool update, a Steam Next Fest or demo detail, a pricing or subscription change, an indie release with a standout feature, esports roster/rule changes, a console/PC hardware or firmware update, a delisting, a sale with real numbers. Skip generic "game X announced" with no detail unless it is major.
- Use more detail than a headline would: version numbers, platforms, dates, prices, named features. The info block should read like a tight briefing.
- Search several sources (WebSearch standard mode, several different queries), pick the story with the most verifiable detail and that has usable art (one strong key art for the top, an official trailer for the bottom - Steam app id or official channel - plus 2-4 official screenshots as backup).
- A reel holds one card of text, so pick the 2-3 facts that matter most; the rest goes in the caption. Kicker examples: NEWS, PATCH NOTES, DEMO, PRICE CHANGE, ESPORTS.
- slug kind = "news": reels/<YYYY-MM-DD>-news-<short-slug>.json (carousel fallback: jobs/<same name>.json).
