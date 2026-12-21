"""Single-instance enforcement for BetterIt.

Strategy
--------
A named Windows mutex (``Global\\BetterIt_SingleInstance_Mutex``) is the
authoritative "an instance is running" signal.  The mutex name is identical
whether the app was launched as ``python run.py`` or as the built
``BetterIt.exe``, so dev and packaged launches dedupe against each other.

When the mutex already exists, the new launch finds every process belonging
to the old instance and terminates it (WM_CLOSE first, then
TerminateProcess) before taking over:

* the PID recorded in ``%LOCALAPPDATA%\\BetterIt\\betterit.pid``
  (verified by image name + creation time so a recycled PID can never get
  an unrelated process killed), and
* every running ``BetterIt.exe`` process that is not the new instance
  itself or one of its ancestors (PyInstaller's onefile launcher runs as a
  parent ``BetterIt.exe`` next to the real child process).

Last-error handling uses ``ctypes.WinDLL(..., use_last_error=True)`` as the
ctypes documentation requires; calling ``kernel32.GetLastError()`` directly
after a ctypes call is unreliable and made duplicate detection miss.

Usage (call once, as early as possible in the entry point)::

    from aiwriter.single_instance import ensure_single_instance
    ensure_single_instance()
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import time
import ctypes.wintypes as wintypes

# The mutex name is stable across py / exe launches.
_MUTEX_NAME = "Global\\BetterIt_SingleInstance_Mutex"
_MUTEX_NAME_FALLBACK = "Local\\BetterIt_SingleInstance_Mutex"

_ERROR_ALREADY_EXISTS = 183

_PROCESS_TERMINATE = 0x0001
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_SYNCHRONIZE = 0x00100000
_OPEN_RIGHTS = _PROCESS_TERMINATE | _PROCESS_QUERY_LIMITED_INFORMATION | _SYNCHRONIZE

_TH32CS_SNAPPROCESS = 0x00000002

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)

# --- WinAPI prototypes (explicit, so 64-bit handles survive ctypes) ----------

_kernel32.CreateMutexW.restype = ctypes.c_void_p
_kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]

_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

_kernel32.ReleaseMutex.restype = wintypes.BOOL
_kernel32.ReleaseMutex.argtypes = [ctypes.c_void_p]

_kernel32.OpenProcess.restype = ctypes.c_void_p
_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]

_kernel32.WaitForSingleObject.restype = wintypes.DWORD
_kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]

_kernel32.TerminateProcess.restype = wintypes.BOOL
_kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, wintypes.UINT]

_kernel32.GetCurrentProcess.restype = ctypes.c_void_p
_kernel32.GetCurrentProcess.argtypes = []

_kernel32.GetProcessTimes.restype = wintypes.BOOL
_kernel32.GetProcessTimes.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(wintypes.FILETIME),
    ctypes.POINTER(wintypes.FILETIME),
    ctypes.POINTER(wintypes.FILETIME),
    ctypes.POINTER(wintypes.FILETIME),
]

_kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
_kernel32.QueryFullProcessImageNameW.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]

_kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
_kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


_kernel32.Process32FirstW.restype = wintypes.BOOL
_kernel32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PROCESSENTRY32W)]
_kernel32.Process32NextW.restype = wintypes.BOOL
_kernel32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PROCESSENTRY32W)]

_user32.MessageBoxW.restype = wintypes.INT
_user32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]


# --- PID file ---------------------------------------------------------------

def _pid_path() -> str:
    base = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
    folder = os.path.join(base, "BetterIt")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "betterit.pid")


def _read_pid_record() -> tuple[int | None, int | None]:
    """Return (pid, creation_filetime) stored by the previous instance.

    Understands both the new JSON format and the legacy plain-PID format.
    """
    try:
        with open(_pid_path(), encoding="utf-8") as f:
            raw = f.read().strip()
    except OSError:
        return None, None
    try:
        data = json.loads(raw)
        pid = int(data["pid"])
        start = data.get("start")
        return pid, (int(start) if start is not None else None)
    except (ValueError, KeyError, TypeError):
        pass
    try:  # legacy plain pid file
        return int(raw), None
    except ValueError:
        return None, None


def _write_pid_record(pid: int, start: int | None) -> None:
    try:
        with open(_pid_path(), "w", encoding="utf-8") as f:
            json.dump({"pid": pid, "start": start}, f)
    except OSError:
        pass


# --- Process inspection helpers ---------------------------------------------

def _creation_time(handle) -> int | None:
    """Return the process creation time as a raw FILETIME integer."""
    ft_create = wintypes.FILETIME()
    ft_exit = wintypes.FILETIME()
    ft_kernel = wintypes.FILETIME()
    ft_user = wintypes.FILETIME()
    if not _kernel32.GetProcessTimes(
        handle,
        ctypes.byref(ft_create),
        ctypes.byref(ft_exit),
        ctypes.byref(ft_kernel),
        ctypes.byref(ft_user),
    ):
        return None
    return ft_create.dwLowDateTime | (ft_create.dwHighDateTime << 32)


def _image_name(handle) -> str | None:
    """Return the basename of the process executable, lowercased."""
    buf = ctypes.create_unicode_buffer(1024)
    size = wintypes.DWORD(len(buf))
    if not _kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
        return None
    return os.path.basename(buf.value).lower()


def _snapshot_processes() -> list[tuple[int, int, str]]:
    """Return [(pid, parent_pid, exe_name_lower)] for every running process."""
    entries: list[tuple[int, int, str]] = []
    snap = _kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not snap:
        return entries
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        ok = _kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            entries.append(
                (entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile.lower())
            )
            ok = _kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        _kernel32.CloseHandle(snap)
    return entries


def _own_ancestors() -> set[int]:
    """PIDs of the current process and its parent chain (never kill these)."""
    mine = os.getpid()
    chain = {mine}
    parents: dict[int, int] = {}
    for pid, ppid, _name in _snapshot_processes():
        parents[pid] = ppid
    cur = mine
    for _ in range(16):  # bounded walk; cycles can't loop forever
        parent = parents.get(cur)
        if not parent or parent == cur or parent in chain:
            break
        chain.add(parent)
        cur = parent
    return chain


# --- Killing the old instance -----------------------------------------------

def _send_wm_close(pid: int) -> None:
    """Post WM_CLOSE to all top-level windows owned by *pid*."""
    WM_CLOSE = 0x0010

    EnumWindowsProc = ctypes.WINFUNCTYPE(
        wintypes.BOOL, wintypes.HWND, wintypes.LPARAM
    )

    def _callback(hwnd, _lparam) -> bool:
        win_pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
        if win_pid.value == pid:
            _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        return True

    _user32.EnumWindows(EnumWindowsProc(_callback), 0)


def _kill_pid(pid: int, verify_start: int | None = None) -> bool:
    """Terminate *pid*; returns True if it is gone afterwards.

    The caller must have verified the PID belongs to BetterIt (via the PID
    record or the executable image name), so this never acts on random PIDs.
    """
    handle = _kernel32.OpenProcess(_OPEN_RIGHTS, False, pid)
    if not handle:
        return True  # already gone (or no rights — treat as unresolved later)

    try:
        # Double-check identity: creation time must match the recorded one.
        if verify_start is not None:
            actual = _creation_time(handle)
            if actual is not None and actual != verify_start:
                return False  # PID was recycled; do not touch it.

        _send_wm_close(pid)
        if _kernel32.WaitForSingleObject(handle, 3000) != 0:  # WAIT_OBJECT_0 == 0
            _kernel32.TerminateProcess(handle, 1)
            _kernel32.WaitForSingleObject(handle, 2000)
        return True
    finally:
        _kernel32.CloseHandle(handle)


def _scan_python_runners(protected: set[int]) -> list[int]:
    """Find python processes that are running BetterIt's ``run.py``.

    Uses a one-shot CIM query because the process image name alone
    (``python.exe``) cannot tell our dev instance apart from the user's other
    python processes — only a command line containing ``run.py`` can.
    """
    ps_script = (
        "Get-CimInstance Win32_Process -Filter \"Name LIKE 'python%'\" "
        "| Where-Object { $_.CommandLine -match 'run\\.py' } "
        "| Select-Object ProcessId | ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=0x08000000,  # CREATE_NO_WINDOW for the packaged exe
        )
    except (OSError, subprocess.SubprocessError):
        return []

    raw = (result.stdout or "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    rows = data if isinstance(data, list) else [data]

    pids: list[int] = []
    for row in rows:
        try:
            pid = int(row["ProcessId"])
        except (KeyError, TypeError, ValueError):
            continue
        if pid != os.getpid() and pid not in protected:
            pids.append(pid)
    return pids


def _collect_old_instance_pids() -> dict[int, int | None]:
    """Find every PID belonging to the previous BetterIt instance.

    Returns {pid: expected_creation_filetime_or_None}.
    """
    targets: dict[int, int | None] = {}  # pid -> expected creation time

    # 1. The PID recorded by the previous instance (py or exe alike).
    rec_pid, rec_start = _read_pid_record()
    if rec_pid and rec_pid != os.getpid():
        h = _kernel32.OpenProcess(_OPEN_RIGHTS, False, rec_pid)
        if h:
            name = _image_name(h)
            if name == "betterit.exe" or (name or "").startswith("python"):
                targets[rec_pid] = rec_start
            _kernel32.CloseHandle(h)

    # 2. Every BetterIt.exe that is neither us nor one of our ancestors
    #    (PyInstaller onefile runs a launcher parent + real child process).
    protected = _own_ancestors()
    snapshot = _snapshot_processes()

    for pid, _ppid, name in snapshot:
        if name == "betterit.exe":
            if pid not in protected and pid not in targets:
                targets[pid] = None

    # Last resort: a dev instance runs as plain python.exe with only its
    # command line ('... run.py') identifying it. Only fall back to that when
    # the authoritative signals (PID record / exe image scan) found nothing,
    # so unrelated python processes are never targeted in the normal case.
    if not targets:
        for pid in _scan_python_runners(protected):
            targets[pid] = None

    return targets


# --- Entry point ------------------------------------------------------------

def _log(message: str) -> None:
    print(message, file=sys.stderr)


def _fatal(message: str) -> None:
    """Show the failure to the user (the exe has no console) and exit."""
    _log(f"[BetterIt] {message}")
    try:
        _user32.MessageBoxW(None, message, "BetterIt", 0x00000030)  # MB_ICONERROR
    except Exception:
        pass
    sys.exit(1)


def ensure_single_instance() -> None:
    """Enforce a single running BetterIt instance.

    * No previous instance  -> own the mutex, record the PID, return.
    * Previous instance found -> terminate it, then take over.
    * Previous instance cannot be stopped (e.g. it runs elevated while this
      launch does not) -> show an error and exit instead of running twice.

    Idempotent: safe to call more than once in the same process.
    """
    if globals().get("_INSTANCE_CHECKED"):
        return
    globals()["_INSTANCE_CHECKED"] = True

    for attempt in range(6):
        handle = _kernel32.CreateMutexW(None, False, _MUTEX_NAME)
        err = ctypes.get_last_error()
        if not handle:
            # Global namespace refused (rare). Fall back to the session-local
            # namespace so same-session duplicates are still caught.
            handle = _kernel32.CreateMutexW(None, False, _MUTEX_NAME_FALLBACK)
            err = ctypes.get_last_error()

        if not handle:
            _log("[BetterIt] Warning: could not create instance mutex.")
            _write_pid_record(os.getpid(), _creation_time(_kernel32.GetCurrentProcess()))
            return

        if err != _ERROR_ALREADY_EXISTS:
            # First (or now the only) instance: keep the handle alive and
            # publish the PID record for the next launch.
            globals()["_MUTEX_HANDLE"] = handle
            _write_pid_record(os.getpid(), _creation_time(_kernel32.GetCurrentProcess()))
            return

        # Another instance owns the mutex — find it and stop it.
        _kernel32.CloseHandle(handle)

        pids_expected = _collect_old_instance_pids()
        pids = list(pids_expected.keys())
        if pids:
            _log(
                "[BetterIt] Previous instance detected (PID(s) "
                f"{', '.join(str(p) for p in pids)}). Stopping it..."
            )
            for pid in pids:
                _kill_pid(pid, pids_expected.get(pid))

        # Give Windows a moment to release the old mutex, then retry.
        time.sleep(0.4)

    _fatal(
        "Another BetterIt instance is still running and could not be stopped "
        "(it may have been started with administrator rights). "
        "Quit it from its tray icon, then start BetterIt again."
    )


def release_single_instance() -> None:
    """Release the single-instance mutex so a restarted process can acquire it."""
    handle = globals().pop("_MUTEX_HANDLE", None)
    if handle:
        try:
            _kernel32.CloseHandle(handle)
        except Exception:
            pass
    globals()["_INSTANCE_CHECKED"] = False
