"""Tap a single modifier key (Left Option by default) to talk.

A "tap" is press and release of that key alone within 0.35 s, with no other key in between, so normal shortcuts
like ⌥← are untouched. Right Option is left alone (dictation apps use it). Watching modifier keys in other apps
needs Accessibility permission; ULTRON asks once. ⌥Space works without it."""
from __future__ import annotations

import ctypes
import time
from typing import Callable

from AppKit import NSEvent

FLAGS_CHANGED = 1 << 12          # NSEventMaskFlagsChanged
KEY_DOWN = 1 << 10
KEYS = {"left_option": (58, 1 << 19), "right_command": (54, 1 << 20), "left_control": (59, 1 << 18),
        "right_option": (61, 1 << 19)}
_keep = []


def trusted(prompt: bool = False) -> bool:
    try:
        ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        if not prompt:
            ax.AXIsProcessTrusted.restype = ctypes.c_bool
            return bool(ax.AXIsProcessTrusted())
        from Foundation import NSDictionary
        import objc
        d = NSDictionary.dictionaryWithObject_forKey_(True, "AXTrustedCheckOptionPrompt")
        ax.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
        ax.AXIsProcessTrustedWithOptions.argtypes = [ctypes.c_void_p]
        return bool(ax.AXIsProcessTrustedWithOptions(objc.pyobjc_id(d)))
    except Exception:
        return False


def install(which: str, on_tap: Callable[[], None], on_double: Callable[[], None] | None = None) -> bool:
    """on_tap fires on every clean tap (instantly); on_double fires when a second tap follows within 0.45 s."""
    if which not in KEYS:
        return False
    code, mask = KEYS[which]
    st = {"down": 0.0, "clean": False, "last": 0.0}

    def flags(e):
        try:
            if e.keyCode() != code:
                st["clean"] = False
                return e
            down = bool(e.modifierFlags() & mask)
            if down:
                st["down"], st["clean"] = time.time(), True
            elif st["clean"] and time.time() - st["down"] < 0.35:
                st["clean"] = False
                now = time.time()
                if on_double is not None and now - st["last"] < 0.45:
                    st["last"] = 0.0
                    on_double()
                else:
                    st["last"] = now
                    on_tap()
        except Exception:
            pass
        return e

    def other(e):
        st["clean"] = False
        st["last"] = 0.0
        return e
    _keep.append(NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(FLAGS_CHANGED, flags))
    _keep.append(NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(KEY_DOWN, other))
    _keep.append(NSEvent.addLocalMonitorForEventsMatchingMask_handler_(FLAGS_CHANGED, flags))
    _keep.append(NSEvent.addLocalMonitorForEventsMatchingMask_handler_(KEY_DOWN, other))
    return True
