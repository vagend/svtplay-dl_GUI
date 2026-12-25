# What's new in svtplay-dl GUI

The app shows the part of this list that's newer than your version before you update.

## 1.5.1 (2026-12-25)
- Fixed "Location unknown" with a VPN on: VPN addresses are often refused by the location service, so the app now asks several services in turn, including Cloudflare's, which has no limit. If the check still fails (for example while the VPN is connecting), it tries again after a few seconds.
- The tooltip on "Location unknown" shows what each service answered.

## 1.5.0 (2026-12-08)
- Quitting warns you when followed shows wouldn't be checked: automatic downloads switched off, the computer's schedule missing or out of date, svtplay-dl not installed, or a VPN you have to turn on yourself. Most of these can be fixed right in the warning.
- Recent links: click the empty link box (or press the down arrow) to pick a link you used before. They're also listed in the History tab of Automatic downloads.
- Before updating the app or svtplay-dl, you see what's new and can update now, later, or skip that version.

## 1.4.1 (2026-12-07)
- Movies download from their own page: no need to press play to get the video's link.

## 1.4.0 (2026-11-30)
- Follow brand-new shows that have no episodes yet.
- Each followed show can have its own download folder, days and times, start and stop dates, and VPN or proxy.
- A week overview of every check, and a History tab with past checks.
- Fixed "No videos found. This mode is not supported anymore" for SVT Play show links.

## 1.3.8 (2026-11-25)
- TV4 Play login in Settings, for shows that need an account.
- Clearer messages when TV4 Play refuses a download.
- Add chapters to downloaded videos (Settings).

## 1.3.7 (2026-11-25)
- Follow shows from TV4 Play, UR Play, NRK and DR, not just SVT Play.

## 1.3.6 (2026-11-20)
- "Get latest" can wait for the next check instead of downloading right away.

## 1.3.5 (2026-11-20)
- The switch is now called Subfolder per series.

## 1.3.4 (2026-11-20)
- Folder per show is a switch at the bottom of the window.

## 1.3.3 (2026-11-20)
- Get latest now: download a followed show's newest episode right away.

## 1.3.2 (2026-11-20)
- Followed shows each get their own download folder.

## 1.3.1 (2026-11-20)
- Scheduled downloads survive a restart in the middle of a download.

## 1.3.0 (2026-11-20)
- Automatic downloads: follow a show and get new episodes on a schedule.

## 1.2.4 (2026-11-16)
- Download no longer waits for the quality check.

## 1.2.3 (2026-11-16)
- A button for replacing a hand-installed svtplay-dl.

## 1.2.2 (2026-11-16)
- Windows installer.

## 1.2.1 (2026-11-16)
- Fixed updating the app on Windows.

## 1.2.0 (2026-11-16)
- Update replaces a hand-installed svtplay-dl with one from winget or Homebrew.
