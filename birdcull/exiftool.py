"""One shared, persistent ExifTool process for reading and writing metadata.

ExifTool (Phil Harvey, https://exiftool.org) runs in -stay_open mode, so each
call costs a few milliseconds instead of a process start. BirdCull uses it to
read RAW orientation, capture time, GPS and camera AF points, and to write
star ratings.

Where the executable is looked for, in order:
  1. BIRDCULL_EXIFTOOL (full path to the executable)
  2. <BirdCull>/exiftool/ next to the birdcull package: the packaged app's
     _internal/exiftool/ (macOS: BirdCull.app/Contents/Resources/exiftool/),
     or exiftool/ in a source checkout (filled by `python -m birdcull setup`):
     exiftool.exe on Windows, the Perl script exiftool + lib/ elsewhere
  3. exiftool on PATH

The Perl script runs through the system's Perl (macOS ships /usr/bin/perl).

With -stay_open the process keeps waiting on its stdin even after BirdCull is
gone, so it is closed at exit (atexit) and, on Windows, also tied to BirdCull's
lifetime with a job object (a crash, os._exit or Task Manager ending BirdCull
ends it too): command-line runs and test scripts once left 28 of them behind.
"""
import atexit
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

BUNDLED_DIR = Path(__file__).resolve().parent.parent / "exiftool"

_EXE = None
_SHARED = None
_JOB = None
_CREATE_LOCK = threading.Lock()
_AT_EXIT = False


def find():
    """Path of the ExifTool executable, or None."""
    env = os.environ.get("BIRDCULL_EXIFTOOL")
    if env and Path(env).is_file():
        return env
    for name in ("exiftool.exe", "exiftool"):
        p = BUNDLED_DIR / name
        if p.is_file():
            return str(p)
    return shutil.which("exiftool")


def command(exe):
    """The argv prefix that runs exe: a Perl script goes through perl, so it runs even when it lost its
    executable bit (copied from a zip, a DMG) and when the GUI app's PATH is the bare system one."""
    if os.name != "nt" and not str(exe).lower().endswith(".exe"):
        try:
            with open(exe, "rb") as f:
                first = f.readline(200)
        except OSError:
            first = b""
        if first.startswith(b"#!") and b"perl" in first:
            return [shutil.which("perl") or "/usr/bin/perl", str(exe)]
    return [str(exe)]


def _end_with_us(proc):
    """Windows: put proc in a job that kills it when this process ends, however it ends. Best effort."""
    global _JOB
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        if _JOB is None:
            class Basic(ctypes.Structure):  # JOBOBJECT_BASIC_LIMIT_INFORMATION
                _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                            ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                            ("SchedulingClass", wintypes.DWORD)]

            class Extended(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
                _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", ctypes.c_uint64 * 6),
                            ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                            ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]
            job = k32.CreateJobObjectW(None, None)
            info = Extended()
            info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            # 9 = JobObjectExtendedLimitInformation; the handle stays open until this process ends
            if not job or not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
                return
            _JOB = job
        k32.AssignProcessToJobObject(_JOB, int(proc._handle))
    except Exception:
        pass


class ExifTool:
    """A -stay_open ExifTool process; calls are serialised with a lock."""

    def __init__(self, exe):
        self.exe = exe
        self.lock = threading.Lock()
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        # cwd is ExifTool's own folder: callers must pass absolute paths
        self.proc = subprocess.Popen(
            command(exe) + ["-stay_open", "True", "-@", "-", "-common_args", "-charset", "filename=utf8"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=str(Path(exe).parent), creationflags=flags)
        _end_with_us(self.proc)

    def run(self, args):
        """Run one command (a list of arguments); returns its stdout as bytes."""
        with self.lock:
            payload = "\n".join(args) + "\n-execute\n"
            self.proc.stdin.write(payload.encode("utf-8"))
            self.proc.stdin.flush()
            out = b""
            while not out.rstrip().endswith(b"{ready}"):
                line = self.proc.stdout.readline()
                if not line:
                    break
                out += line
            return out.rstrip()[: -len(b"{ready}")]

    def read(self, file_path, args=None):
        """{tag: value} for one file (ExifTool -json), or None when the file is missing or unreadable."""
        if not os.path.exists(file_path):
            return None
        out = self.run(["-json"] + list(args or []) + [os.path.abspath(file_path)])
        try:
            data = json.loads(out.decode("utf-8", "replace") or "[]")
        except json.JSONDecodeError:
            return None
        return data[0] if data else None

    def close(self):
        try:
            self.proc.stdin.write(b"-stay_open\nFalse\n")
            self.proc.stdin.flush()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def available():
    return (_EXE or find()) is not None


def use(path):
    """Use this executable instead of the one find() picks (None: back to find())."""
    global _EXE
    _EXE = str(path) if path else None


def shared():
    """The one shared ExifTool process, started on first use (several threads may ask at once)."""
    global _SHARED, _AT_EXIT
    with _CREATE_LOCK:
        if _SHARED is None:
            exe = _EXE or find()
            if not exe:
                raise FileNotFoundError("exiftool not found")
            _SHARED = ExifTool(exe)
            if not _AT_EXIT:  # a normal exit closes it politely (e.g. the command line after apply / undo)
                atexit.register(close)
                _AT_EXIT = True
        return _SHARED


def close():
    """Stop the shared process (the next shared() starts a new one)."""
    global _SHARED
    with _CREATE_LOCK:
        if _SHARED is not None:
            _SHARED.close()
            _SHARED = None
