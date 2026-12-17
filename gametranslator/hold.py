"""Hold the game while the picture is frozen: mute its sound and pause its process. The key again gives both back."""
import ctypes
import os
import threading

from .store import HOME

ntdll, kernel32 = ctypes.WinDLL("ntdll"), ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.restype = ctypes.c_void_p
ntdll.NtSuspendProcess.argtypes = ntdll.NtResumeProcess.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
PAUSED = HOME / "paused.txt"  # if the app stops while the game is paused, the next start lets it go
_muted = []  # process numbers whose sound this app turned off
_paused = None


def _process(pid, action):
    handle = kernel32.OpenProcess(0x0800, False, pid)  # PROCESS_SUSPEND_RESUME
    if not handle:
        return False
    try:
        return action(handle) == 0
    finally:
        kernel32.CloseHandle(handle)


def _sessions(pid):
    import comtypes
    from pycaw.pycaw import AudioUtilities
    comtypes.CoInitialize()  # each key press runs in a new thread
    # shortcut: only the game's own process; a game that plays sound from a helper process stays loud
    return [s for s in AudioUtilities.GetAllSessions() if s.ProcessId == pid]


def hold(pid, mute, pause):
    global _paused
    if not pid or pid == os.getpid():
        return
    if mute:
        try:
            for session in _sessions(pid):
                volume = session.SimpleAudioVolume
                if not volume.GetMute():
                    volume.SetMute(1, None)
                    _muted.append(pid)
        except Exception as e:  # a game without sound is still a game
            print("mute:", type(e).__name__, e)
    if pause and _process(pid, ntdll.NtSuspendProcess):
        _paused = pid
        PAUSED.write_text(str(pid))


def release():
    global _paused
    was_paused = bool(_paused)
    if _paused:
        _process(_paused, ntdll.NtResumeProcess)
        _paused = None
        PAUSED.unlink(missing_ok=True)
    # a game that starts again can play its old and new sound together for a moment, so wait one second
    threading.Timer(1 if was_paused else 0, _unmute, [list(_muted)]).start()
    _muted.clear()


def _unmute(pids):
    # found again by process number, because Windows sound objects belong to the thread that made them
    # shortcut: this also turns on a sound of that game that he muted himself; fine while nobody does that
    try:
        for pid in set(pids):
            for session in _sessions(pid):
                session.SimpleAudioVolume.SetMute(0, None)
    except Exception as e:
        print("unmute:", type(e).__name__, e)


def release_old():
    """At start: let go of a game that an earlier run left paused."""
    if PAUSED.exists():
        pid = int(PAUSED.read_text() or 0)
        if pid:  # shortcut: if Windows gave that number to a new program, it gets one harmless resume
            _process(pid, ntdll.NtResumeProcess)
        PAUSED.unlink(missing_ok=True)
