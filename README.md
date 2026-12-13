# news-cards

Daily Dime Plays Games content pipeline. Agents write job files, GitHub Actions do the rendering that the agent sandbox cannot, and posts are scheduled in Buffer. Rules for the agents live in `playbook/`.

## Card carousels
`jobs/<slug>.json` -> `.github/workflows/render.yml` -> `cards/<slug>/cardN.png`. See `playbook/common.md`, `news.md`, `history.md`.

## News reels (news runs use these)
`reels/<slug>.json` -> `.github/workflows/reel.yml` (`shorts/reel.py`) -> 9:16 MP4 on the `reels` release + `reels-out/<slug>.json` manifest and `.jpg` preview. Photo on top, one block of info, video at the bottom. See `playbook/reel.md`.

## Short-form video clips
`videos/<slug>.json` -> `.github/workflows/clips.yml` -> 9:16 MP4s on the `clips` release + `clips/<slug>.json` manifest. See `playbook/shorts.md`.

The clip tool is `shorts/clips.py` (yt-dlp + ffmpeg) and also runs on your own computer:

    pip install -U "yt-dlp[default]"   # needs ffmpeg on PATH
    python shorts/clips.py videos/<slug>.json --out dist --manifest-dir clips

Every clip must declare `rights` (own, licensed, press-kit, creative-commons or public-domain); the tool refuses anything else.
YouTube often blocks GitHub's servers. To get past that, add a repository secret named `YT_COOKIES` containing a Netscape-format cookie file exported from a logged-in browser.
