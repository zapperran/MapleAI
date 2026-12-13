"""What the small always-on-top windows (activity log, profits) have in common: they never take the keyboard from the
game, and they stay out of the screen captures MapleAI reads the minimap from."""

import os

GWL_EXSTYLE, WS_EX_NOACTIVATE = -20, 0x08000000


def no_activate(win):
    """Clicking the window must not move the keyboard from the game (key presses go to whatever window has it)."""
    if os.name != 'nt':
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE)
    except Exception:
        pass


def foreground():
    """The window that has the keyboard right now (the game), so it can be given back after showing a popup."""
    if os.name != 'nt':
        return None
    try:
        import ctypes
        return ctypes.windll.user32.GetForegroundWindow()
    except Exception:
        return None


def give_back(win, previous):
    """Showing a window can pull the keyboard to it: if it did, hand it straight back."""
    if not previous:
        return
    try:
        import ctypes
        win.update_idletasks()
        if ctypes.windll.user32.GetForegroundWindow() != previous:
            ctypes.windll.user32.SetForegroundWindow(previous)
    except Exception:
        pass


def show_without_focus(win):
    """Brings WIN up on top of the game and leaves the keyboard where it was."""
    previous = foreground()
    no_activate(win)
    win.deiconify()
    win.attributes('-topmost', True)
    win.lift()
    no_activate(win)
    give_back(win, previous)


def prewarm(win):
    """Draws WIN once, fully invisible, and puts it away again: the first real showing is then only a deiconify
    (no building, no blank frame while the pictures are made)."""
    try:
        win.attributes('-alpha', 0.0)
        no_activate(win)
        win.deiconify()
        win.update()
        win.withdraw()
    except Exception:
        pass
    finally:
        try:
            win.attributes('-alpha', 1.0)
        except Exception:
            pass


def keep_out_of_captures(gui, win):
    """Lets the window's capture guard know about WIN (see GUI._guard_reports)."""
    try:
        gui._reports = [w for w in getattr(gui, '_reports', []) if w.winfo_exists()] + [win]
        gui._guard_capture()
    except Exception:
        pass
