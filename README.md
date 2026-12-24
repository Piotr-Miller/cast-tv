# cast-tv

Put a video or a photo on a Samsung TV - from a local disk, a GoPro cloud library, OneDrive, Google
Photos or a Nextcloud server - from Linux or Windows, with no app installed on the TV. A local web
UI browses the four clouds, and the same process serves the media, so the phone on the couch can
pick what plays on the big screen.

```bash
cast-tv                                # open the UI (and print the address for the phone)
cast-tv film.mkv                       # find the TV, serve the file, start playback
cast-tv film.mkv -s subtitles.srt      # with external subtitles
cast-tv IMG_4823.HEIC                  # a photo; HEIC is converted to JPEG on the fly
cast-tv a.jpg b.heic c.mp4 -i 5        # a slideshow: photos hold 5 s, videos play to the end
cast-tv "https://example.com/clip.mp4" # relay a remote stream
cast-tv --list                         # show discovered renderers
cast-tv --stop                         # stop playback
```

Tizen exposes a UPnP/DLNA renderer, so the TV can be told to play a URL. `cast-tv` discovers
it over SSDP, serves the material over HTTP with `Range` support, and sends
`SetAVTransportURI` + `Play`. Video is not transcoded: the TV pulls the bytes straight off the
laptop's disk (or through the laptop from the cloud), and the remote drives seeking as usual.

## Install

**Download** (nothing else to install): the latest
[release](https://github.com/Piotr-Miller/cast-tv/releases) has one file per system.

- **Windows**: `cast-tv-windows-x64.exe`. Double-click it: cast-tv opens in its own window. The
  file is not signed, so the first start shows "Windows protected your PC": click **More info →
  Run anyway**. Allow it on private networks when the firewall asks.
- **Linux** (x86-64, glibc 2.35 or newer, e.g. Fedora): `cast-tv-linux-x64`, then
  `chmod +x cast-tv-linux-x64 && ./cast-tv-linux-x64`; it opens in its own window.

The first start of a new build unpacks the file into a folder unique to that build (about
550 MB on Linux, 80 MB on Windows). Later starts reuse it and open sooner. See
[Where files live](#where-files-live) for the path and [Limitations](#limitations) for cleanup.

Keep the file where it is, then click **Add to Start menu** (Windows) or **Add to menu** (Linux)
in the window: cast-tv appears in Start or in the applications overview with its icon, and starts
from there without a console. After moving the file, start it once from the new place and click
**Update menu entry**; **Remove from menu** takes the entry away again. Nothing else is installed.

The download is `cast-tv` only - the UI and the command line below; `cast-gopro` and
`cast-photos` come with the pipx install. `cast-tv --version` says whether the Google Photos
client is built in (it is, in a release) and which browser would open the gopro.com window.

**From source**, with Python 3.10 or newer and [pipx](https://pipx.pypa.io/), which puts
`cast-tv`, `cast-gopro` and `cast-photos` on the path on both systems:

```bash
# Fedora
sudo dnf install pipx
pipx install git+https://github.com/Piotr-Miller/cast-tv

# Windows (PowerShell)
py -m pip install --user pipx
py -m pipx ensurepath          # then open a new terminal
pipx install git+https://github.com/Piotr-Miller/cast-tv
```

That install opens the UI in a browser tab. For the cast-tv window, add the `window` extra
(pywebview with WebView2 on Windows, Qt WebEngine on Linux; about 250 MB on Linux):

```bash
pipx install --force "cast-tv[window] @ git+https://github.com/Piotr-Miller/cast-tv"
```

Dependencies come with it: `pillow` and `pillow-heif` (photo conversion), `ifaddr` (discovery on
every network interface), `platformdirs` (config paths). `ffprobe` is optional and only used to
warn about audio codecs the TV cannot decode; on Windows it is a manual download. `ffmpeg` is
optional too: with it, film tiles show a frame of the film (see *Film thumbnails* below).

From a checkout, for development:

```bash
python -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/python -m castlib          # the UI
.venv/bin/python -m pytest
```

The extensionless scripts at the root (`cast-tv`, `cast-gopro`, `cast-photos`) still work when
symlinked into `~/.local/bin`, the way this was installed before pipx.

## The UI

`cast-tv` with no arguments starts the server on port 8895 and opens the UI in the cast-tv
window - or in a browser tab, without the `window` extra, with `--no-window`, or when the window
cannot open (Diagnostics then say why). **Open on your phone** in the window lists every LAN
address of the machine, each with Copy and a QR code: open it on a phone on the same network and
it is the same UI. Started from a terminal, cast-tv prints the addresses there too.

- **The TV** is shown in the header: the first renderer discovery finds, or the one chosen
  before (remembered), or `-t` / `$CAST_TV`. Several renderers give a dropdown; none gives a
  banner that lists every network interface the search went out on and how many devices
  answered on each, with "search again" and a field for the TV's address.
- **Five tabs**, each behind its own connection step - GoPro, OneDrive, Google Photos,
  Nextcloud and Folders (setup below; Folders only on this computer). Ticking items builds a
  selection that survives switching tabs, so one slideshow can mix sources. **Select all** above
  the tiles ticks every tile the folder shows (those loaded so far, after the Video / Photos
  filter), in on-screen order; pressed again, it unticks them. A connected or expired
  tab has **Disconnect** (top of its list, or under the button on its sign-in screen), which
  forgets that sign-in on this computer.
- **Casting** replaces whatever plays. **Start show** plays the selection in the order it was
  ticked: a photo holds for the interval (8 s by default, adjustable, remembered), a video plays
  to its end. Pause, next, previous and stop are in the slideshow bar.
- **Diagnostics** keep the last 50 errors, each on the item or source it belongs to: an expired
  token, a TV that never fetched a byte (with the firewall command), DTS audio (with the
  `ffmpeg` line that fixes it), a source too heavy for the TV.

cast-tv runs while its window is open: it is what streams to the TV. **Closing the window**
stops playback on the TV and ends it, and so do `Ctrl+C` in the terminal that started it, closing
that console window on Windows, and signing out. A release started by a double-click or from the
menu shows no console. In a browser tab, **Quit cast-tv** in the header does the same. Starting a
second `cast-tv` while one runs brings its window to the front (or opens its UI in a tab).

**Exposure.** The server listens on the LAN, because the TV has to reach it. `/api` and `/ui`
answer only requests whose `Host` is this machine and whose `Origin`, if any, matches it, so a web
page open in the browser cannot drive the TV; media addresses carry a per-process token and are
exact-match lookups.

The **Folders** tab is the exception: it answers only this computer (the cast-tv window or
`localhost`). From a phone or any other device, its list, its thumbnails and any cast or slideshow
naming it are refused (403), and while a Folders item plays the phone sees only its name and kind,
never its path. A forwarder running on this computer - `tailscale serve`, `ssh -L` and the like -
makes a remote client look local, so do not run one while folders are added.

## Firewall

The TV connects *inbound* to port 8895. When the port is closed the TV fetches nothing, and
cast-tv says so ("the TV fetched zero bytes") with the command for this system:

```bash
sudo firewall-cmd --add-port=8895/tcp                     # Fedora, until reboot
sudo firewall-cmd --permanent --add-port=8895/tcp && sudo firewall-cmd --reload
```

```powershell
# Windows, as administrator; or accept the prompt on the first start
netsh advfirewall firewall add rule name="cast-tv" dir=in action=allow protocol=TCP localport=8895
```

Windows also blocks silently when the network is classed **Public**; make the home network
Private. The startup banner prints the same hint.

A laptop managed by an employer can carry a firewall policy that blocks every incoming
connection. No allow rule outranks it, so the command above cannot help, and casting from that
machine is not possible. On Windows cast-tv checks for such a rule at startup (no administrator
rights needed) and, when it finds one, says so in the banner and in the "fetched nothing" error
instead of offering the command.

## Sources

### GoPro

No publicly documented, self-serve sign-in for third-party applications was found (checked
2026-09-20; see Limitations), so the tab borrows your own gopro.com browser session. Press
**Open gopro.com**: cast-tv starts a Chromium-family browser already on this computer (Chrome,
Chromium, Edge or Brave, Chrome first; Firefox cannot be used, it removed the protocol this
needs in version 141, July 2025) as a window of its own on a profile of its own, showing the
GoPro media library. Sign in there the way you always do. cast-tv reads the session cookie of
that window over the browser's DevTools protocol, checks it against `api.gopro.com`, stores it
exactly as a pasted token was stored, and closes the window; the tab lists the library and the
header says when the session was captured. The window opens on the machine running cast-tv,
whichever device pressed the button (the phone sees a note saying so). **Cancel**, closing the
window yourself, or five minutes without a sign-in end the round and bring the button back.

The profile lives in the config directory as `gopro-browser` (readable by you only, the
browser's password manager switched off in its settings) and keeps whatever gopro.com remembers
between rounds; its HTTP cache is under the cache directory. Your own browser and its profile
are never touched. `cast-tv --version` names the browser the window would use;
`$CAST_TV_BROWSER` points it at a specific executable, which is then the only one tried.

When no such browser is found, or it fails to start, the tab says why and takes a bearer token
pasted from a signed-in browser instead, with the steps on screen (`cast-gopro` prints the same
steps; `cast-gopro --token eyJhbGc...` stores the value). `$GOPRO_TOKEN` overrides whatever is
stored.

When GoPro later refuses the session, the tab shows a banner over the list and offers **Open
gopro.com again**. How long a session lasts is not promised: cast-tv keeps what it observes
(when and how the session was captured, when it last worked, when it was first refused, the
cookie's expiry) in `gopro-session.json` next to the token, and the first refusal puts that
observed period on one Diagnostics card.

Camera originals can be too much for a TV to decode - a 5.3K clip runs at 119 Mbit/s in a
3840x3360 frame, which this TV refuses outright - so a heavy clip defaults to the proxy variant
the cloud already holds, and the source stays one click away.

### OneDrive

Sign-in is Microsoft's device code flow: the tab shows a code and the Microsoft address to enter
it at, and the code can be entered on any device - the phone included. The refresh token is kept and
renewed silently. The whole drive is browsable from the root; only photos and videos are listed.

The app ships with the owner's Entra app registration. To use your own: register an app in
the Entra admin centre with *Personal Microsoft accounts* among the supported account types,
add the *Mobile and desktop applications* platform, set **Allow public client flows = Yes**
(Authentication, Advanced settings), and put its Application (client) ID in
`$ONEDRIVE_CLIENT_ID`.

### Nextcloud

In the Nextcloud tab, type your server's address (`cloud.example.com`, or with its subfolder,
`example.com/nextcloud`) and press **Connect**. The tab shows a link with **Copy link**: open it
on any device - the phone included - sign in to Nextcloud there as you always do (two-factor
included) and press **Grant access**. Within a few seconds the tab lists your root folders;
nothing is copied by hand. **Cancel** stops the round; the link stays valid for 20 minutes.

Only **HTTPS** servers are accepted: an `http://` address is refused with a note under the field,
because the app password would cross the network unencrypted. One server and one account at a
time: to switch, press **Disconnect**, then type the other address.

cast-tv gets an **app password** of its own, stored as `nextcloud.json` in the config directory
(below) and sent only to the address you typed. The whole account is browsable by folder; only
photos and videos are listed. Photo tiles carry the server's preview, HEIC included. A film tile
carries the server's preview when its admin enabled film previews; otherwise it shows a frame
cast-tv makes itself when `ffmpeg` is installed, and a placeholder when it is not (see *Film
thumbnails* below). Each tile shows the file's **last-modified date** on the server (the tooltip
says so), which is not always the day it was taken.

A **film is downloaded before casting** (the tile shows `downloading N%`), then the TV reads it
from this computer's disk and the remote seeks as usual. Relayed straight from the server, a camera
film of about 134 Mbit/s stopped every few seconds on a laptop on Wi-Fi, which then carries the
film twice, in from the server and out to the TV; from the disk it played smoothly. At the
490 Mbit/s measured from one hosted server, a 490 MB film takes about 8 s to fetch. Downloads go to
the same temporary folder, under the same limits, as Google Photos' originals (below).

**Removing cast-tv's access.** Press **Disconnect** in the tab: cast-tv deletes `nextcloud.json`
at once, then asks the server to revoke the app password. If the server does not confirm
(unreachable, or an error), the tab says the entry may remain; remove it on the
server under your avatar → **Settings** → **Security** → *Devices & sessions*, where cast-tv's
entry has a menu with **Revoke**. Revoking it there yourself works too: the next folder you open
shows a banner over the last list, and **Connect again** signs in to the same server without
retyping it.

### Folders

Films and photos from folders on this computer's disk. In the Folders tab, press **Choose
folder…** (in the cast-tv window; it opens the system folder dialog) or type a folder's full path
and press **Add**. Each added folder is a tile; open it to browse its whole tree of subfolders.
Only photos and films cast-tv can send are listed; hidden files and folders are skipped. Photo
tiles carry a thumbnail, HEIC included; film tiles show a frame of the film when `ffmpeg` is
installed, a placeholder when it is not (see *Film thumbnails* below).

The tab and everything in it work **only on this computer**: a phone opening the UI has no
Folders tab (see *Exposure* above). Nothing outside an added folder can be reached, not even
through a link inside it.

The list of added folders is `folders.json` in the config directory (below). **Remove** on a
folder's tile (press it twice) takes that folder off the list, and **Remove all folders** at the
top of the list empties it; neither touches the files on disk. A folder that has gone missing (an
unplugged drive) keeps its tile, marked *not found*.

### Film thumbnails

A Folders film, and a Nextcloud film the server has no preview for, shows a **frame of the film**
on its tile: the first keyframe at or after 1 s into it (a shorter film gives its first keyframe),
at most 512 px on each side. cast-tv makes it with the computer's own **`ffmpeg`**; it carries
none. Install it, then close cast-tv and start it again (it looks for `ffmpeg` once per run):

- **Fedora:** enable [RPM Fusion](https://rpmfusion.org), then `sudo dnf install ffmpeg`. Fedora's
  own `ffmpeg-free` cannot decode HEVC, which phone and camera films often are; if it is already
  installed, `sudo dnf swap ffmpeg-free ffmpeg --allowerasing`.
- **Windows:** in PowerShell, `winget install Gyan.FFmpeg`; then close cast-tv and start it again
  from a new PowerShell window, which sees the path the install added.

Without `ffmpeg`, film tiles keep their placeholder and the Diagnostics panel says once how to
install it, with the command and a **Copy command** button; an `ffmpeg` that cannot decode a film's codec is named there once too. A Nextcloud
film is read through cast-tv's own address on this computer, so `ffmpeg` never sees the app
password; it reads part of the film, not the whole file. Two films are read at a time.
A film `ffmpeg` cannot turn into a frame keeps its placeholder until cast-tv restarts; one that
timed out or could not be read is tried again after 5 minutes, when its folder is opened again.
MOV, MP4, M4V, 3GP, MKV, WebM, AVI, MPEG-TS, MPEG, VOB, WMV, FLV and OGV films get a frame; a
film of another kind may keep the placeholder.

Frames are kept as JPEG files under `frames/` in the cache directory (below), at most 100 MB in
all, the least recently used removed first; an edited film gets a new frame. **Disconnect** in
the Nextcloud tab and **Remove all folders** delete that tab's frames; **Remove** on one folder
leaves them to age out.

### Google Photos

Since 31 March 2025 the Library API only exposes items the user explicitly picks, so the tab
uses Google's **Picker API**: connect once, then "Pick in Google Photos" opens Google's own
picker - its link works on the phone too - and whatever is picked lands in the grid. Picks last
for the session; the connection survives a restart.

The release carries cast-tv's own Google client, so Connect needs no setup. That client is in
Google's **testing** mode until the app is verified: only Google accounts the author has added as
**test users** can connect (anyone else sees Google's "Access blocked"; ask to be added), and
Google asks for consent again about once a week. The consent itself must be given in a browser
on the machine running cast-tv: Google sends it back to `127.0.0.1`.

*The author adds a test user* in the Google Cloud console, project `cast-tv`: Google Auth
Platform → Audience → Test users → Add users.

*Your own client (optional; a source install needs one):* a Google Cloud project with the
**Photos Picker API** enabled, an OAuth consent screen (Testing mode, with yourself as a test
user), and an OAuth client of type **Desktop app**. Point `$GOOGLE_CLIENT_JSON` at its JSON, or
save it as `google-client.json` in the config directory (below); either wins over the built-in
client.

A picked **video** is cast as its original by default, and the original is **downloaded before
casting**: its host ignores range requests, and the TV gives up waiting for the end of the file.
It goes to a per-process directory under `/var/tmp` (`%TEMP%` on Windows), deleted when the item
leaves the session or cast-tv exits; a directory left by a killed run is removed at the next
start. One download may be at most `$CAST_TV_DOWNLOAD_MAX_GB` GiB (default 16, or a quarter of
the filesystem if that is less), all downloads together at most a quarter of it, and a download
stops before a write would leave less than 5 % of it free (at least 1 GiB). The tile's **1080p
stream** variant is relayed and downloads nothing.

**Share links** from other people's libraries work too, pasted into the tab or given to
`cast-photos`. In the tab, a link to a video lists a video tile, and a link to a photo lists a
photo tile with its thumbnail, cast and shown in a slideshow like a picked photo. A **motion
photo**'s tile asks which variant to cast: the photo, or its short clip as Google's 1080p H.264
stream (its original clip is HEVC at 120 fps, which the TV refuses); a slideshow shows the photo.
A link to an **album** is refused with a note under the link field: albums are not cast yet, so
share a single photo or video instead. `cast-photos <link>` casts a video from a link, never a
photo: given a photo link it says to paste the link into the Google Photos tab. For a video the
page is parsed for candidate stream URLs, each is probed with a one-byte range request, and the
first that answers as video wins. Public links need nothing; private ones need a cookie jar
(`-c cookies.txt`).

## Command line

| `cast-tv` flag | Meaning |
| --- | --- |
| `-s, --subs FILE` | external `.srt`, passed via Samsung's `sec:CaptionInfoEx` extension |
| `-t, --tv IP` | skip discovery (also read from `$CAST_TV`) |
| `-p, --port N` | HTTP port to serve on, default 8895 |
| `-i, --interval S` | seconds a photo holds in a slideshow (default: the saved setting, 8) |
| `--show` | run a slideshow even for a single file |
| `--title TEXT` | name to show instead of the file name |
| `-c, --cookies FILE` | Netscape cookie jar, for relaying material behind a login |
| `-d, --debug` | log every request the TV makes |
| `--no-browser` | start the UI without opening a browser |
| `--list` | list discovered DLNA renderers |
| `--stop` | stop playback and exit |

```bash
cast-gopro                                 # list the GoPro cloud library
cast-gopro 3                               # cast the third entry
cast-gopro 3 -q proxy                      # ... as the lighter proxy variant
cast-gopro https://gopro.com/v/AbCdE       # public GoPro share link
cast-photos --pick                         # pick in Google Photos' own picker, then cast
cast-photos https://photos.app.goo.gl/xxx  # Google Photos share link to a video
cast-photos <private link> -c cookies.txt  # private item, with your cookies
```

`--url-only` on either prints the resolved address instead of casting it.

## Relaying a remote stream

Given an `http(s)://` address, or a cloud item, the laptop becomes a relay: it fetches upstream
(over TLS, with the source's credentials) and re-serves the stream to the TV as plain HTTP,
forwarding `Range` both ways so seeking still works. Data passes through memory in 256 KB chunks
and is never written to disk. Cloud download addresses expire after about an hour, so they are
resolved when the TV opens the stream, and resolved again if the cloud refuses a stale one.

A source that ignores `Range` and answers `200` with the whole file is compensated for: the
relay skips to the requested offset itself and synthesises the `206` the TV expects. Without
that the TV asks for the offset of the MP4 index, receives the start of the file, and quietly
refuses to play. `--debug` prints every request the TV makes, which is how that was found.

This exists because the TV will not fetch an HTTPS URL itself - it accepts the SOAP call
without complaint and then sits in `STOPPED` - and because it has no way to authenticate
against a cloud account.

## Photos

A photo is prepared before the TV hears about it: fetched whole, turned upright by its EXIF
orientation, converted to JPEG when it is HEIC, WebP, oriented, or a JPEG carrying extra images
(a Pixel Ultra HDR or motion photo), downscaled to fit 4096x4096, and kept in a bounded
per-process cache (256 MB) that disappears with the process. JPEG and PNG that need none of that
are served as they are. GIF, raw and other stills the TV cannot show are not listed.

## Where files live

| | Linux | Windows |
| --- | --- | --- |
| tokens, settings, `google-client.json`, `gopro-session.json` (session timing, never the token), `folders.json` (the added folders) | `~/.config/cast-tv` | `%APPDATA%\cast-tv` |
| the gopro.com window's browser profile | `~/.config/cast-tv/gopro-browser` | `%APPDATA%\cast-tv\gopro-browser` |
| that profile's HTTP cache | `~/.cache/cast-tv/gopro-browser-cache` | `%LOCALAPPDATA%\cast-tv\Cache\gopro-browser-cache` |
| listing cache (metadata only) | `~/.cache/cast-tv` | `%LOCALAPPDATA%\cast-tv\Cache` |
| film thumbnails, one folder per tab (at most 100 MB) | `~/.cache/cast-tv/frames` | `%LOCALAPPDATA%\cast-tv\Cache\frames` |
| the release file's unpacked copy, one folder per build | `~/.cache/cast-tv/<version>-gh<run>.<attempt>` | `%LOCALAPPDATA%\cast-tv\<version>-gh<run>.<attempt>` |
| converted photos, per process | `/tmp/cast-tv-photos-*` | `%TEMP%\cast-tv-photos-*` |
| downloaded Google Photos and Nextcloud videos, per process | `/var/tmp/cast-tv-videos-*` | `%TEMP%\cast-tv-videos-*` |

Token files (`nextcloud.json` among them) are written readable by their owner only (mode 0600
on Linux); the browser profile is 0700. **Disconnect** in a tab forgets its sign-in: on GoPro it
also removes the browser profile and its cache, on Nextcloud it then asks the server to revoke
cast-tv's app password. All of them can be deleted by hand while cast-tv is not running.

## Limitations

**Audio codecs.** Video is passed through untouched, so the TV has to decode it. H.264, HEVC,
AV1 and VP9 with AAC/AC3/EAC3 are fine; **DTS and TrueHD are not decoded** - picture plays,
sound is silent. `cast-tv` probes local files for this before sending and prints the `ffmpeg`
command that re-encodes just the audio.

**The machine must stay awake** for the whole session; the material is streamed, not handed
over. While something plays, cast-tv holds a `systemd-inhibit` idle and sleep lock on Linux, and
`SetThreadExecutionState` on Windows (which keeps the display on as well); both go when playback
stops or cast-tv exits.

**Subtitles** as a separate `.srt` rely on a Samsung-specific DLNA extension. Subtitles muxed
into an MKV work on their own.

**Photos** are decoded on the laptop; a 20-megapixel HEIC from OneDrive took about 6 s from
the click to the TV fetching it. A slideshow prepares the next two photos ahead.

**The TV's own screen saver covers a photo after two minutes**, and a slideshow does not stop
it: the panel protection on a Samsung OLED reacts to a motionless picture and counts from the
last press of the TV's remote, not from anything cast-tv does. Measured on a 2025 S85F
(firmware `T-PTMFDEUC-0090-1301.0`): a still photo went dark 124 s after a key press, a
slideshow changing every 8 s went dark inside the same window, while a moving film was still
playing after six minutes. **A paused film is a still picture too.** Nudge the remote to bring
the picture back - the cast keeps running behind the saver, so the photo returns by itself and
nothing needs re-casting. Samsung's own manual for this series is explicit - "Wygaszacz
ekranu nie można wyłączyć, aby zapewnić ochronę pikseli. (S8*F/S9*F)", the screen saver cannot
be switched off, to protect the pixels - and the Panel Care menu offers only pixel shift, logo
brightness and pixel refresh. Nothing in DLNA can suppress it either; suppressing it is an
opt-in call available only to apps running on the TV itself. The measurements are in
`context/archive/`, under the `s11-screensaver` change.

**Google Photos** picks are not kept across restarts, and the one-time consent must happen on
the host, as must the gopro.com window.

**No publicly documented, self-serve sign-in for third-party applications was found** (checked
2026-09-20), so the GoPro tab runs on your own browser session and nothing more. All read
2026-09-20: GoPro's developer page advertises a "Cloud API (BETA)" whose *Request Access* leads
to a business partnership form that asks for a company, and what access the beta grants, to
whom and on what terms is not published (https://gopro.com/en/us/info/developer-tools,
https://gopro.com/en/us/connect); Open GoPro documents the camera only, over Bluetooth, Wi-Fi
and USB (https://gopro.github.io/OpenGoPro/docs/); and the Terms of Use, §9 (last updated
2024-04-11, https://gopro.com/en/us/legal/terms), permit access to the service only through
GoPro's own software or a generally available web browser. cast-tv therefore borrows the
session of a browser window you signed in to - the same footing as the pasted token it
replaces, not a client GoPro has sanctioned - and GoPro can end that on its side at any time.
How long a captured session lasts is not known; nothing here promises a lifetime, and once one
is observed it is recorded with its date.

**The release keeps unpacked builds on disk.** After the desktop window opens, cast-tv tries to
remove older build folders. It keeps the current build, the most recently used other build, and
any build used in the last 7 days or still running. It leaves a folder in place if it cannot
verify that removal is safe or cannot remove it. You can delete build folders by hand while
cast-tv is fully closed. On Windows the firewall may ask again to allow a new build on private
networks because the unpacked executable has a new path.

**Local folders** are browsable and castable only from this computer (the Folders tab), never
from a phone. Local files cast from the command line still show up in the UI for that session.

**Film thumbnails need `ffmpeg`** on the computer running cast-tv (see *Film thumbnails*); the
release does not carry it.

## Repository tooling

`ai-toolkit setup` installs the authoring skills locally, from the version pinned in
`.ai-toolkit/config.json` (1.23.0; the `install` field there is the exact command): the managed
skills, the recovery channel and the Millrune loop (`rune-*`), as in lumina-clean-ai. None of it is
tracked here - see `.gitignore`, which covers every path `setup` writes. The recovery channel and
Millrune carry course-licensed material, so they live only in a local checkout and never enter this
public repository.

Tests run on every pull request on `ubuntu-latest` and `windows-latest`
(`.github/workflows/test.yml`); there is no TV in CI, so the cast lifecycle is covered with a
scripted fake of the SOAP calls and checked by hand against the real TV.

## Tested on

Samsung QE83S85FAEXXH (83" OLED, Tizen, 2025) and Fedora 44, against a live GoPro cloud library,
a personal OneDrive and a live Google Photos account. Any DLNA renderer exposing `AVTransport:1`
should work; the subtitle path is Samsung-specific.
