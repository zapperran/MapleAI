"""The central program that ties all the modules together."""

import os
import sys
import time
import traceback


def _already_running():
    """True when another MapleAI is running. Two copies would both read the screen and both answer every hotkey
    (double popups, missed runes, a slow game), so a second one is never started."""
    if sys.platform != 'win32':
        return False
    try:
        import ctypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateMutexW.restype = ctypes.c_void_p
        global _MUTEX
        _MUTEX = kernel.CreateMutexW(None, False, 'Local\\MapleAI_is_running')       # kept for the life of the program
        return ctypes.get_last_error() == 183                                          # ERROR_ALREADY_EXISTS
    except Exception:
        return False


if __name__ == '__main__' and _already_running():
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo('MapleAI is already running',
                            'MapleAI is already open (look for it in the taskbar).\n\n'
                            'If you cannot see its window, close it from Task Manager first, then start it again.')
        root.destroy()
    except Exception:
        pass
    sys.exit(0)

def _give_icon(root):
    """The small start-up windows are made before the main window, so they need the program's icon themselves,
    otherwise the taskbar shows Tk's default feather."""
    try:
        import tkinter as tk
        root._icon = tk.PhotoImage(file=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'icon.png'))
        root.iconphoto(True, root._icon)
        from src.common import winicon
        winicon.apply(root)
    except Exception:
        pass


def _fine_timer():
    """Windows rounds every sleep up to about 15.6 ms unless a program asks for a finer clock (Python 3.10 does not), so
    a 25 ms wait took about 31 ms and the screen was read about 22 times a second instead of about 38. This asks for 1 ms
    for as long as MapleAI runs."""
    if sys.platform != 'win32':
        return
    try:
        import atexit
        import ctypes
        ctypes.windll.winmm.timeBeginPeriod(1)
        atexit.register(lambda: ctypes.windll.winmm.timeEndPeriod(1))
    except Exception:
        pass
    try:
        # Windows 11 stops honouring the fine clock (and slows the program down as a "background" one) while its window
        # is minimized, hidden or covered by another window. This tells it not to, the way media players do.
        import ctypes
        from ctypes import wintypes

        class _Throttling(ctypes.Structure):
            _fields_ = [('Version', wintypes.ULONG), ('ControlMask', wintypes.ULONG), ('StateMask', wintypes.ULONG)]

        state = _Throttling(1, 0x1 | 0x4, 0)             # execution speed + timer resolution: controlled by us, switched off
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.SetProcessInformation(kernel32.GetCurrentProcess(), 4, ctypes.byref(state), ctypes.sizeof(state))
    except Exception:
        pass


if __name__ == '__main__':
    _fine_timer()

from src.gui import console
console.install()          # keep a copy of everything printed: in the window's activity log and in mapleai.log


def _show_fatal(text):
    """With no console window, a crash at start-up would just vanish, so say what happened."""
    print(text)
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        _give_icon(root)
        root.withdraw()
        messagebox.showerror('MapleAI could not start',
                             text[-1400:] + '\n\nThe full text is saved in mapleai.log')
        root.destroy()
    except Exception:
        pass


def _wait_for_minimap(capture, grace=1.5):
    """Waits until the minimap has been found. If that takes more than a moment, a small window says what is
    missing. It is only for start-up: changing maps later never shows it."""
    start = time.time()
    while not capture.ready and time.time() - start < grace:
        time.sleep(0.05)
    if capture.ready:
        return
    import os
    import tkinter as tk
    bg, fg, accent = '#050203', '#F2E6E8', '#C8102E'
    root = tk.Tk()
    _give_icon(root)
    root.title('MapleAI')
    root.configure(bg=bg)
    root.attributes('-topmost', True)
    root.resizable(False, False)
    w, h = 470, 250
    root.geometry(f'{w}x{h}+{(root.winfo_screenwidth() - w) // 2}+{(root.winfo_screenheight() - h) // 3}')

    def quit_now():
        os._exit(0)

    root.protocol('WM_DELETE_WINDOW', quit_now)
    tk.Label(root, text='Waiting for the minimap', bg=bg, fg=accent, font=('Segoe UI', 15, 'bold')).pack(pady=(18, 6))
    tk.Label(root, bg=bg, fg=fg, font=('Segoe UI', 10), justify='center', wraplength=420,
             text='Open the game and log into a map. MapleAI starts as soon as it sees the minimap.\n'
                  'Keep the minimap visible, and keep other windows off the top-left of the game.'
             ).pack(padx=20)
    status = tk.Label(root, bg=bg, fg='#9C8A8E', font=('Segoe UI', 9), justify='center', wraplength=420)
    status.pack(pady=(12, 0), padx=20)
    tk.Button(root, text='Quit MapleAI', command=quit_now, bg=accent, fg='white', activebackground='#E0405F',
              activeforeground='white', relief='flat', font=('Segoe UI', 10, 'bold'), padx=18, pady=4
              ).pack(side='bottom', pady=16)
    while not capture.ready:
        status.config(text=getattr(capture, 'status', ''))
        root.update()
        time.sleep(0.1)
    root.destroy()


def _stamp(what, _t0=[time.time()]):
    """Prints how long start-up has taken so far, so a slow step shows up in the log."""
    print(f'[start] {what}: {time.time() - _t0[0]:.2f} s')


def main():
    _stamp('loading')
    from src.modules.bot import Bot
    from src.modules.capture import Capture
    from src.modules.notifier import Notifier
    from src.modules.listener import Listener
    from src.modules.safety import Safety
    from src.modules.tracker import Tracker
    from src.modules.gui import GUI

    _stamp('modules loaded')
    bot = Bot()
    capture = Capture()
    notifier = Notifier()
    listener = Listener()
    safety = Safety()
    tracker = Tracker()

    bot.start()
    while not bot.ready:
        time.sleep(0.01)

    _stamp('settings and command book ready')
    capture.start()
    # The other services only need the minimap once a run starts, so they start now, while the minimap is searched for
    for service in (notifier, listener, safety, tracker):
        service.start()
    _wait_for_minimap(capture)
    _stamp('minimap found')
    while not all(service.ready for service in (notifier, listener, safety, tracker)):
        time.sleep(0.005)

    print('\n[~] Successfully initialized MapleAI')

    _stamp('building the window')
    gui = GUI()
    _stamp('window built')
    gui.start()


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except BaseException:
        _show_fatal(traceback.format_exc())
        sys.exit(1)
