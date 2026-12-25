# yt-export

Export **your** YouTube account data — your playlists, liked videos, Watch
Later and liked music — into JSON, CSV and Markdown files, using the official
YouTube Data API v3 with a read-only scope. Everything stays on your machine;
the only network traffic is to Google's API.

Files produced per run (in `out/<timestamp>/`, plus an `out/latest` symlink):

| File | Contents |
|------|----------|
| `export.json` | everything, one machine-readable document |
| `playlists.csv` | one row per playlist (title, privacy, count, description…) |
| `NN-<slug>.csv` | one row per video for each of your playlists |
| `liked-videos.csv` | your likes (special playlist `LL`) |
| `watch-later.csv` | Watch Later (`WL`) — usually empty via API, see below |
| `liked-music.csv` | YouTube Music likes (`LM`), if the account has any |
| `summary.md` | human-readable overview |

Each video row carries: position, video ID, URL, title, channel, when you
added it, and when the video was published.

## One-time Google Cloud setup (~5 minutes)

The script talks to Google as *your own* OAuth app, so you need to create a
free credential file once:

1. Go to <https://console.cloud.google.com/> and create a project (any name,
   e.g. `yt-export`).
2. In **APIs & Services → Library**, find **YouTube Data API v3** and click
   **Enable**.
3. In **APIs & Services → OAuth consent screen**, choose **External**, fill
   in the minimal required fields (app name + your email), then under
   **Audience/Test users** add the Google address of the YouTube account.
   Then click **Publish app** (push it to *In production*) and **skip
   verification** — do **not** leave it in *Testing* mode: Google expires
   test-user refresh tokens after 7 days, which would force a re-consent
   every week. An unverified personal app merely shows a bypassable
   "unverified app" screen and is capped at 100 users — irrelevant for one
   person.
4. In **APIs & Services → Credentials**, **Create credentials → OAuth client
   ID**, application type **Desktop app**, then **Download JSON**.
   Desktop is strongly preferred: loopback redirects work on any port with
   no registration. If you pick **Web application** instead, you must add
   `http://localhost:8095/` to its **Authorized redirect URIs** — exact
   match, including the trailing slash.
5. Save the downloaded file as `client_secret.json` in this directory.

You can revoke the app's access anytime at
<https://myaccount.google.com/permissions>. The scope requested is
`youtube.readonly`.

## Run it

```bash
cd ~/git/yt-export
./setup.sh                                # once — creates .venv, installs deps
.venv/bin/python yt_export.py
```

(The `.venv` is already created and working on this box. `setup.sh` also
handles systems like this one, where `python3 -m venv` lacks `ensurepip`, by
bootstrapping pip via get-pip.py.)

## API-key mode (public data, plus unlisted by ID)

This box keeps its API keys in `~/.dsh/.env`; `yt_export.py` reads the
`YT_API_KEY` line from there (or `$YT_API_KEY`, or `--api-key-file PATH`)
and never prints it. With just the key you can export everything **public**
about any channel — including your own public playlists and uploads:

```bash
.venv/bin/python yt_export.py --channel @handle
.venv/bin/python yt_export.py --channel UCxxxxxxxxxxxx           # channel id
.venv/bin/python yt_export.py --channel "https://www.youtube.com/@handle"
```

Individual playlists work too — **public and unlisted alike** — when you give
the script the playlist ID or URL (repeat `--playlist` for several):

```bash
.venv/bin/python yt_export.py --playlist PLxxxxxxxx
.venv/bin/python yt_export.py --playlist "https://www.youtube.com/playlist?list=PLxxxxxxxx"
```

Liked videos, Watch Later and *private* playlists are personal data —
Google releases those only over OAuth. No API-key configuration can ever
read them: console restrictions only narrow where a key works, they never
widen what it sees, because a key carries no user identity. The OAuth setup
below is the only route to those.

The first run opens a browser to pick your Google account and consent once —
Google will show an "unverified app" warning because it's your own personal
app: click *Advanced → Go to yt-export (unsafe)*; that's normal for test-mode
apps you own. The authorization is saved to `token.json`, so later runs are
silent and unattended.

### Getting client_secret.json onto this box

This box runs sshd, so from your laptop:

```bash
scp ~/Downloads/client_secret_*.json <you>@192.168.92.9:/tmp/client_secret.json
```

then move it to `/home/gina/git/yt-export/client_secret.json` (or just tell
Gina where you put it). Alternatively paste the JSON contents to Gina in
chat: Google explicitly treats desktop-app client secrets as non-confidential
(they ship inside every installed desktop app), and the file is gitignored
here either way.

### Authorizing this box (one-time)

`token.json` is what the box keeps; the consent click is the only step that
needs a browser. Pick whichever is easiest:

**Option A — paste-back flow, no tunneling needed** (recommended):

```bash
.venv/bin/python authorize_paste.py start     # prints a consent URL
# open that URL on ANY device (phone is fine), pick your account, Allow
# the browser lands on http://localhost:8095/… which will not load — expected
.venv/bin/python authorize_paste.py finish '<FULL URL from the address bar>'
```

The one-time code inside the pasted URL expires in minutes and is exchanged
directly box→Google; the refresh token never leaves this machine.

**Option B — SSH port forward** (run from your laptop):

```bash
ssh -L 8090:localhost:8090 <you>@<box>
# on the box:
.venv/bin/python yt_export.py --no-browser --port 8090
# copy the https://accounts.google.com/... URL it prints into your laptop
# browser; after consent the redirect lands on localhost:8090, which the
# tunnel delivers to the box, and the script continues automatically.
```

**Option C — authorize on your laptop, copy the token.** Run the script once
on any machine with a browser, using the same `client_secret.json`, then copy
the resulting `token.json` to this box. Tokens are portable; they keep
refreshing on their own.

Once `token.json` exists here, I/you can re-run exports on this box without
any browser at all.

## Watch Later, and other things the API can't give you

- **Watch Later (`WL`)**: Google stopped serving its contents through the
  Data API (it comes back empty). Use the included fallback on a machine
  where your browser is logged into YouTube:

  ```bash
  ./fetch_wl_ytdlp.sh chrome        # or firefox / edge / brave / chromium
  # writes out/watch-later.json
  ```

- **Liked music (`LM`)** is fetched automatically when it exists.

- **Playlists saved from other channels** (the *Save playlist* button):
  no official API exposes them. If you have a handful, export each by URL:

  ```bash
  .venv/bin/yt-dlp --flat-playlist -J \
    "https://www.youtube.com/playlist?list=PLxxxxxxxx" > playlist.json
  ```

  Those don't require any login when the playlist is public.

## Quota

The free tier gives 10,000 API units per day. Every call this script makes
costs exactly 1 unit and fetches up to 50 videos, so even a library of
5,000 videos uses ~120 units — about 0.001% of the daily allowance. Each
run prints its own usage.

## Handy flags

```bash
.venv/bin/python yt_export.py --playlists 'music|workout'   # only matching playlists
.venv/bin/python yt_export.py --channel @somebody           # public export of a channel
.venv/bin/python yt_export.py --playlist PLxxxx --playlist PLyyyy  # by id, incl. unlisted
.venv/bin/python yt_export.py --skip-items                  # metadata only, seconds
.venv/bin/python yt_export.py --skip-playlists              # just likes / WL / LM
.venv/bin/python yt_export.py --max-items 10                # quick test run
.venv/bin/python yt_export.py --reauth                      # switch Google account
```

## Files

- `yt_export.py` — the exporter (main program)
- `authorize_paste.py` — one-time consent for headless boxes (paste-back flow)
- `fetch_wl_ytdlp.sh` — Watch Later fallback via yt-dlp + browser cookies
- `setup.sh` — creates the virtualenv and installs dependencies
- `requirements.txt` — Python dependencies
- `.gitignore` — keeps `client_secret.json`, `token.json` and `out/` out of git

`client_secret.json` and `token.json` are **secrets**; don't commit or share
them (the `.gitignore` already excludes them).
