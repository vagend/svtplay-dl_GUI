# svtplay-dl GUI

![svtplay-dl GUI](screenshot.png)

A desktop app for [svtplay-dl](https://github.com/spaam/svtplay-dl), laid out after
[Open Video Downloader](https://github.com/jely2002/youtube-dl-gui). One app for Mac, one for Windows.
It's a normal app: double-click to open, close the window to quit. Nothing runs in the background,
and it doesn't need Python.

## Getting the app

**Download: https://github.com/vagend/svtplay-dl_GUI/releases/latest**

Every time the code is pushed to GitHub, GitHub builds both apps and puts them on this repo's
**Releases** page under **Latest build** (the build takes about 5 minutes; you can watch it on the
**Actions** tab).

### Mac

1. Download **svtplay-dl-GUI-mac.dmg** from Releases and open it.
2. A window opens with the app and your Applications folder. Drag **svtplay-dl GUI** onto
   **Applications**. (It has to live there to be able to update itself; the app reminds you if it isn't.)
3. The first time only: open it from Applications. macOS says it can't check the app for malware,
   because it isn't signed with a paid Apple developer certificate. Click **Done**, then open
   **System Settings > Privacy & Security**, scroll down, and click **Open Anyway** next to
   "svtplay-dl GUI". Confirm with your password. From then on it opens normally.

The Mac app is built for Apple Silicon (M1 and later).

### Windows

1. Download **svtplay-dl-GUI-windows-setup.exe** from Releases and run it. It installs just for
   you, so no admin password is needed, into your own Programs folder
   (`%LOCALAPPDATA%\Programs\svtplay-dl GUI`), adds **svtplay-dl GUI** to the Start menu (so
   typing its name finds it), and lists it under **Settings > Apps** with an Uninstall button.
2. The first time only: Windows SmartScreen may say it protected your PC. Click **More info**, then
   **Run anyway**.

Uninstalling removes the app, its Start-menu entry, and its settings and logs. svtplay-dl, ffmpeg
and your downloaded videos are left alone.

### svtplay-dl and ffmpeg

The app runs svtplay-dl and ffmpeg, which are installed separately. If either is missing, the app
shows an **Install** button at the top that installs them for you, with Homebrew on a Mac or
winget on Windows. (If the Mac doesn't have Homebrew yet, install it from https://brew.sh first.)

## Updating

- **The app updates itself.** When a newer build is on the Releases page, a green
  "Update app to …" button appears at the top. Click it: the app downloads the new version,
  closes and reopens by itself. Settings shows which version you have and can check right away.
  (Versions before 1.1.0 can't do this yet: download 1.1.0 by hand once.)
- **svtplay-dl:** a green "Update svtplay-dl to …" button appears in the app when a newer version
  is out. It updates through Homebrew, winget or pip, whichever installed it.
- **See what's new first.** Before either update, a window lists what changed since your version
  (the app's list is in [CHANGELOG.md](CHANGELOG.md)). Choose **Update now**, **Later**, or
  **Skip this version**: a skipped version stops asking, and the next one shows up as usual.

## Saving to a network folder

Saving straight to a network folder (for example a Plex server's share) works. The app sees that
the folder is on another computer, downloads to this computer first, and copies the finished
video over at the end. It copies to a temporary `.part` name and renames it when complete, so
Plex never picks up half a file. If the share is busy or unreachable, it keeps trying for about
30 seconds. If it still can't copy, the download is kept on this computer and the card says where.

## TV4 Play

TV4 Play only works with your TV4 account (a free account is enough for the free programs).
svtplay-dl logs in with a *token* you copy from your browser once:

1. Log in on [tv4play.se](https://www.tv4play.se/) in Chrome, Edge or Firefox.
2. Open the developer tools (**F12**, on a Mac **⌥⌘I**), then **Application** (Firefox: **Storage**)
   > **Cookies** > tv4play.se, and copy the value of **tv4-refresh-token**.
3. In the app, open **Settings**, paste it under **TV4 Play login** and click **Check**.

The token is only sent with TV4 Play links and is hidden in the app's logs, so a log can be shared
safely. If TV4 Play stops working later, the token has run out: log in again and copy a new one.
svtplay-dl's own guide: [svtplay-dl.se/tv4play](https://svtplay-dl.se/tv4play/).

Many TV4 Play programs are copy-protected (DRM). svtplay-dl can't download those, and the app says
so. Automatic downloads skip such episodes right away instead of trying them again.

## Automatic downloads (follow a show)

The app can download new episodes of a show by itself, for example every morning.

1. Paste the show's link: the show's own page, not one episode's (on TV4 Play that's a
   `tv4play.se/program/…` link). Show links from SVT Play, TV4 Play, UR Play, NRK TV and DR TV open
   the show window by themselves; for other sites, turn on **Whole series** first. TV4 Play also
   needs your TV4 login (see **TV4 Play** above).
2. Tick **Follow this show**. Under it you see where new episodes go, when the show is checked, for
   how long and how; click **Change…** to set them (see below). Tick any episodes you want now as
   well, then click the green button.
   **A brand-new show with no episodes yet** opens the same window, saying "No episodes yet", with
   Follow already ticked: its episodes are downloaded as they come out.
3. If automatic downloads are off, the app asks to turn them on.

At each check time your computer starts the app without a window. It downloads the episodes that
weren't there when you followed the show, then quits. Nothing is left running in between.

### Each show's own settings

Set when you follow a show (**Change…**), or later with **Edit** next to it in the clock window:

- **Save new episodes to:** its own folder. It starts as the Save-to folder.
- **Check for episodes:** on the **usual schedule** (set once for all shows on the clock window's
  **Schedule** tab), or on **its own days and times**, for example Mon and Thu at 21:00. A show
  can have several times a day.
- **Follow from / until:** a start date, and an end date or **Forever**. Before the start it isn't
  checked; after the end it's marked ended and left alone.
- **Connect through:** directly, or a VPN or proxy in another country (see below).

Quality, subtitles and format come from the settings at the bottom of the window.

### The clock window

- **Shows:** every followed show with its schedule, dates, connection and folder, and when it was
  last checked. **Get latest** makes the show's next check download its newest episode even though
  it's already out (handy for testing); **Stop following** removes it.
- **Schedule:** the usual schedule, and **every check in a week**: each day and time the computer
  checks, and which shows (and VPNs) each check covers.
- **VPN & proxies:** see below.
- **History:** the last few checks and what they downloaded; **Show log** has the details.
- **Check all now** checks every show that's being followed today, right away.

### Shows from other countries: VPN and proxies

A show that can only be watched from, say, Sweden can be checked through a Swedish connection.
Add one on the **VPN & proxies** tab, pick its country, then choose it for the show (**Edit** >
**Connect through**). Before checking those shows, the app sets up the connection, **checks that
the internet really comes out in that country** (if not, the shows are skipped and the reason
shown), checks them, and disconnects. Shows that use the same connection are checked together.

- **A VPN app with a command line**, such as Mullvad (Mac and Windows) or NordVPN (Windows): the
  app runs its connect and disconnect commands. Click **Mullvad VPN** or **NordVPN (Windows)** to
  fill them in. `{cc}` becomes the country code and `{country}` its name. While it's connected,
  your whole computer uses the VPN.
- **A VPN app without a command line** (most of them): choose **I turn it on myself**. The app
  can't switch it, but it checks the country first and skips the show rather than download from
  the wrong place.
- **A proxy** (SOCKS5 or HTTP, which many VPN services offer per country): only svtplay-dl's
  traffic goes through it. Its password is hidden in the logs.

**Test** connects, shows which country the internet came out in, and disconnects.

### Good to know

- The schedule is your computer's own. On a Mac it's a launchd job: macOS shows a notification
  that svtplay-dl GUI added a background item, and lists it under System Settings > General >
  Login Items. On Windows it's a Task Scheduler task called "svtplay-dl GUI new episodes". All
  the check times of all shows are in that one job.
- **Mac:** if the Mac is asleep at a check time, the check runs when it wakes up. If it's shut
  down, that check is skipped. A notification tells you what was downloaded.
- **Windows:** if the PC is off or asleep, the check runs as soon as it's back on and you're signed in.
- Following a show counts every episode already out as seen, so checks only download episodes
  published after that.
- **To test the schedule:** click **Get latest** next to a show, give it its own time a few minutes
  ahead, and quit the app. At that time your computer starts it without a window and the episode
  appears in the show's folder.
- If a show's folder is a network folder that isn't connected, that show is skipped and tried
  again next time; the other shows still download. An episode that fails five checks in a row is
  skipped from then on; copy-protected ones are skipped at once.
- **Before deleting the app on a Mac**, turn automatic downloads off in the clock window. On
  Windows, uninstalling removes the task.

## Closing

Close the window to quit. If downloads are running, the app asks first: keep downloading, or stop
them and quit. The power button at the top right does the same.

Closing doesn't stop automatic downloads: your computer starts the app by itself for each check.
If something would stop those checks (automatic downloads switched off, the computer's schedule
missing, svtplay-dl not installed, or a show's VPN that you turn on yourself), the app tells you
when you quit, and most of these can be fixed right there.

## Features

- **Recent links:** click the empty link box (or press the down arrow) to pick one of your last
  20 links. They're also in the History tab of the clock window.
- Paste one or many links (Paste button, ⌘V or Ctrl+V anywhere, Enter), or drag a link onto the window.
- **Movies**: paste the movie's own page (no need to press play first and copy that link). It's
  added as one download, ready to go.
- **Whole series**: finds every episode of a show and lets you choose which to add:
  - tick episodes one by one, or shift-click to tick a run of them
  - type ranges like `1-5, 8, 12-`, a whole season like `S2`, or `S1E3-E8`
  - "Latest N", season buttons, All and None
- Checks each video's streams so you can pick an exact one, or use a preset (Best, 1080p … 360p, audio only).
- Subtitles: download .srt, merge into the video, all languages, or subtitles only. Output as mp4 or mkv.
- Download queue with a limit on how many run at once. Stop, retry, Show in Finder or Explorer, and a log for each video.
- Location chip: shows which country your downloads appear to come from, e.g. through your VPN.
  Hover for details, click to check again. A browser-extension VPN doesn't cover downloads, so use
  the VPN's own app, or a proxy in Settings.
- **Follow a show**: new episodes are downloaded automatically, each show on its own schedule,
  dates, folder and (if needed) VPN or proxy (see above).
- **Subfolder per series** switch at the bottom of the window: a series' episodes go in a folder named
  after the series, inside Save to. Movies and single programs go in a folder called "movies".
- Settings: svtplay-dl location, file name pattern, overwrite, thumbnail,
  .nfo files for Plex, chapters, TV4 Play login, proxy, extra arguments.

## How it's built

- The window is [pywebview](https://pywebview.flowrl.com): the system's own web view (WebKit on a
  Mac, Edge WebView2 on Windows) showing the page in `web/index.html`.
- `svtplay_dl_gui.py` runs svtplay-dl, keeps the download queue, and serves the page to the window
  from a private address on this computer (127.0.0.1, a new port each time). It only accepts
  requests from the app's own page.
- `svtdl_core.py` finds svtplay-dl and ffmpeg, builds the command-line arguments, and reads
  svtplay-dl's progress output.
- [PyInstaller](https://pyinstaller.org) packs it all, Python included, into the Mac app and the
  Windows .exe. The recipe is `svtplay-dl-gui.spec`; the GitHub workflow is
  `.github/workflows/build.yml`. Every push makes a new build (the build number goes up by
  itself); change `VERSION` for a new version number.
- Settings and the log file (`app.log`) are in `~/Library/Application Support/svtplay-dl-gui/`
  on a Mac and `%APPDATA%\svtplay-dl-gui\` on Windows.
- `tools/make_icons.py` redraws the icon (a computer with a download arrow, in the Swedish flag's
  blue and yellow) and writes `assets/icon.icns` and `assets/icon.ico`.
- To run it from the code while working on it: `pip install pywebview`, then
  `python3 svtplay_dl_gui.py`. Without pywebview it opens in your browser instead.

`check_mac_setup.command` is a read-only check of Python, svtplay-dl and ffmpeg on a Mac.

## License

MIT, see [LICENSE](LICENSE). svtplay-dl and ffmpeg are separate programs with
their own licenses; this app runs them but doesn't include their code.
