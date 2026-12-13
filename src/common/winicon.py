"""Puts the program's icon on a window the way Windows wants it, so the taskbar button and the title bar show it.
Tk's own icon call is not always enough for the taskbar, so the small and large icons are also set directly."""

import io
import os
import sys

_PNG = os.path.join('assets', 'icon.png')
_cache = {}


def _make_icon(size):
    """A Windows icon handle of the given size, made from assets/icon.png."""
    if size in _cache:
        return _cache[size]
    import ctypes
    from PIL import Image
    img = Image.open(_PNG).convert('RGBA')
    img = img.resize((size, size), Image.NEAREST if size >= img.width else Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    data = buf.getvalue()
    user32 = ctypes.windll.user32
    user32.CreateIconFromResourceEx.restype = ctypes.c_void_p
    handle = user32.CreateIconFromResourceEx(data, len(data), True, 0x00030000, size, size, 0)
    _cache[size] = handle
    return handle


def apply(root):
    """Sets the taskbar and title-bar icons of a Tk window. Does nothing (and never fails) off Windows."""
    if sys.platform != 'win32':
        return
    try:
        import ctypes
        root.update_idletasks()
        user32 = ctypes.windll.user32
        user32.GetParent.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        for kind, size in ((0, 16), (1, 32)):            # WM_SETICON: 0 = small (title bar), 1 = big (taskbar)
            handle = _make_icon(size)
            if handle:
                user32.SendMessageW(hwnd, 0x0080, kind, handle)
    except Exception:
        pass
