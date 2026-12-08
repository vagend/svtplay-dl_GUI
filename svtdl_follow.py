"""
Followed shows and the scheduled check for new episodes.

- follows.json (next to settings.json) holds the followed shows, the episodes already seen,
  the schedule and the last few runs.
- The schedule is the computer's own: a launchd job on a Mac, a Task Scheduler task on Windows.
  At the chosen time it starts this app with --run-scheduled. That run has no window: it looks for
  new episodes, downloads them, writes down what it did and quits. Nothing stays running.
"""

from __future__ import annotations

import json
import os
import plistlib
import secrets
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path
from typing import Callable, Optional
from xml.sax.saxutils import escape

import svtdl_core as core

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MAC_LABEL = "se.vagend.svtplay-dl-gui.new-episodes"
WIN_TASK = "svtplay-dl GUI new episodes"
MAX_PER_SHOW = 10        # new episodes downloaded per show in one run (the rest come next time)
GIVE_UP_AFTER = 5        # an episode that fails this many runs in a row is skipped from then on


# --------------------------------------------------------------------------
# The file
# --------------------------------------------------------------------------

def data_dir() -> Path:
    return core.settings_path().parent


def follows_path() -> Path:
    return data_dir() / "follows.json"


def log_path() -> Path:
    return data_dir() / "scheduled.log"


def _empty() -> dict:
    return {"shows": [], "schedule": {"enabled": False, "time": "07:00", "times": ["07:00"], "days": []},
            "runs": [], "connections": []}


def load() -> dict:
    d = _empty()
    try:
        raw = json.loads(follows_path().read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            d.update({k: raw[k] for k in d if k in raw})
    except (OSError, ValueError):
        pass
    return d


class _FileLock:
    """A lock between this app's window and a scheduled run, which are separate programs."""

    def __init__(self, path: Path):
        self.path = path

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(100):
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > 20:   # left behind by a crash
                        self.path.unlink()
                        continue
                except OSError:
                    pass
                time.sleep(0.05)
        return self   # waited 5 s: go ahead anyway rather than hang

    def __exit__(self, *exc):
        try:
            self.path.unlink()
        except OSError:
            pass


def update(fn: Callable[[dict], None]) -> dict:
    """Read the file, let fn change it, write it back (atomically, under a lock)."""
    with _FileLock(data_dir() / "follows.lock"):
        d = load()
        fn(d)
        p = follows_path()
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        os.replace(tmp, p)
        return d


def find_show(d: dict, url: str) -> Optional[dict]:
    for s in d["shows"]:
        if s.get("url") == url:
            return s
    return None


SHOW_OPTS = ("folder", "when", "start", "stop", "via")


def clean_opts(opts: dict) -> dict:
    """A followed show's own settings, checked: folder, when (None = the usual schedule, else
    {"days", "times"}), start / stop ("YYYY-MM-DD" or "" = from now / forever) and via (a connection id or "")."""
    out: dict = {}
    if "folder" in opts:
        out["folder"] = str(opts.get("folder") or "").strip()
    if "when" in opts:
        w = opts.get("when")
        if isinstance(w, dict) and norm_times(w.get("times")):
            out["when"] = {"days": norm_days(w.get("days")), "times": norm_times(w.get("times"))}
        else:
            out["when"] = None
    for k in ("start", "stop"):
        if k in opts:
            out[k] = _iso_day(opts.get(k))
    if out.get("start") and out.get("stop") and out["stop"] < out["start"]:
        out["start"], out["stop"] = out["stop"], out["start"]
    if "via" in opts:
        out["via"] = str(opts.get("via") or "")
    return out


def follow(url: str, title: str, thumb: str, episode_urls: list, folder: str = "", opts: Optional[dict] = None) -> str:
    """Follow a show (or update it). Returns an error about the computer's schedule, or ''."""
    opts = clean_opts({"folder": folder, **(opts or {})})

    def fn(d):
        s = find_show(d, url)
        if s is None:
            s = {"url": url, "title": title, "thumb": thumb, "seen": [], "added": time.time(),
                 "lastChecked": 0, "lastNew": 0, "failures": {}, "folder": "", "when": None,
                 "start": "", "stop": "", "via": ""}
            d["shows"].append(s)
        s["title"] = title or s.get("title") or url
        s["thumb"] = thumb or s.get("thumb", "")
        s["seen"] = sorted(set(s.get("seen", [])) | set(episode_urls))
        s.update({k: v for k, v in opts.items() if k != "folder" or v})
    update(fn)
    return sync()


def edit_show(url: str, opts: dict) -> dict:
    opts = clean_opts(opts)
    found = []

    def fn(d):
        s = find_show(d, url)
        if s is not None:
            s.update(opts)
            found.append(s)
    update(fn)
    if not found:
        return {"ok": False, "message": "That show isn't followed any more."}
    err = sync()
    return {"ok": True, "message": err} if err else {"ok": True}


def set_folder(url: str, folder: str) -> None:
    def fn(d):
        s = find_show(d, url)
        if s is not None:
            s["folder"] = folder
    update(fn)


def unfollow(url: str) -> None:
    update(lambda d: d.__setitem__("shows", [s for s in d["shows"] if s.get("url") != url]))
    sync()


# --------------------------------------------------------------------------
# When each show is checked
# --------------------------------------------------------------------------

def _iso_day(v) -> str:
    try:
        return date.fromisoformat(str(v or "")[:10]).isoformat()
    except ValueError:
        return ""


def norm_days(days) -> list:
    """[] means every day."""
    days = [x for x in DAYS if x in (days or [])]
    return [] if len(days) == 7 else days


def norm_times(times) -> list:
    out = set()
    for t in times or []:
        try:
            h, m = (int(x) for x in str(t).split(":")[:2])
        except ValueError:
            continue
        if 0 <= h < 24 and 0 <= m < 60:
            out.add(f"{h:02d}:{m:02d}")
    return sorted(out)


def usual(d: dict) -> dict:
    """The usual schedule: {"enabled", "days", "times"} (older files had one "time")."""
    sc = d.get("schedule") or {}
    times = norm_times(sc.get("times")) or norm_times([sc.get("time", "07:00")]) or ["07:00"]
    return {"enabled": bool(sc.get("enabled")), "days": norm_days(sc.get("days")), "times": times}


def show_when(show: dict, d: dict) -> dict:
    w = show.get("when")
    if isinstance(w, dict) and norm_times(w.get("times")):
        return {"days": norm_days(w.get("days")), "times": norm_times(w.get("times")), "own": True}
    u = usual(d)
    return {"days": u["days"], "times": u["times"], "own": False}


def show_state(show: dict, today: Optional[date] = None) -> str:
    """'active', 'upcoming' (its start date is ahead) or 'ended' (its stop date has passed)."""
    t = (today or date.today()).isoformat()
    if show.get("stop") and t > show["stop"]:
        return "ended"
    if show.get("start") and t < show["start"]:
        return "upcoming"
    return "active"


def _last_slot(days: list, times: list, now: float, back: int = 8) -> float:
    """The latest moment at or before now that falls on these days and times (0 if none)."""
    lt = time.localtime(now)
    today = date(lt.tm_year, lt.tm_mon, lt.tm_mday)
    for back_days in range(back + 1):
        day = date.fromordinal(today.toordinal() - back_days)
        if days and DAYS[day.weekday()] not in days:
            continue
        for t in sorted(times, reverse=True):
            h, m = _parse_time(t)
            ts = time.mktime((day.year, day.month, day.day, h, m, 0, 0, 0, -1))
            if ts <= now:
                return ts
    return 0.0


def plan(d: dict) -> list:
    """What the computer's scheduler should start the app for: [(time, days)], one per time of day,
    days [] = every day. Shows that have ended are left out; with no shows, the usual schedule."""
    u = usual(d)
    by_time: dict = {}
    shows = [s for s in d.get("shows") or [] if show_state(s) != "ended"]
    whens = [show_when(s, d) for s in shows] or [dict(u, own=False)]
    for w in whens:
        for t in w["times"]:
            cur = by_time.setdefault(t, set())
            cur |= set(w["days"] or DAYS)
    return [(t, [x for x in DAYS if x in by_time[t]] if len(by_time[t]) < 7 else []) for t in sorted(by_time)]


def week(d: dict) -> list:
    """Every check in a week, for the overview: [{"day", "time", "shows": [title…]}], Monday first."""
    out = []
    for i, day in enumerate(DAYS):
        slots: dict = {}
        for s in d.get("shows") or []:
            if show_state(s) == "ended":
                continue
            w = show_when(s, d)
            if w["days"] and day not in w["days"]:
                continue
            for t in w["times"]:
                slots.setdefault(t, []).append(s.get("url"))
        out += [{"day": day, "time": t, "shows": slots[t]} for t in sorted(slots)]
    return out


def due_shows(d: dict, now: Optional[float] = None) -> list:
    """The shows a scheduled run should check: each one whose own check time has come since it was
    last checked, and every show that has the check time that (most probably) started this run."""
    now = now or time.time()
    lt = time.localtime(now)
    today = date(lt.tm_year, lt.tm_mon, lt.tm_mday)
    act = [s for s in d.get("shows") or [] if show_state(s, today) == "active"]
    last = {id(s): _last_slot(show_when(s, d)["days"], show_when(s, d)["times"], now) for s in act}
    fired = max(last.values(), default=0)
    return [s for s in act if last[id(s)] and (last[id(s)] == fired
                                                or last[id(s)] > max(s.get("lastChecked") or 0, s.get("added") or 0))]


def next_check(d: dict, now: Optional[float] = None) -> float:
    """When the next check starts (0 if there is none)."""
    return _next_slot(plan(d), now)


def _next_slot(the_plan: list, now: Optional[float] = None) -> float:
    now = now or time.time()
    best = 0.0
    for t, days in the_plan:
        h, m = _parse_time(t)
        lt = time.localtime(now)
        for ahead in range(8):
            day = date.fromordinal(date(lt.tm_year, lt.tm_mon, lt.tm_mday).toordinal() + ahead)
            if days and DAYS[day.weekday()] not in days:
                continue
            ts = time.mktime((day.year, day.month, day.day, h, m, 0, 0, 0, -1))
            if ts > now:
                best = ts if not best else min(best, ts)
                break
    return best


# --------------------------------------------------------------------------
# Connections: a VPN app or a proxy to check some shows through
# --------------------------------------------------------------------------

def clean_connection(c: dict) -> dict:
    cid = str(c.get("id") or "") or "c" + secrets.token_hex(5)
    kind = "proxy" if c.get("kind") == "proxy" else "command"
    cc = str(c.get("country") or "").strip().upper()[:2]
    return {"id": cid, "name": str(c.get("name") or "").strip()[:60] or "Connection", "kind": kind,
            "country": cc if len(cc) == 2 and cc.isalpha() else "",
            "proxy": str(c.get("proxy") or "").strip() if kind == "proxy" else "",
            "connect": str(c.get("connect") or "").strip() if kind == "command" else "",
            "disconnect": str(c.get("disconnect") or "").strip() if kind == "command" else ""}


def save_connection(c: dict) -> dict:
    c = clean_connection(c)

    def fn(d):
        conns = d.setdefault("connections", [])
        for i, x in enumerate(conns):
            if x.get("id") == c["id"]:
                conns[i] = c
                return
        conns.append(c)
    update(fn)
    return c


def delete_connection(cid: str) -> None:
    def fn(d):
        d["connections"] = [x for x in d.get("connections") or [] if x.get("id") != cid]
        for s in d["shows"]:
            if s.get("via") == cid:
                s["via"] = ""
    update(fn)


def find_connection(d: dict, cid: str) -> Optional[dict]:
    for c in d.get("connections") or []:
        if c.get("id") == cid:
            return c
    return None


# --------------------------------------------------------------------------
# One run at a time
# --------------------------------------------------------------------------

def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if core.IS_WINDOWS:
        import ctypes
        k32 = ctypes.WinDLL("kernel32")
        h = k32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return code.value == 259                   # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def boot_time() -> float:
    """When the computer last started (0 if unknown)."""
    try:
        if core.IS_WINDOWS:
            import ctypes
            k32 = ctypes.WinDLL("kernel32")
            k32.GetTickCount64.restype = ctypes.c_ulonglong
            return time.time() - k32.GetTickCount64() / 1000.0
        if core.IS_MAC:
            import re
            out = subprocess.run(["sysctl", "-n", "kern.boottime"], capture_output=True, text=True, timeout=5).stdout
            m = re.search(r"sec\s*=\s*(\d+)", out)
            return float(m.group(1)) if m else 0.0
        with open("/proc/stat") as f:
            for line in f:
                if line.startswith("btime "):
                    return float(line.split()[1])
    except Exception:  # noqa: BLE001
        pass
    return 0.0


def run_lock_path() -> Path:
    return data_dir() / "scheduled-run.json"


def running() -> Optional[dict]:
    """The run in progress, if any: {"pid", "start", "trigger", "now"}."""
    try:
        info = json.loads(run_lock_path().read_text(encoding="utf-8"))
        start = float(info.get("start", 0))
        # A run from before the computer restarted is over, even if a new program got the same number.
        if start > boot_time() and _pid_alive(int(info.get("pid", 0))) and time.time() - start < 12 * 3600:
            return info
    except (OSError, ValueError, TypeError):
        pass
    return None


def take_run_lock(trigger: str) -> bool:
    with _FileLock(data_dir() / "follows.lock"):
        if running():
            return False
        run_lock_path().write_text(json.dumps({"pid": os.getpid(), "start": time.time(),
                                               "trigger": trigger, "now": ""}), encoding="utf-8")
        return True


def set_run_status(text: str) -> None:
    try:
        info = json.loads(run_lock_path().read_text(encoding="utf-8"))
        if info.get("pid") == os.getpid():
            info["now"] = text
            run_lock_path().write_text(json.dumps(info), encoding="utf-8")
    except (OSError, ValueError):
        pass


def drop_run_lock() -> None:
    try:
        if json.loads(run_lock_path().read_text(encoding="utf-8")).get("pid") == os.getpid():
            run_lock_path().unlink()
    except (OSError, ValueError):
        pass


# --------------------------------------------------------------------------
# The computer's scheduler
# --------------------------------------------------------------------------

def program_args() -> list[str]:
    """How the scheduler starts this app for a run."""
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).resolve()), "--run-scheduled"]
    main = Path(__file__).resolve().with_name("svtplay_dl_gui.py")
    return [str(Path(sys.executable).resolve()), str(main), "--run-scheduled"]


def location_problem() -> str:
    """A reason the app can't be scheduled from where it is, or ''."""
    exe = program_args()[0]
    if core.IS_MAC and "/AppTranslocation/" in exe:
        return ("macOS is running this copy from a temporary place. Move svtplay-dl GUI to your "
                "Applications folder, open it from there, and set the schedule again.")
    if core.IS_MAC and ("/Volumes/" in exe and "/Applications/" not in exe):
        return "Open svtplay-dl GUI from your Applications folder (not from the disk image) first."
    return ""


def _parse_time(t: str) -> tuple[int, int]:
    try:
        h, m = (int(x) for x in str(t).split(":")[:2])
        if 0 <= h < 24 and 0 <= m < 60:
            return h, m
    except ValueError:
        pass
    return 7, 0


def _run(cmd: list[str], timeout: float = 30) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env=core.clean_env(), **core._popen_flags())
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return -1, str(e)


# ----- Mac: a launchd job in ~/Library/LaunchAgents --------------------------------------

def mac_plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{MAC_LABEL}.plist"


def mac_plist(the_plan: list) -> bytes:
    when = []
    for t, days in the_plan:
        h, m = _parse_time(t)
        if days and len(days) < 7:   # launchd: 0 = Sunday … 6 = Saturday
            when += [{"Weekday": (DAYS.index(d) + 1) % 7, "Hour": h, "Minute": m} for d in days]
        else:
            when.append({"Hour": h, "Minute": m})
    if len(when) == 1:
        when = when[0]
    return plistlib.dumps({
        "Label": MAC_LABEL,
        "ProgramArguments": program_args(),
        "StartCalendarInterval": when,     # missed while asleep: runs when the Mac wakes up
        "RunAtLoad": False,
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"},
        "StandardOutPath": "/dev/null",
        "StandardErrorPath": "/dev/null",
    })


def _mac_domain() -> str:
    return f"gui/{os.getuid()}"


def _mac_install(the_plan: list) -> str:
    p = mac_plist_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    _run(["launchctl", "bootout", f"{_mac_domain()}/{MAC_LABEL}"])
    p.write_bytes(mac_plist(the_plan))
    rc, out = _run(["launchctl", "bootstrap", _mac_domain(), str(p)])
    if rc != 0:
        # an older macOS, or a job with the same name still being unloaded: try the old way once
        rc2, out2 = _run(["launchctl", "load", "-w", str(p)])
        if rc2 != 0:
            return f"macOS didn't accept the schedule: {out or out2}"
    return ""


def _mac_remove() -> str:
    _run(["launchctl", "bootout", f"{_mac_domain()}/{MAC_LABEL}"])
    try:
        mac_plist_path().unlink()
    except FileNotFoundError:
        pass
    except OSError as e:
        return f"Couldn't remove {mac_plist_path()}: {e}"
    return ""


def _mac_installed() -> Optional[list]:
    """The program the installed job starts, or None when there is no job."""
    try:
        d = plistlib.loads(mac_plist_path().read_bytes())
        return list(d.get("ProgramArguments") or [])
    except (OSError, ValueError, plistlib.InvalidFileException):
        return None


# ----- Windows: a Task Scheduler task for the current user --------------------------------

def win_task_xml(the_plan: list) -> str:
    names = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday",
             "fri": "Friday", "sat": "Saturday", "sun": "Sunday"}
    triggers = []
    for t, days in the_plan:
        h, m = _parse_time(t)
        start = f"{date.today().isoformat()}T{h:02d}:{m:02d}:00"   # no time zone = this computer's local time
        if days and len(days) < 7:
            when = ("<ScheduleByWeek><DaysOfWeek>" + "".join(f"<{names[d]} />" for d in days)
                    + "</DaysOfWeek><WeeksInterval>1</WeeksInterval></ScheduleByWeek>")
        else:
            when = "<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>"
        triggers.append(f"""    <CalendarTrigger>
      <StartBoundary>{start}</StartBoundary>
      <Enabled>true</Enabled>
      {when}
    </CalendarTrigger>""")
    user = os.environ.get("USERNAME", "")
    dom = os.environ.get("USERDOMAIN", "")
    user_id = f"{dom}\\{user}" if dom and user else user
    exe, *args = program_args()
    arg_text = " ".join(f'"{a}"' if " " in a else a for a in args)
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Author>svtplay-dl GUI</Author>
    <Description>Downloads new episodes of the shows followed in svtplay-dl GUI, then quits. Turn it off in the app (Automatic downloads).</Description>
  </RegistrationInfo>
  <Triggers>
{chr(10).join(triggers)}
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{escape(user_id)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT8H</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(exe)}</Command>
      <Arguments>{escape(arg_text)}</Arguments>
    </Exec>
  </Actions>
</Task>
"""


def _win_install(the_plan: list) -> str:
    fd, name = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        Path(name).write_text(win_task_xml(the_plan), encoding="utf-16")   # with the BOM schtasks expects
        rc, out = _run(["schtasks", "/Create", "/TN", WIN_TASK, "/XML", name, "/F"])
    finally:
        try:
            os.unlink(name)
        except OSError:
            pass
    return "" if rc == 0 else f"Windows didn't accept the schedule: {out}"


def _win_remove() -> str:
    rc, out = _run(["schtasks", "/Delete", "/TN", WIN_TASK, "/F"])
    if rc != 0 and _win_installed() is not None:
        return f"Couldn't remove the scheduled task: {out}"
    return ""


def _win_installed() -> Optional[list]:
    rc, out = _run(["schtasks", "/Query", "/TN", WIN_TASK, "/XML"])
    if rc != 0:
        return None
    import re
    cmd = re.search(r"<Command>(.*?)</Command>", out, re.S)
    from xml.sax.saxutils import unescape
    return [unescape(cmd.group(1)).strip()] if cmd else []


# ----- either ---------------------------------------------------------------------------

TEST_SCHEDULER = os.environ.get("SVTDL_GUI_TEST_SCHEDULER", "")   # tests: a file stands in for the real scheduler


def supported() -> bool:
    return core.IS_MAC or core.IS_WINDOWS or bool(TEST_SCHEDULER)


def install(the_plan: list) -> str:
    """Create or replace the computer's schedule. Returns an error message or ''."""
    problem = location_problem()
    if problem:
        return problem
    if not the_plan:
        return remove()
    if TEST_SCHEDULER:
        Path(TEST_SCHEDULER).write_text(json.dumps({"program": program_args(), "plan": the_plan}))
        return ""
    if core.IS_MAC:
        return _mac_install(the_plan)
    if core.IS_WINDOWS:
        return _win_install(the_plan)
    return "Scheduled downloads work on Mac and Windows."


def installed_plan() -> Optional[list]:
    """The plan the computer's scheduler has now, as far as it can be read back (tests and Mac)."""
    try:
        if TEST_SCHEDULER:
            return [tuple(x) for x in json.loads(Path(TEST_SCHEDULER).read_text())["plan"]]
        if core.IS_MAC:
            return [tuple(x) for x in json.loads(mac_plan_path().read_text())]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def mac_plan_path() -> Path:
    return data_dir() / "schedule-plan.json"


def sync() -> str:
    """Make the computer's scheduler match the follows file. Returns an error message or ''."""
    d = load()
    if not usual(d)["enabled"]:
        return remove() if installed() is not None else ""
    the_plan = plan(d)
    err = install(the_plan)
    if not err:
        try:
            mac_plan_path().write_text(json.dumps(the_plan), encoding="utf-8")
        except OSError:
            pass
    return err


def remove() -> str:
    if TEST_SCHEDULER:
        Path(TEST_SCHEDULER).unlink(missing_ok=True)
        return ""
    if core.IS_MAC:
        return _mac_remove()
    if core.IS_WINDOWS:
        return _win_remove()
    return ""


def installed() -> Optional[list]:
    if TEST_SCHEDULER:
        try:
            return json.loads(Path(TEST_SCHEDULER).read_text())["program"]
        except (OSError, ValueError, KeyError):
            return None
    if core.IS_MAC:
        return _mac_installed()
    if core.IS_WINDOWS:
        return _win_installed()
    return None


def repair() -> None:
    """Called when the window opens: if the schedule is on but points at an old copy of the app
    (it was moved, or this is a newer install somewhere else), or a show's dates changed what it
    should be, set it up again."""
    d = load()
    if not usual(d)["enabled"] or location_problem():
        return
    have = installed()
    if have is None or not have or have[0] != program_args()[0] or installed_plan() not in (None, plan(d)):
        sync()


def set_schedule(enabled: bool, at, days: list) -> dict:
    """The usual schedule: on/off, its times ("HH:MM" or a list of them) and days ([] = every day)."""
    times = norm_times(at if isinstance(at, list) else [at]) or ["07:00"]
    sched = {"enabled": bool(enabled), "time": times[0], "times": times, "days": norm_days(days)}
    old = load().get("schedule")
    update(lambda d: d.__setitem__("schedule", sched))
    err = sync()
    if err:
        update(lambda d: d.__setitem__("schedule", old or _empty()["schedule"]))
        return {"ok": False, "message": err}
    return {"ok": True}


def notify(title: str, text: str) -> None:
    """A notification after a scheduled run (Mac only; Windows shows the result in the app)."""
    if not core.IS_MAC:
        return
    q = lambda s: '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
    _run(["osascript", "-e", f"display notification {q(text)} with title {q(title)}"], timeout=10)


def warnings(now: Optional[float] = None) -> dict:
    """Why followed shows wouldn't be checked once the app is closed, for the question when quitting.
    {"problems": [{"fix": "turn_on"|"repair"|"show"|"", "title", "text", "url"?}], "next": ts, "nextShows": [title…]}"""
    now = now or time.time()
    d = load()
    out: list = []
    live = [s for s in d["shows"] if show_state(s) != "ended"]
    if not live:
        return {"problems": [], "next": 0, "nextShows": []}
    u = usual(d)
    n = len(live)
    if not u["enabled"]:
        out.append({"fix": "turn_on", "title": "Automatic downloads are switched off",
                    "text": f"You follow {n} show{'s' if n != 1 else ''}, but nothing checks for new episodes."})
        return {"problems": out, "next": 0, "nextShows": []}
    prob = location_problem()
    if prob:
        out.append({"fix": "", "title": "The computer can't start the app from where it is", "text": prob})
    elif supported():
        have = installed()
        if not have:
            out.append({"fix": "repair", "title": "The computer's schedule is missing",
                        "text": "Automatic downloads are on, but the computer has no scheduled checks, so none would run."})
        elif have[0] != program_args()[0]:
            out.append({"fix": "repair", "title": "The schedule starts another copy of the app",
                        "text": f"It points at {have[0]}, not this one."})
        elif installed_plan() not in (None, plan(d)):
            out.append({"fix": "repair", "title": "The computer's schedule is out of date",
                        "text": "Some shows' days or times changed since it was set up."})
    conns = {c["id"]: c for c in d.get("connections") or []}
    for s in live:
        c = conns.get(s.get("via") or "")
        if not c or c.get("kind") != "command" or c.get("connect"):
            continue
        w = show_when(s, d)
        nxt = _next_slot([(t, w["days"]) for t in w["times"]], now)
        if not nxt or nxt - now > 24 * 3600:   # only the checks coming up soon
            continue
        if show_state(s, date.fromtimestamp(nxt)) != "active":
            continue
        when = time.strftime("%a %H:%M", time.localtime(nxt))
        out.append({"fix": "show", "url": s.get("url"),
                    "title": f"{s.get('title') or s.get('url')}: its VPN is one you turn on yourself",
                    "text": f"Turn on {c.get('name') or 'the VPN'} before {when}, or that check is skipped."})
    nxt = next_check(d, now)
    names = []
    if nxt:
        lt = time.localtime(nxt)
        day, hm = DAYS[lt.tm_wday], time.strftime("%H:%M", lt)
        titles = {x.get("url"): x.get("title") or x.get("url") for x in d["shows"]}
        for w in week(d):
            if w["day"] == day and w["time"] == hm:
                names = [titles.get(x, x) for x in w["shows"]]
    return {"problems": out, "next": nxt, "nextShows": names}
