"""Finds Blender and runs scripts in it, invisible and apart from the Blender the user works in."""
import contextlib
import glob
import os
import re
import shutil
import subprocess
import sys
import threading
import time

OLDEST = (5, 2)
PLACES = {"win32": [r"%ProgramFiles%\Blender Foundation\Blender *\blender.exe",
                    r"%LOCALAPPDATA%\Programs\Blender Foundation\Blender *\blender.exe",
                    r"%ProgramFiles(x86)%\Steam\steamapps\common\Blender\blender.exe"],
          "darwin": ["/Applications/Blender*.app/Contents/MacOS/Blender", "~/Applications/Blender*.app/Contents/MacOS/Blender"]}
ELSEWHERE = ["/usr/bin/blender", "/opt/blender*/blender", "/snap/bin/blender", "~/blender*/blender"]
_versions = {}


class NoBlender(Exception):
    pass


def number(text):
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    return tuple(int(x or 0) for x in m.groups()) if m else (0, 0, 0)


def version(exe):
    """(5, 3, 0), asked from the program itself. None if it doesn't start."""
    key = (exe, os.path.getmtime(exe)) if os.path.isfile(exe) else None
    if not key:
        return None
    if key not in _versions:
        try:
            out = subprocess.run([*command(exe), "--version"], capture_output=True, text=True, errors="replace", timeout=60, **hidden()).stdout
        except (OSError, subprocess.TimeoutExpired):
            return None
        if "Blender" not in out:
            return None
        _versions[key] = number(out)
    return _versions[key]


def command(exe):
    return [sys.executable, exe] if exe.endswith(".py") else [exe]  # .py: stand-in for tests


def hidden():
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}


def find(chosen=""):
    """The path from the settings, BLENDER_EXE, the usual places. Raises NoBlender with a solution."""
    if chosen:
        exe = os.path.expanduser(os.path.expandvars(chosen))
        if os.path.isdir(exe):
            exe = next((p for n in ("blender.exe", "blender", "Contents/MacOS/Blender") if os.path.isfile(p := os.path.join(exe, n))), exe)
        candidates = [exe]
    else:
        spots = PLACES.get(sys.platform, ELSEWHERE)
        found = [p for s in spots for p in glob.glob(os.path.expanduser(os.path.expandvars(s)))]
        candidates = [os.environ.get("BLENDER_EXE"), *sorted(found, key=number, reverse=True), shutil.which("blender")]
    tooold = None
    for exe in filter(None, candidates):
        v = version(exe)
        if v and v[:2] >= OLDEST:
            return exe, v
        tooold = tooold or v
    want = "%d.%d" % OLDEST
    if tooold:
        raise NoBlender("Blender %d.%d is too old. Propyard needs %s or newer." % (*tooold[:2], want))
    if chosen:
        raise NoBlender("Blender doesn't start from %s." % chosen)
    raise NoBlender("Blender wasn't found. Install %s or newer from blender.org, or choose where it is." % want)


@contextlib.contextmanager
def slot(folder, places, patience=3600):
    """Waits until fewer than `places` Blender runs are active. Too many at once can crash the graphics driver."""
    os.makedirs(folder, exist_ok=True)
    end = time.monotonic() + patience
    mine = None
    while not mine:
        for i in range(max(1, places)):
            p = os.path.join(folder, "slot-%d" % i)
            try:
                os.close(os.open(p, os.O_CREAT | os.O_EXCL))
                mine = p
                break
            except (FileExistsError, PermissionError):
                with contextlib.suppress(OSError):
                    if time.time() - os.path.getmtime(p) > 30:
                        os.remove(p)
        else:
            if time.monotonic() > end:
                raise TimeoutError("Waited too long for a free Blender run.")
            time.sleep(0.3)
    done = threading.Event()

    def alive():
        while not done.wait(5):
            with contextlib.suppress(OSError):
                os.utime(mine)
    threading.Thread(target=alive, daemon=True).start()
    try:
        yield
    finally:
        done.set()
        with contextlib.suppress(OSError):
            os.remove(mine)


def run(exe, script, args=(), timeout=900, on_line=None):
    """Runs a script in a fresh Blender. Returns (exit code, output). Code None means it took too long."""
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "PROPYARD_PYTHON": sys.executable}
    p = subprocess.Popen([*command(exe), "-b", "--factory-startup", "--python-exit-code", "1", "-P", script, "--", *args], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", **hidden())
    late = threading.Event()

    def stop():
        late.set()
        p.kill()
    clock = threading.Timer(timeout, stop)
    clock.start()
    lines = []
    try:
        for line in p.stdout:
            lines.append(line.rstrip("\n"))
            if on_line:
                on_line(lines[-1])
        p.wait()
    finally:
        clock.cancel()
        if p.poll() is None:
            p.kill()
        p.stdout.close()
    return (None if late.is_set() else p.returncode), lines
