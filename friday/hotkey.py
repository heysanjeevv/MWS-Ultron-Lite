"""Global hotkey through Carbon's RegisterEventHotKey: works in every app, needs no Accessibility permission."""
from __future__ import annotations

import ctypes
from typing import Callable

_carbon = None
_keep: list = []


class _HotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


class _Spec(ctypes.Structure):
    _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]


_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
CONTROL, OPTION, CMD, SHIFT = 4096, 2048, 256, 512


def _fourcc(s: str) -> int:
    return int.from_bytes(s.encode(), "big")


def register(bindings: dict[int, tuple[int, int, Callable[[], None]]]) -> bool:
    """bindings: id -> (virtual keycode, modifier mask, callback)."""
    global _carbon
    try:
        _carbon = _carbon or ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        c = _carbon
        c.GetApplicationEventTarget.restype = ctypes.c_void_p
        c.GetEventParameter.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                        ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
        c.InstallEventHandler.argtypes = [ctypes.c_void_p, _HANDLER, ctypes.c_uint32, ctypes.POINTER(_Spec),
                                          ctypes.c_void_p, ctypes.c_void_p]
        c.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, _HotKeyID, ctypes.c_void_p,
                                          ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
        c.RegisterEventHotKey.restype = ctypes.c_int32
        target = c.GetApplicationEventTarget()

        def handler(_n, event, _d):
            hk = _HotKeyID()
            c.GetEventParameter(event, _fourcc("----"), _fourcc("hkid"), None, ctypes.sizeof(hk), None,
                                ctypes.byref(hk))
            b = bindings.get(hk.id)
            if b:
                try:
                    b[2]()
                except Exception as e:
                    print("hotkey error:", e, flush=True)
            return 0

        cb = _HANDLER(handler)
        _keep.append(cb)
        spec = _Spec(_fourcc("keyb"), 5)
        c.InstallEventHandler(target, cb, 1, ctypes.byref(spec), None, None)
        ok = True
        for hid, (key, mods, _) in bindings.items():
            ref = ctypes.c_void_p()
            err = c.RegisterEventHotKey(key, mods, _HotKeyID(_fourcc("FRDY"), hid), target, 0, ctypes.byref(ref))
            ok = ok and err == 0
        return ok
    except (OSError, AttributeError):
        return False
