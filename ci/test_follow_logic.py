"""
Checks for following shows that don't need the built app, run on GitHub's Mac and Windows machines
before the build:  python ci/test_follow_logic.py

- each show's own days and times, start and stop dates, and the combined schedule the computer gets
- which shows a scheduled run checks
- connections: a VPN app's commands run around its shows, the country is checked first, a proxy is
  passed to svtplay-dl, and passwords stay out of the log
A fake svtplay-dl stands in for the real one and a fake "where am I" answer stands in for the internet.
"""
import json
import os
import plistlib
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

work = Path(tempfile.mkdtemp(prefix="followtest-"))
os.environ["HOME"] = os.environ["USERPROFILE"] = os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(work)
os.environ["SVTDL_GUI_TEST_SCHEDULER"] = str(work / "scheduler.json")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import svtdl_core as core          # noqa: E402
import svtdl_follow as follow      # noqa: E402
import svtplay_dl_gui as gui       # noqa: E402

failed = []


def check(ok, what):
    print(("OK   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failed.append(what)


today = date.today()
out, out_b = work / "Downloads", work / "Other"
out.mkdir()
out_b.mkdir()

# a fake svtplay-dl: every show has two episodes
args_log = work / "args.txt"
fake = work / "fake_svtplay.py"
fake.write_text(f'''import os, sys
a = sys.argv[1:]
open({str(args_log)!r}, "a").write(repr(a) + "\\n")
if "--version" in a: print("svtplay-dl 4.999 (fake)"); sys.exit(0)
if "-A" in a:
    name = a[-1].rstrip("/").split("/")[-1]
    for n in (1, 2): print(f"INFO: Url: https://www.svtplay.se/video/{{name}}{{n}}/x/{{name}}-avsnitt-{{n}}")
    sys.exit(0)
o = a[a.index("-o") + 1]
p = os.path.join(o, a[-1].rstrip("/").split("/")[-1] + ".mp4")
print("INFO: Outfile: " + p, flush=True)
open(p, "w").write("video")
''')
if core.IS_WINDOWS:
    wrapper = work / "svtplay-dl.cmd"
    wrapper.write_text(f'@"{sys.executable}" "{fake}" %*\r\n')
else:
    wrapper = work / "svtplay-dl"
    wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "$@"\n')
    wrapper.chmod(0o755)
core.settings_path().parent.mkdir(parents=True, exist_ok=True)
core.settings_path().write_text(json.dumps({"svtplay_path": str(wrapper), "output_dir": str(out)}))

# --- schedules -------------------------------------------------------------------------------
follow.follow("https://www.svtplay.se/vanlig", "Usual", "", [])
check(follow.installed() is None, "nothing is scheduled while automatic downloads are off")
check(follow.set_schedule(True, ["07:00"], []).get("ok"), "turned on: every day at 07:00")
follow.follow("https://www.svtplay.se/egen", "Own", "", [], opts={"when": {"days": ["thu", "mon"], "times": ["21:30", "19:00"]},
                                                                  "stop": (today + timedelta(days=30)).isoformat()})
follow.follow("https://www.svtplay.se/slut", "Ended", "", [], opts={"stop": (today - timedelta(days=1)).isoformat(),
                                                                     "when": {"days": ["sun"], "times": ["05:00"]}})
follow.follow("https://www.svtplay.se/senare", "Later", "", [], opts={"start": (today + timedelta(days=3)).isoformat()})
d = follow.load()
want = [("07:00", []), ("19:00", ["mon", "thu"]), ("21:30", ["mon", "thu"])]
check(follow.plan(d) == want, f"combined schedule: {follow.plan(d)}")
check(json.loads((work / "scheduler.json").read_text())["plan"] == [list(x) for x in want], "the computer got that schedule")
check([follow.show_state(s) for s in d["shows"]] == ["active", "active", "ended", "upcoming"], "active / ended / upcoming")
mon = [(w["time"], w["shows"]) for w in follow.week(d) if w["day"] == "mon"]
check(mon == [("07:00", ["https://www.svtplay.se/vanlig", "https://www.svtplay.se/senare"]),
              ("19:00", ["https://www.svtplay.se/egen"]), ("21:30", ["https://www.svtplay.se/egen"])], f"Monday's checks: {mon}")
cal = plistlib.loads(follow.mac_plist(follow.plan(d)))["StartCalendarInterval"]
check({"Hour": 19, "Minute": 0, "Weekday": 1} in cal and {"Hour": 7, "Minute": 0} in cal, "launchd gets every time")
xml = follow.win_task_xml(follow.plan(d))
check(xml.count("<CalendarTrigger>") == 3 and "<Monday />" in xml, "Task Scheduler gets every time")

# which shows a run checks: next Monday at 19:00
nxt = today + timedelta(days=(7 - today.weekday()) or 7)
at = time.mktime((nxt.year, nxt.month, nxt.day, 19, 0, 20, 0, 0, -1))
follow.update(lambda dd: [s.__setitem__("lastChecked", at - 3600) for s in dd["shows"]])
check([s["title"] for s in follow.due_shows(follow.load(), at)] == ["Own"], "Monday 19:00 checks only the show with its own time")
follow.unfollow("https://www.svtplay.se/egen")
check(json.loads((work / "scheduler.json").read_text())["plan"] == [["07:00", []]], "unfollowing takes its times off the schedule")
for u in ("https://www.svtplay.se/vanlig", "https://www.svtplay.se/slut", "https://www.svtplay.se/senare"):
    follow.unfollow(u)

# --- connections -------------------------------------------------------------------------------
flag = work / "vpn-on"
py = f'"{sys.executable}" -c'
se = follow.save_connection({"name": "SE VPN", "kind": "command", "country": "SE",
                             "connect": f'{py} "open(r\'{flag}\', \'w\').write(\'{{cc}}\')"',
                             "disconnect": f'{py} "import os; os.remove(r\'{flag}\')"'})
no = follow.save_connection({"name": "NO VPN", "kind": "command", "country": "NO", "connect": f'{py} "print(1)"'})
px = follow.save_connection({"name": "NO proxy", "kind": "proxy", "country": "NO", "proxy": "socks5://user:secret@no.example:1080"})
check(len({se["id"], no["id"], px["id"]}) == 3, "each connection gets its own id")
real_check_location = gui.check_public_location
gui.check_public_location = lambda proxy="": {"ip": "x", "country": ("SE" if flag.exists() else "NO" if "no.example" in proxy else "US")}
gui.fetch_page_meta = lambda url, timeout=10: {}
real_connect = gui.connect
gui.connect = lambda c, s, say=print, wait=90: real_connect(c, s, say, wait=2)
follow.follow("https://www.svtplay.se/direkt", "Direct", "", [])
follow.follow("https://www.svtplay.se/sverige", "Via SE", "", [], str(out_b), {"via": se["id"]})
follow.follow("https://www.svtplay.se/norge", "Via NO", "", [], opts={"via": no["id"]})
follow.follow("https://www.svtplay.se/proxy", "Via proxy", "", [], opts={"via": px["id"]})
gui.run_scheduled("manual")
run = follow.load()["runs"][-1]
got = sorted({x["show"] for x in run["downloaded"]})
check(got == ["Direct", "Via SE", "Via proxy"], f"downloaded: {got}")
check(len(run["errors"]) == 1 and "Via NO" in run["errors"][0] and "isn't coming out in Norway" in run["errors"][0],
      f"the VPN that didn't reach Norway was skipped: {run['errors']}")
check(sorted(p.name for p in out_b.iterdir()) == ["sverige-avsnitt-1.mp4", "sverige-avsnitt-2.mp4"], "Via SE saved to its own folder")
check(not flag.exists(), "the SE VPN was disconnected afterwards")
args = args_log.read_text()
check("socks5://user:secret@no.example:1080" in args, "the proxy is passed to svtplay-dl")
log = follow.log_path().read_text(encoding="utf-8")
check("secret" not in log and "<hidden>@no.example" in log, "the proxy password isn't in the log")

# --- the warning when quitting -------------------------------------------------------------------
for x in follow.load()["shows"]:
    follow.unfollow(x["url"])
check(follow.warnings()["problems"] == [], "no followed shows: nothing to warn about")
follow.follow("https://www.svtplay.se/varning", "Warned", "", [])
follow.set_schedule(False, ["07:00"], [])
check([p["fix"] for p in follow.warnings()["problems"]] == ["turn_on"], "switched off while following a show: warned")
follow.set_schedule(True, ["07:00"], [])
w = follow.warnings()
check(w["problems"] == [] and w["next"] and w["nextShows"] == ["Warned"], f"switched on: no warning, next check named: {w}")
os.remove(work / "scheduler.json")
check([p["fix"] for p in follow.warnings()["problems"]] == ["repair"], "the computer's schedule went missing: warned")
check(follow.sync() == "" and follow.warnings()["problems"] == [], "fixing it puts the schedule back")
soon = time.localtime(time.time() + 3 * 3600)
manual = follow.save_connection({"name": "My VPN", "kind": "command", "country": "SE"})
follow.follow("https://www.svtplay.se/vpn", "Needs VPN", "", [], opts={
    "via": manual["id"], "when": {"days": [], "times": [time.strftime("%H:%M", soon)]}})
ps = follow.warnings()["problems"]
check([p["fix"] for p in ps] == ["show"] and "My VPN" in ps[0]["text"], f"a VPN you turn on yourself, checked soon: warned ({ps})")
follow.edit_show("https://www.svtplay.se/vpn", {"via": ""})
check(follow.warnings()["problems"] == [], "without the VPN: no warning")

# --- what's new -----------------------------------------------------------------------------------
notes = gui.parse_changelog((Path(__file__).resolve().parents[1] / "CHANGELOG.md").read_text(encoding="utf-8"))
check(bool(notes) and all(n["items"] for n in notes),
      "every version in CHANGELOG.md has notes")
top = (Path(__file__).resolve().parents[1] / "VERSION").read_text().strip()
check(notes[0]["version"] == top, f"CHANGELOG.md starts with this version ({top})")
rels = work / "releases.json"
rels.write_text(json.dumps([{"tag_name": "4.110", "published_at": "2026-12-01T00:00:00Z", "body": "- Fixed [tv4](http://x) login\n* **New** thing"},
                            {"tag_name": "4.100", "body": "- old"}, {"tag_name": "4.90", "body": "- older"}]))
os.environ["SVTDL_GUI_TOOL_RELEASES"] = rels.as_uri()
tn = gui.tool_notes("4.95", "4.110")
check(tn["ok"] and [n["version"] for n in tn["notes"]] == ["4.110", "4.100"] and tn["notes"][0]["items"] == ["Fixed tv4 login", "New thing"],
      f"svtplay-dl notes between the installed and the latest version: {tn}")

# --- where am I? (the location chip and the VPN country check) -----------------------------------
check(gui._geo_parse('{"ip":"1.2.3.4","country":"NO","city":"Oslo","org":"AS9009 M247"}')["country"] == "NO", "ipinfo's answer")
check(gui._geo_parse('{"ip":"1.2.3.4","success":true,"country_code":"NO","connection":{"org":"M247"}}')["org"] == "M247", "ipwho.is's answer")
check(gui._geo_parse("fl=1\nip=1.2.3.4\nloc=NO\nwarp=off")["country"] == "NO", "Cloudflare's answer")
check(gui._geo_parse('{"ipAddress":"1.2.3.4","countryCode":"NO","cityName":"Oslo"}')["city"] == "Oslo", "freeipapi's answer")
check("error" in gui._geo_parse('{"status":429,"error":{"title":"Rate limit exceeded"}}'), "a rate limit is an error")
check("error" in gui._geo_parse('{"error":true,"reason":"RateLimited"}'), "ipapi.co's rate limit is an error")
check("error" in gui._geo_parse("Too Many Requests"), "a plain-text refusal is an error")
limited, trace = work / "limited.json", work / "trace.txt"
limited.write_text('{"status":429,"error":{"title":"Rate limit exceeded"}}')
trace.write_text("ip=185.1.2.3\nloc=NO\n")
gui.GEO_URLS = [limited.as_uri(), (work / "missing.json").as_uri(), trace.as_uri()]
loc = real_check_location()
check(loc.get("country") == "NO", f"a VPN address the first services refuse is still found in Norway: {loc}")

print("\nAll follow checks passed." if not failed else f"\n{len(failed)} checks failed.")
sys.exit(1 if failed else 0)
